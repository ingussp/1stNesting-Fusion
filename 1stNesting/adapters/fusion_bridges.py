"""Create independent Fusion cutting documents from immutable result snapshots."""
import base64
import json
import math
from pathlib import Path
import re
import tempfile
import zlib

import adsk.core
import adsk.fusion

from ..domain.bridges import Layout, freeze
from ..domain.placement import sheet_offsets, transform
from ..i18n import text

OWNER = '1stNesting'
KEY = 'cuttingBridges'
CHUNK = 24000


def store(root, data, solids):
    """Chunk below the attribute size limit. Each distinct SMT is stored once."""
    payload = dict(layout=data, solids=solids)
    raw = json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode('utf-8')
    encoded = base64.b64encode(zlib.compress(raw)).decode('ascii')
    chunks = [encoded[i:i+CHUNK] for i in range(0,len(encoded),CHUNK)]
    for i,chunk in enumerate(chunks):
        if not root.attributes.add(OWNER,KEY+str(i),chunk):
            raise ValueError('bridge.geometry')
    if not root.attributes.add(OWNER,KEY,str(len(chunks))):
        raise ValueError('bridge.geometry')


def read(root):
    header = root.attributes.itemByName(OWNER,KEY)
    if not header:
        return None
    try:
        count = int(header.value)
        if not 0 < count <= 20000:
            raise ValueError()
        chunks = [root.attributes.itemByName(OWNER,KEY+str(i)).value for i in range(count)]
        decoded = zlib.decompress(base64.b64decode(''.join(chunks),validate=True))
        record = json.loads(decoded)
        return record['layout'],record['solids']
    except (AttributeError,KeyError,TypeError,ValueError,zlib.error) as exc:
        raise ValueError('bridge.geometry') from exc


def capture(geometry, result, session):
    data = freeze(result,session)
    solids = {}
    for sheet in data['sheets']:
        for p in sheet['parts']:
            key = p.get('snapshot') or p.get('profileSnapshot')
            if key and key not in solids:
                if not re.fullmatch('[a-f0-9]{32}',key):
                    raise ValueError('bridge.geometry')
                raw = (geometry.snapshots/(key+'.smt')).read_bytes()
                solids[key] = base64.b64encode(raw).decode('ascii')
    return data,solids


def active():
    design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
    return read(design.rootComponent) if design else None


