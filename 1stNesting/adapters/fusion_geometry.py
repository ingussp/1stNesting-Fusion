"""Conservative planar CAD extraction. Unsupported footprints fail explicitly."""
import math
import uuid
from pathlib import Path
import adsk.core
import adsk.fusion
from ..domain.contours import closed_chains, material_regions, retain_marks
from ..domain.model import area, inside, ring
from ..domain.placement import placement_pose,sheet_offsets
from ..i18n import text
from ..services.dxf_stock import read_stock
from .fusion_preview import Preview


def items(collection):
    if collection is None:return []
    return [collection.item(i) for i in range(collection.count)]


def selection_candidates(entity):
    """Walk the selected subtree, retaining each occurrence's assembly context."""
    pending=[entity]
    while pending:
        current=pending.pop()
        occurrence=adsk.fusion.Occurrence.cast(current)
        if occurrence:
            yield from items(occurrence.bRepBodies)
            # component.occurrences would lose the selected instance's context.
            pending.extend(reversed(items(occurrence.childOccurrences)))
            continue
        component=adsk.fusion.Component.cast(current)
        if component:
            yield from items(component.bRepBodies)
            pending.extend(reversed(items(component.occurrences)))
            continue
        yield current


def selection_key(entity):
    """Deduplicate overlapping selections without merging separate instances."""
    native=entity.nativeObject or entity
    context=entity.assemblyContext
    return native.entityToken,context.fullPathName if context else ''


def strokes(evaluator,tolerance):
    ok,start,end=evaluator.getParameterExtents()
    if not ok: raise ValueError('Cannot evaluate curve extents')
    ok,points=evaluator.getStrokes(start,end,tolerance/10.)
    if not ok or len(points)<2: raise ValueError('Cannot approximate curve')
    return points


def stitch(chains,tolerance):
    remaining=[list(c) for c in chains];result=remaining.pop(0)
    while remaining:
        index=next((i for i,c in enumerate(remaining) if math.dist(result[-1],c[0])<=tolerance or math.dist(result[-1],c[-1])<=tolerance),None)
        if index is None: raise ValueError('Open or disconnected contour')
        chain=remaining.pop(index)
        if math.dist(result[-1],chain[-1])<=tolerance: chain.reverse()
        result.extend(chain[1:])
    if math.dist(result[0],result[-1])>tolerance: raise ValueError('Open contour')
    return ring(result)


def face_loops(face,tolerance):
    outer=None;holes=[]
    for loop in items(face.loops):
        chains=[[[p.x*10,p.y*10] for p in strokes(edge.evaluator,tolerance)] for edge in items(loop.edges)]
        contour=stitch(chains,max(tolerance*.01,1e-5))
        if loop.isOuter: outer=contour
        else: holes.append(contour)
    if outer is None: raise ValueError('No closed outer loop')
    return outer,holes


def projected_loops(manager,body,tolerance):
    # Project the *whole solid*. A pocket has a floor in this projection, and a
    # counterbore leaves only the narrower, genuinely open profile.
    plane=adsk.core.Plane.create(adsk.core.Point3D.create(0,0,0),adsk.core.Vector3D.create(0,0,1))
    result=manager.createProjectedBodyOutline(body,plane,max(tolerance/10,1.1e-6))
    outline=result[0] if isinstance(result,(tuple,list)) else result
    if not outline or outline.faces.count!=1:
        raise ValueError('Body has no single closed projected silhouette')
    return face_loops(outline.faces.item(0),tolerance)


def translation(x,y,z):
    matrix=adsk.core.Matrix3D.create();matrix.translation=adsk.core.Vector3D.create(x,y,z);return matrix


def display_face(faces):
    """Compare the two broad faces: more openings first, then removed area.

    The latter also detects edge milling which changes an outer loop rather
    than adding a closed inner loop, matching FreeCAD's smaller-area fallback.
    """
    largest=sorted(faces,key=lambda f:f.area,reverse=True)[:2]
    return max(largest,key=lambda f:(sum(not loop.isOuter for loop in items(f.loops)),-f.area))


