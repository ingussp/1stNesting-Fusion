"""Top-view DXF from placed Fusion BReps, independent of the current camera."""
import json
import math
import adsk.core
import adsk.fusion

from . import fusion_bridges
from .fusion_geometry import items
from ..domain.placement import sheet_offsets
from ..services.cad_dxf import Contours
from ..services.report import presentation


def xy(point):
    return point.x*10., point.y*10.


def add_curve(contours, edge):
    curve = edge.geometry
    if adsk.core.Line3D.cast(curve):
        contours.line(xy(curve.startPoint),xy(curve.endPoint))
        return
    circle = adsk.core.Circle3D.cast(curve)
    arc = adsk.core.Arc3D.cast(curve)
    if (circle or arc) and abs(curve.normal.z)>1.-1e-10:
        center = xy(curve.center)
        radius = curve.radius*10.
        if circle:
            contours.arc(center,radius)
        else:
            p = arc.startPoint if arc.normal.z>0 else arc.endPoint
            start = math.degrees(math.atan2(p.y-arc.center.y,p.x-arc.center.x))
            sweep = math.degrees(arc.endAngle-arc.startAngle)%360.
            contours.arc(center,radius,start,sweep or 360.)
        return

    # Orthogonal projection is affine, so the exact rational curve is
    # obtained by projecting only its poles. Preserve weights and knots.
    spline = adsk.core.NurbsCurve3D.cast(curve) or getattr(curve,'asNurbsCurve',None)
    if not spline:
        raise ValueError('Unsupported CAD edge '+curve.objectType)
    ok, poles, degree, knots, rational, weights, periodic = spline.getData()
    if not ok:
        raise ValueError('Cannot read spline')
    contours.spline([xy(p) for p in poles],degree,knots,weights if rational else [],periodic)


def project(body):
    """Project panel faces that face up, including the floors of open pockets."""
    contours = Contours()
    if not body.isSolid:
        if body.faces.count!=1:
            raise ValueError('Invalid planar profile')
        plane = adsk.core.Plane.cast(body.faces.item(0).geometry)
        if not plane or abs(plane.normal.z)<1.-1e-9:
            raise ValueError('Profile is not on XY')
        for edge in items(body.edges):
            add_curve(contours,edge)
        return contours

    # A downward-facing ledge can conceal an upward face. Check for
    # overlapping projections before accepting such panels.
    low = body.boundingBox.minPoint.z
    check_overlap = False
    top_area = 0.
    seen = set()
    for face in items(body.faces):
        ok, normal = face.evaluator.getNormalAtPoint(face.pointOnFace)
        if not ok:
            raise ValueError('Invalid face normal')
        surface = face.geometry
        if not adsk.core.Plane.cast(surface):
            # Vertical walls of profiled panels have zero projected area.
            # Exclude non-prismatic surfaces that need a hidden-line solver.
            cylinder = adsk.core.Cylinder.cast(surface)
            cone = adsk.core.Cone.cast(surface)
            if cylinder and abs(cylinder.axis.z)>1.-1e-9:
                continue
            if not (cone and abs(cone.axis.z)>1.-1e-9):
                if abs(normal.z)<1e-9 and vertical_wall(face):
                    continue
                raise ValueError('Unsupported curved surface: '+surface.objectType)
        if normal.z < -1e-9:
            check_overlap |= face.pointOnFace.z > low+1e-5
        if normal.z <= 1e-9:
            continue
        top_area += face.area*normal.z
        for edge in items(face.edges):
            if edge.isDegenerate or edge.tempId in seen:
                continue
            seen.add(edge.tempId)
            # Ignore a periodic face's internal seam.
            if edge.faces.count==1 and edge.coEdges.count==2:
                continue
            add_curve(contours,edge)
    if check_overlap:
        plane = adsk.core.Plane.create(adsk.core.Point3D.create(0,0,0),adsk.core.Vector3D.create(0,0,1))
        manager = adsk.fusion.TemporaryBRepManager.get()
        outline,_ = manager.createProjectedBodyOutline(body,plane,2e-6)
        if not outline or not math.isclose(top_area,outline.area,rel_tol=1e-6,abs_tol=1e-5):
            raise ValueError('Cannot certify visibility of recessed edges')
    return contours