class Assembly:
    def __init__(self, geometry, data, solids):
        self.geometry = geometry
        self.manager = geometry.manager
        self.solids = solids
        self.layout = Layout(data)
        self.sources = {}
        # Never use paths supplied by a document. Read embedded SMTs through
        # a private temporary directory; no dependency on the initial session.
        with tempfile.TemporaryDirectory() as folder:
            for p in self.layout.parts:
                key = p.get('snapshot') or p.get('profileSnapshot')
                if not key or key in self.sources:
                    continue
                if key not in solids:
                    raise ValueError('bridge.geometry')
                path = Path(folder)/(str(len(self.sources))+'.smt')
                path.write_bytes(base64.b64decode(solids[key],validate=True))
                bodies = self.manager.createFromFile(str(path))
                if not bodies or bodies.count!=1 or bodies.item(0).isSolid!=bool(p.get('snapshot')):
                    raise ValueError('bridge.geometry')
                self.sources[key] = bodies.item(0)
        self._through_holes()

    def _through_holes(self):
        # Bridge collision checks always need every physical hole, marked or not.
        from .fusion_geometry import projected_loops
        cache = {}
        for part in self.layout.parts:
            key = part.get('snapshot')
            if not key:
                continue
            if key not in cache:
                try:
                    cache[key] = projected_loops(self.manager,self.sources[key],.01)[1]
                except (RuntimeError,ValueError) as exc:
                    raise ValueError('bridge.geometry') from exc
            part['holes'] = [transform(h,*part['pose']) for h in cache[key]]

    def placed(self, part):
        key = part.get('snapshot') or part.get('profileSnapshot')
        if not key:
            return self.face(part['points'],part['holes'])
        body = self.manager.copy(self.sources[key])
        angle,x,y = part['pose']
        matrix = adsk.core.Matrix3D.create()
        matrix.setToRotation(math.radians(angle),adsk.core.Vector3D.create(0,0,1),
                             adsk.core.Point3D.create(0,0,0))
        matrix.translation = adsk.core.Vector3D.create(x/10,y/10,0)
        if not self.manager.transform(body,matrix):
            raise ValueError('bridge.geometry')
        return body

    def face(self, points, holes=()):
        wires = []
        for loop in [points,*holes]:
            vertices = [adsk.core.Point3D.create(x/10,y/10,0) for x,y in loop]
            lines = [adsk.core.Line3D.create(a,b) for a,b in zip(vertices,vertices[1:]+vertices[:1])]
            wire = self.manager.createWireFromCurves(lines,False)
            wires.append(wire[0] if isinstance(wire,(tuple,list)) else wire)
        face = self.manager.createFaceFromPlanarWires(wires)
        if not face or face.faces.count!=1 or face.faces.item(0).loops.count!=len(wires):
            raise ValueError('bridge.geometry')
        return face

    def block(self, bridge, shapes):
        a,b = [shapes[bridge[k]['part']].boundingBox for k in ('first','second')]
        low,high = max(a.minPoint.z,b.minPoint.z),min(a.maxPoint.z,b.maxPoint.z)
        if high-low<=1e-7:
            raise ValueError('bridge.join_failed')
        p,q,r,_ = bridge['outer']
        centre = adsk.core.Point3D.create((p[0]+r[0])/20,(p[1]+r[1])/20,(low+high)/2)
        dx,dy = q[0]-p[0],q[1]-p[1]
        box = adsk.core.OrientedBoundingBox3D.create(centre,adsk.core.Vector3D.create(dx,dy,0),
                adsk.core.Vector3D.create(-dy,dx,0),math.hypot(dx,dy)/10,bridge['width_mm']/10,high-low)
        return self.manager.createBox(box)

    def fuse(self, group):
        parts = group['parts']
        solid = all(p.get('snapshot') for p in parts)
        shapes = {}
        for part in parts:
            shape = self.placed(part)
            if not solid and shape.isSolid:
                # A mixed network is a planar cutout. Keep native circular
                # edges and through-holes when flattening its solid members.
                plane = adsk.core.Plane.create(adsk.core.Point3D.create(0,0,0),
                                               adsk.core.Vector3D.create(0,0,1))
                shape,_ = self.manager.createProjectedBodyOutline(shape,plane,2e-6)
                if not shape or shape.faces.count!=1:
                    raise ValueError('bridge.geometry')
            shapes[part['index']] = shape
        # Capture connector heights before the first union changes bounds.
        strips = {b['id']:self.block(b,shapes) if solid else self.face(b['outer']) for b in group['bridges']}
        target = shapes[parts[0]['index']]
        for obj in group['items'][1:]:
            tool = shapes[obj['index']] if 'index' in obj else strips[obj['id']]
            if not tool or not self.manager.booleanOperation(target,tool,adsk.fusion.BooleanTypes.UnionBooleanType):
                raise ValueError('bridge.join_failed')
        if not target.isValid or target.lumps.count!=1 or target.isSolid!=solid:
            raise ValueError('bridge.join_failed')
        if not solid and target.faces.count!=1:
            raise ValueError('bridge.geometry')
        return target

    def create(self, data, language):
        from .fusion_geometry import translation
        layout = Layout(data)
        # Resolve all networks off-document. On failure no half-built result remains.
        offsets = list(sheet_offsets(layout.sheets))
        ready = []
        for group in layout.groups():
            try:
                body = self.fuse(group)
                offset = offsets[group['sheet']]
                if offset and not self.manager.transform(body,translation(offset/10,0,0)):
                    raise ValueError('bridge.geometry')
                ready.append((group,body))
            except RuntimeError as exc:
                raise ValueError('bridge.join_failed') from exc
        app = adsk.core.Application.get()
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        try:
            doc.name = 'Nesting_Bridges'
            design = adsk.fusion.Design.cast(app.activeProduct)
            design.designType = adsk.fusion.DesignTypes.DirectDesignType
            root = design.rootComponent
            store(root,layout.snapshot(),self.solids)
            for i,sheet in enumerate(layout.sheets):
                component = root.occurrences.addNewComponent(adsk.core.Matrix3D.create()).component
                component.name = text('sheet',language)+' '+str(i+1)
                boundary = component.sketches.add(component.xYConstructionPlane)
                boundary.name = text('sheet_boundary',language)
                boundary.areProfilesShown = False
                boundary.isComputeDeferred = True
                for loop in [sheet['points']]+sheet['holes']:
                    self.geometry.draw_ring(boundary,[[x+offsets[i],y] for x,y in loop])
                boundary.isComputeDeferred = False
                for group,body in ready:
                    if group['sheet']!=i:
                        continue
                    created = component.bRepBodies.add(body)
                    ids = [p['index'] for p in group['parts']]
                    labels = [p['name'] for p in group['parts']]
                    bridge_ids = [b['id'] for b in group['bridges']]
                    prefix = text('bridge.joined_parts',language)+' '+str(ids[0]+1)+' · ' if bridge_ids else ''
                    created.name = (prefix+' + '.join(labels))[:220]
                    created.attributes.add(OWNER,'sourcePartIndices',json.dumps(ids))
                    created.attributes.add(OWNER,'bridgeIds',json.dumps(bridge_ids))
            camera = app.activeViewport.camera
            camera.viewOrientation = adsk.core.ViewOrientations.TopViewOrientation
            camera.isFitView = True
            app.activeViewport.camera = camera
            return doc
        except Exception:
            doc.close(False)
            raise