class Geometry:
    def __init__(self,storage):
        self.storage=Path(storage);self.snapshots=self.storage/'geometry';self.snapshots.mkdir(parents=True,exist_ok=True)
        self.manager=adsk.fusion.TemporaryBRepManager.get()
        self.preview=Preview(self.manager,self.snapshots)

    def reset_preview(self):self.preview.invalidate()

    def sync_preview(self,state):self.preview.sync(state)

    @staticmethod
    def uses_inches():
        # The display string can vary with Fusion's abbreviation preferences.
        try:
            design=adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
            return bool(design and design.fusionUnitsManager.distanceDisplayUnits ==
                        adsk.fusion.DistanceUnits.InchDistanceUnits)
        except (AttributeError,RuntimeError):
            return False

    @staticmethod
    def current_selection():
        return [s.entity for s in items(adsk.core.Application.get().userInterface.activeSelections)]

    def add_selection(self,settings,entities=None):
        if entities is None: entities=self.current_selection()
        if not entities: raise ValueError('Select components, bodies, planar faces or sketch profiles in Fusion first.')
        records=[];errors=[];seen=set()
        for entity in entities:
            try:
                found=False
                for candidate in selection_candidates(entity):
                    found=True
                    try:
                        face=adsk.fusion.BRepFace.cast(candidate);body=face.body if face else adsk.fusion.BRepBody.cast(candidate)
                        profile=adsk.fusion.Profile.cast(candidate)
                        if not body and not profile: raise ValueError('Unsupported selection: choose a component, solid body or closed sketch profile')
                        token=selection_key(body if body else profile)
                        if token in seen: continue
                        seen.add(token)
                        if body: records.append(self.body_record(body,settings,face))
                        else: records.append(self.profile_record(profile,settings))
                    except Exception as exc:
                        errors.append(getattr(candidate,'name','Body')+': '+str(exc))
                if not found: errors.append(getattr(entity,'name','Component')+': No bodies found in this component or its children.')
            except Exception as exc: errors.append(str(exc))
        return records,errors

    def body_record(self,source,settings,chosen=None):
        if not source.isSolid: raise ValueError('A body must be solid')
        body=self.manager.copy(source)
        if not body: raise ValueError('Could not copy body')
        faces=[f for f in items(body.faces) if adsk.core.Plane.cast(f.geometry)]
        if not faces: raise ValueError('Body has no planar nesting face')
        face=display_face(faces)
        if chosen:
            source_normal=adsk.core.Plane.cast(chosen.geometry)
            if not source_normal: raise ValueError('Selected face must be planar')
            face=min(faces,key=lambda f:abs(f.area-chosen.area)+f.pointOnFace.distanceTo(chosen.pointOnFace))
        plane=adsk.core.Plane.cast(face.geometry);normal=plane.normal.copy();normal.normalize()
        # Use the evaluated outward normal so top/bottom are explicit.
        ok,evaluated=face.evaluator.getNormalAtPoint(face.pointOnFace)
        if ok: normal=evaluated;normal.normalize()
        seed=adsk.core.Vector3D.create(1,0,0) if abs(normal.x)<.9 else adsk.core.Vector3D.create(0,1,0)
        y=normal.crossProduct(seed);y.normalize();x=y.crossProduct(normal);x.normalize()
        matrix=adsk.core.Matrix3D.create()
        matrix.setToAlignCoordinateSystems(plane.origin,x,y,normal,adsk.core.Point3D.create(0,0,0),adsk.core.Vector3D.create(1,0,0),adsk.core.Vector3D.create(0,1,0),adsk.core.Vector3D.create(0,0,1))
        if not self.manager.transform(body,matrix): raise ValueError('Could not orient body')
        return self._capture_body(body,source.name,settings,source.entityToken)

    def _capture_body(self,body,name,settings,source_id):
        tolerance=settings['tolerance'];bb=body.boundingBox
        if not self.manager.transform(body,translation(-bb.minPoint.x,-bb.minPoint.y,-bb.minPoint.z)): raise ValueError('Could not normalize body')
        faces=[f for f in items(body.faces) if adsk.core.Plane.cast(f.geometry) and abs(abs(adsk.core.Plane.cast(f.geometry).normal.z)-1)<1e-7]
        if not faces: raise ValueError('Orientation has no XY planar face')
        candidates=[(f,*face_loops(f,tolerance)) for f in faces]
        # Equal footprints must prefer the upper face, retaining its machining
        # contours after the chosen broad face has been aligned with +Z.
        face,outer,candidate_holes=max(candidates,key=lambda f:(round(area(f[1]),6),f[0].pointOnFace.z))
        candidate_holes=max(candidates,key=lambda f:(f[0].pointOnFace.z,area(f[1])))[2]
        needs_outline=False
        # A milled edge can extend beyond every individual broad planar face.
        # Use Fusion's actual projected silhouette, never a bounding rectangle.
        display_edges=[]
        for edge in items(body.edges):
            samples=strokes(edge.evaluator,tolerance)
            projected=[[p.x*10,p.y*10] for p in samples]
            if len(projected)>1 and any(math.dist(projected[0],q)>1e-6 for q in projected[1:]):
                display_edges.append(projected)
            if needs_outline: continue
            for p in samples:
                q=[p.x*10,p.y*10]
                if not inside(q,outer):
                    # Tessellated curve points can lie a fraction of the tolerance outside.
                    if min(math.dist(q,v) for v in outer)>2*tolerance:
                        needs_outline=True;break
        through_holes=[]
        try:
            silhouette,through_holes=projected_loops(self.manager,body,tolerance)
            if needs_outline:
                outer=silhouette
        except (RuntimeError,ValueError):
            # Keep a usable planar footprint when projection fails, but never
            # offer unverified face loops as space for nesting.
            if needs_outline:
                raise
        identity=uuid.uuid4().hex;snapshot=self.snapshots/(identity+'.smt')
        if not self.manager.exportToFile([body],str(snapshot)): raise ValueError('Could not freeze body geometry')
        bb=body.boundingBox
        return dict(id=identity,name=name,sourceId=source_id,kind='body',quantity=1,rotations=settings['defaultRotations'],grain='None',customAngle=False,angle=0,points=outer,holes=through_holes,selectedHoles=[],machiningContours=candidate_holes,displayEdges=display_edges,thickness=(bb.maxPoint.z-bb.minPoint.z)*10,snapshot=identity)

    @staticmethod
    def profile_loops(profile,settings):
        outer=None;holes=[]
        for loop in items(profile.profileLoops):
            chains=[]
            for curve in items(loop.profileCurves):
                points=strokes(curve.geometry.evaluator,settings['tolerance'])
                chains.append([[p.x*10,p.y*10] for p in points])
            contour=stitch(chains,max(settings['tolerance']*.01,1e-5))
            if loop.isOuter: outer=contour
            else: holes.append(contour)
        if outer is None: raise ValueError('Profile has no outer loop')
        return outer,holes

    def profile_record(self,profile,settings,name=None):
        outer,holes=self.profile_loops(profile,settings)
        return self.freeze_face(self.manager.copy(profile.face),outer,holes,
                                name or profile.parentSketch.name,profile.entityToken,settings)

    def freeze_face(self,face,outer,holes,name,token,settings):
        ox=min(p[0] for p in outer);oy=min(p[1] for p in outer)
        rings=[[[x-ox,y-oy] for x,y in r] for r in [outer]+holes]
        identity=uuid.uuid4().hex
        # Keep the native planar face, including trimmed arcs and NURBS.
        # The CLI still receives the sampled rings, but exports use this SMT.

        if not face or not self.manager.transform(face,translation(-ox/10,-oy/10,0)):
            raise ValueError('Could not normalize profile geometry')
        if not self.manager.exportToFile([face],str(self.snapshots/(identity+'.smt'))):
            raise ValueError('Could not freeze profile geometry')
        return dict(id=identity,profileSnapshot=identity,name=name,sourceId=token,kind='profile',quantity=1,rotations=settings['defaultRotations'],grain='None',customAngle=False,angle=0,points=rings[0],holes=rings[1:],selectedHoles=[],thickness=None)

    def turn_assembly(self,group,sources,settings,axis,angle):
        """Turn a copy of the assembled solids together, then project back to XY.

        A quarter turn can stack members on top of each other. In that case the
        caller must discard the draft, preserving the previous assembly.
        """
        from ..domain.matching import clear
        from ..domain.placement import transform
        from ..domain.model import grain_rotation, rotate_rings
        pre=grain_rotation(group)
        vector=adsk.core.Vector3D.create(*{'X':(1,0,0),'Y':(0,1,0)}[axis])
        turn=adsk.core.Matrix3D.create()
        turn.setToRotation(math.radians(angle),vector,adsk.core.Point3D.create(0,0,0))
        originals=[]
        for m in group['members']:
            part=sources[m['id']]
            if not part.get('snapshot'):
                raise ValueError('X/Y rotations currently require a solid body')
            bodies=self.manager.createFromFile(str(self.snapshots/(part['snapshot']+'.smt')))
            if not bodies or not bodies.count: raise ValueError('Missing frozen body '+part['name'])
            body=bodies.item(0)
            matrix=adsk.core.Matrix3D.create()
            matrix.setToRotation(math.radians(pre+m['angle']),adsk.core.Vector3D.create(0,0,1),adsk.core.Point3D.create(0,0,0))
            x,y=transform([[m['x'],m['y']]],pre)[0]
            matrix.translation=adsk.core.Vector3D.create(x/10,y/10,0)
            if not self.manager.transform(body,matrix) or not self.manager.transform(body,turn):
                raise ValueError('Rotation failed')
            bb=body.boundingBox
            originals.append((part,body,bb.minPoint.x*10,bb.minPoint.y*10,pre+m['angle']))
        updated={}
        members=[]
        rings=[]
        for part,body,x,y,rotation in originals:
            rotated=self._capture_body(body,part['name'],settings,part['sourceId'])
            retain_marks(part,rotated,axis,angle,settings['tolerance'],rotation)
            for key in ('id','quantity','rotations','grain','customAngle','angle'):
                rotated[key]=part[key]
            updated[part['id']]=rotated
            outline=transform(rotated['points'],0,x,y)
            if any(not clear(outline,r,settings['spacing']) for r in rings):
                raise ValueError('grain_match.rotation_blocked')
            rings.append(outline)
            members.append(dict(id=part['id'],angle=-pre,x=x,y=y))
        # A half turn reflects the original envelope. An edge-on assembly spans
        # the material thickness and the full interval between outer members.
        if abs(angle)%180==0:
            sx=-1 if axis=='Y' and angle%360 else 1
            sy=-1 if axis=='X' and angle%360 else 1
            proxy=[[sx*x,sy*y] for x,y in transform(group['points'],pre)]
        else:
            xs,ys=zip(*(p for r in rings for p in r))
            proxy=[[min(xs),min(ys)],[max(xs),min(ys)],[max(xs),max(ys)],[min(xs),max(ys)]]
        contours,offset=rotate_rings(proxy,[],-pre)
        for member in members:
            member['x'],member['y']=transform([[member['x'],member['y']]],-pre,-offset[0],-offset[1])[0]
        updated[group['id']]=dict(group,members=members,points=contours[0],holes=[],selectedHoles=[])
        return updated

    def rotate_body(self,record,settings,axis,angle):
        if record['kind']!='body' or not record.get('snapshot'): raise ValueError('X/Y rotations currently require a solid body')
        bodies=self.manager.createFromFile(str(self.snapshots/(record['snapshot']+'.smt')))
        if not bodies or not bodies.count: raise ValueError('Frozen body is unavailable')
        body=bodies.item(0);bb=body.boundingBox
        center=adsk.core.Point3D.create((bb.minPoint.x+bb.maxPoint.x)/2,(bb.minPoint.y+bb.maxPoint.y)/2,(bb.minPoint.z+bb.maxPoint.z)/2)
        vector=adsk.core.Vector3D.create(*{'X':(1,0,0),'Y':(0,1,0),'Z':(0,0,1)}[axis]);matrix=adsk.core.Matrix3D.create();matrix.setToRotation(math.radians(angle),vector,center)
        if not self.manager.transform(body,matrix): raise ValueError('Rotation failed')
        updated=self._capture_body(body,record['name'],settings,record['sourceId'])
        retain_marks(record,updated,axis,angle,settings['tolerance'])
        for key in ('id','quantity','rotations','grain','customAngle','angle'): updated[key]=record[key]
        return updated

    def imported_profiles(self,sketches,settings,name):
        from ..domain.contours import coincident
        curves=[];samples=[]
        for sketch in sketches:
            for curve in items(sketch.sketchCurves):
                if curve.isConstruction: continue
                geometry=curve.worldGeometry
                samples.append([[p.x*10,p.y*10] for p in strokes(geometry.evaluator,settings['tolerance'])])
                curves.append(geometry)
        if not curves: raise ValueError('File contains no closed profiles')
        chains=closed_chains(samples)
        rings=[points for points,_ in chains]
        regions=material_regions(rings)
        profiles=None
        records=[]
        for index,children in regions:
            outer=rings[index];holes=[rings[i] for i in children]
            # Native wires preserve arcs and prevent intersecting exteriors
            # from turning into extra parts in the sketch profile solver.
            face=None
            try:
                wires=[self.manager.createWireFromCurves([curves[k] for k in chains[i][1]])[0]
                       for i in [index]+children]
                if all(wires): face=self.manager.createFaceFromPlanarWires(wires)
            except RuntimeError:
                pass
            if not face:
                # Some spline types are supported by the sketch solver only.
                if profiles is None:
                    profiles=[(p,*self.profile_loops(p,settings)) for s in sketches for p in items(s.profiles)]
                tol=max(1e-5,2*settings['tolerance'])
                for profile,boundary,inner in profiles:
                    if (len(inner)==len(holes) and coincident(outer,boundary,tol) and
                            all(any(coincident(h,q,tol) for q in inner) for h in holes)):
                        face=self.manager.copy(profile.face)
                        break
            if not face: raise ValueError('Could not reconstruct native profile geometry')
            label=name if len(regions)==1 else f'{name} {len(records)+1}'
            records.append(self.freeze_face(face,outer,holes,label,sketches[0].entityToken,settings))
        return records

    def import_files(self,extension,settings,stock=False):
        app=adsk.core.Application.get();ui=app.userInterface;dialog=ui.createFileDialog();dialog.title=text('import_'+extension,settings['language']);dialog.filter=f'{extension.upper()} (*.{extension})';dialog.isMultiSelectEnabled=True
        if dialog.showOpen()!=adsk.core.DialogResults.DialogOK: return [],[]
        filenames=list(dialog.filenames);records=[];errors=[]
        if stock:
            # Stock is plugin data. Never open a Fusion document for an offcut.
            for filename in filenames:
                try: records.append(read_stock(filename,settings['tolerance']))
                except Exception as exc: errors.append(Path(filename).name+': '+str(exc))
            return records,errors
        # A separate unsaved document contains imported source sketches.
        doc=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType);doc.name='Nesting_Imports'
        design=adsk.fusion.Design.cast(app.activeProduct);root=design.rootComponent
        for filename in filenames:
            try:
                before=root.sketches.count
                if extension=='dxf':
                    options=app.importManager.createDXF2DImportOptions(filename,root.xYConstructionPlane)
                    options.isSingleSketchResult=True
                    if not app.importManager.importToTarget(options,root): raise ValueError('DXF import failed')
                else:
                    sketch=root.sketches.add(root.xYConstructionPlane)
                    from ..services.svg_import import svg_source
                    with svg_source(filename) as path:
                        if not sketch.importSVG(path,0,0,1): raise ValueError('SVG import failed')
                records.extend(self.imported_profiles(items(root.sketches)[before:],settings,Path(filename).stem))
            except Exception as exc:
                errors.append(Path(filename).name+': '+str(exc))
                for sketch in reversed(items(root.sketches)[before:]): sketch.deleteMe()
        if not records: doc.close(False)
        return records,errors

    def placed_snapshot(self,key,pose,offset):
        """Use one rigid XY transform for the result tab and direct CAD export."""
        bodies=self.manager.createFromFile(str(self.snapshots/(key+'.smt')))
        if not bodies or bodies.count!=1:
            raise ValueError('Missing frozen geometry')
        body=bodies.item(0)
        angle,x,y=pose
        matrix=adsk.core.Matrix3D.create()
        matrix.setToRotation(math.radians(angle),adsk.core.Vector3D.create(0,0,1),
                             adsk.core.Point3D.create(0,0,0))
        matrix.translation=adsk.core.Vector3D.create((x+offset)/10,y/10,0)
        if not self.manager.transform(body,matrix):
            raise ValueError('Placement transform failed')
        return body

    def show_result(self,result,session):
        from .fusion_bridges import capture,store
        payload=capture(self,result,session)
        app=adsk.core.Application.get()
        doc=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        try:
            self._populate_result(app,doc,result,session)
            root=adsk.fusion.Design.cast(app.activeProduct).rootComponent
            store(root,*payload)
            self.preview.bind_result(doc,root,{row['owner'] for row in result['missing']})
            return doc
        except Exception:
            doc.close(False)
            raise

    def _populate_result(self,app,doc,result,session):
        doc.name='Nesting_Result'
        design=adsk.fusion.Design.cast(app.activeProduct);design.designType=adsk.fusion.DesignTypes.DirectDesignType
        design.rootComponent.attributes.add('1stNesting','resultJobId',session['job_id'])
        sources={p['id']:p for p in session['state']['parts']}
        part_index=0
        for index,(sheet,offset) in enumerate(zip(result['sheets'],sheet_offsets(result['sheets']))):
            occurrence=design.rootComponent.occurrences.addNewComponent(adsk.core.Matrix3D.create());component=occurrence.component;component.name=text('sheet',session['state']['settings']['language'])+' '+str(index+1)
            sketch=component.sketches.add(component.xYConstructionPlane);sketch.name=text('sheet_boundary',session['state']['settings']['language'])
            self.draw_ring(sketch,[[x+offset,y] for x,y in sheet['points']])
            for h in sheet.get('holes',[]): self.draw_ring(sketch,[[x+offset,y] for x,y in h])
            for placement in sheet.get('parts',[]):
                source=sources[str(placement['source'])]
                key=source.get('snapshot') or source.get('profileSnapshot')
                if key:
                    pose=placement_pose(source,session['poses'][source['id']],placement)
                    body=self.placed_snapshot(key,pose,offset)
                    placed=component.bRepBodies.add(body);placed.name=source['name']
                    placed.attributes.add('1stNesting','resultPlacement',str(placement['id']))
                    placed.attributes.add('1stNesting','sourcePartIndices','['+str(part_index)+']')
                else:
                    profile=component.sketches.add(component.xYConstructionPlane);profile.name=source['name']+' (2D)'
                    profile.attributes.add('1stNesting','sourcePartIndices','['+str(part_index)+']')
                    self.draw_ring(profile,[[x+offset,y] for x,y in placement['points']])
                    for h in placement.get('holes',[]): self.draw_ring(profile,[[x+offset,y] for x,y in h])
                part_index+=1
            from ..domain.offcut import reusable_offcut
            offcut=result.get('reusableOffcutInfo') or reusable_offcut(result)
            if offcut and offcut['sheetIndex']==index:
                graphics=component.customGraphicsGroups.add()
                graphics.id='reusable-offcut'
                graphics.isSelectable=False
                for contour in [offcut['points']]+offcut['holes']:
                    points=[[x+offset,y,.05] for x,y in contour]
                    Preview._line(graphics,points+[points[0]],(0,166,102),3)
                component.attributes.add('1stNesting','reusableAreaMm2',str(offcut['area']))
                component.attributes.add('1stNesting','reusableMinWidthMm',str(offcut['minWidthMm']))
        from .result_view import draw
        right,top,bottom=draw(self,design.rootComponent,result,session)
        camera=app.activeViewport.camera
        camera.isFitView=False
        camera.cameraType=adsk.core.CameraTypes.OrthographicCameraType
        cx=right/20;cy=(top+bottom)/20
        camera.target=adsk.core.Point3D.create(cx,cy,0)
        camera.eye=adsk.core.Point3D.create(cx,cy,100+max(right,top-bottom)/10)
        camera.upVector=adsk.core.Vector3D.create(0,1,0)
        camera.setExtents(right*.115,(top-bottom)*.115)
        app.activeViewport.camera=camera
        app.activeViewport.refresh()
        return doc

    @staticmethod
    def draw_ring(sketch,points):
        for a,b in zip(points,points[1:]+points[:1]):
            sketch.sketchCurves.sketchLines.addByTwoPoints(adsk.core.Point3D.create(a[0]/10,a[1]/10,0),adsk.core.Point3D.create(b[0]/10,b[1]/10,0))