def vertical_wall(face):
    for edge in items(face.edges):
        ok,normal = face.evaluator.getNormalAtPoint(edge.pointOnEdge)
        if not ok or abs(normal.z)>1e-8:
            return False
    return True


def document_parts(root, layout, manager):
    """Read only identified cut geometry, excluding stock and annotations."""
    expected = {tuple(sorted(p['index'] for p in g['parts'])):g['sheet'] for g in layout.groups()}
    legacy = root.attributes.itemByName(fusion_bridges.OWNER,'resultJobId')
    def marked(component,key):
        return getattr(component,'attributes',None) and component.attributes.itemByName(fusion_bridges.OWNER,key)
    occurrences=[o for o in items(root.occurrences)
                 if not marked(o.component,'unplaced') and not marked(o.component,'resultLayer')]
    for occurrence in occurrences:
        for body in items(occurrence.component.bRepBodies):
            marker = body.attributes.itemByName(fusion_bridges.OWNER,'sourcePartIndices')
            if marker:
                ids = tuple(sorted(json.loads(marker.value)))
            elif legacy and body.attributes.itemByName(fusion_bridges.OWNER,'resultPlacement'):
                # Early unjoined archives only marked solids, in insertion order.
                ids = next((k for k in expected if layout.parts[k[0]].get('snapshot')),None)
            else:
                continue
            if ids not in expected:
                raise ValueError('Unknown or repeated part')
            sheet = expected.pop(ids)
            copy = manager.copy(body)
            if not copy or not manager.transform(copy,occurrence.transform2):
                raise ValueError('Invalid occurrence transform')
            yield sheet,body.name,project(copy)
    # Older 2D results were drawn as named straight-line sketches only.
    if legacy:
        for i,occurrence in enumerate(occurrences):
            # Older results stored the sheet boundary before any 2D parts.
            start=0 if marked(occurrence.component,'partSheet') else 1
            sketches = iter(items(occurrence.component.sketches)[start:])
            for ids,sheet in list(expected.items()):
                part = layout.parts[ids[0]]
                if sheet!=i or part.get('snapshot') or part.get('profileSnapshot'):
                    continue
                sketch = next(sketches,None)
                if not sketch or sketch.name!=part['name']+' (2D)':
                    raise ValueError('Missing profile')
                contours = Contours()
                for curve in items(sketch.sketchCurves):
                    line = adsk.core.Line3D.cast(curve.worldGeometry)
                    if not line:
                        raise ValueError('Unsupported legacy profile')
                    a,b = line.startPoint,line.endPoint
                    a.transformBy(occurrence.transform2)
                    b.transformBy(occurrence.transform2)
                    contours.line(xy(a),xy(b))
                del expected[ids]
                yield sheet,part['name'],contours
    if expected:
        raise ValueError('Missing placed part')


def calculated_parts(geometry, result, session):
    """No result document required. Place exact copies off-document."""
    layout = fusion_bridges.freeze(result,session)
    for sheet,(data,offset) in enumerate(zip(layout['sheets'],sheet_offsets(layout['sheets']))):
        for part in data['parts']:
            key = part.get('snapshot') or part.get('profileSnapshot')
            if not key:
                raise ValueError('Missing CAD snapshot')
            body = geometry.placed_snapshot(key,part['pose'],offset)
            yield sheet,part['name'],project(body)


def source(geometry, engine):
    design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
    if design:
        root = design.rootComponent
        stored = fusion_bridges.read(root)
        if stored:
            layout = fusion_bridges.Layout(stored[0])
            filename = 'Nesting_Bridges.dxf' if layout.bridges else 'Nesting_Result.dxf'
            return filename,document_parts(root,layout,geometry.manager)
    if engine.result:
        result = presentation(engine.result,engine.session)
        return 'Nesting_Result.dxf',calculated_parts(geometry,result,engine.session)
    return None
