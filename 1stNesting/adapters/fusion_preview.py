"""Owned, unsaved Fusion preview. Source documents and bodies are never edited."""
import json
import math
import uuid
import adsk.core
import adsk.fusion
from ..domain.preview import layout
from ..i18n import text

OWNER='1stNesting'


def values(collection):return [collection.item(i) for i in range(collection.count)] if collection is not None else []


def source_ids(entity):
    """Resolve preview faces/edges, sketch curves and tree branches to rows."""
    pending=[entity];result=set()
    while pending:
        current=pending.pop()
        # Fusion's assembly proxies do not expose the attributes stored on the
        # native body/sketch. Resolve the native entity before reading the tag.
        native=getattr(current,'nativeObject',None)
        attributes=getattr(native if native is not None else current,'attributes',None)
        attribute=attributes.itemByName(OWNER,'sourceId') if attributes else None
        if attribute:
            result.add(attribute.value);continue
        body=getattr(current,'body',None)
        sketch=getattr(current,'parentSketch',None)
        if body is not None:pending.append(body)
        elif sketch is not None:pending.append(sketch)
        else:
            occurrence=adsk.fusion.Occurrence.cast(current)
            component=adsk.fusion.Component.cast(current)
            if occurrence:
                pending.extend(values(occurrence.bRepBodies));pending.extend(values(occurrence.childOccurrences))
                pending.extend(values(occurrence.component.sketches))
            elif component:
                pending.extend(values(component.bRepBodies));pending.extend(values(component.sketches));pending.extend(values(component.occurrences))
    return result


class Preview:
    def __init__(self,manager,snapshots):
        self.manager=manager;self.snapshots=snapshots;self.doc=None;self.root=None;self.signature=None
        self.selected_ids=set();self.changing_selection=False
        self.arrows={}
        self.rotated=set()
        self.bind_result(None,None,set())

    def bind_result(self,doc,root,ids):
        self.result_doc=doc
        self.result_root=root
        self.result_ids=ids

    def _in_result(self,app):
        return bool(self.result_doc and self.result_doc.isValid and app.activeDocument==self.result_doc)

    def invalidate(self):
        self.reset_angles()
        self.signature=None
        self.bind_result(None,None,set())
        self.selected_ids.clear()
        self.arrows.clear()

    def selection_from_canvas(self):
        if self.changing_selection:return None
        app=adsk.core.Application.get()
        if not self._in_result(app) and (not self._valid() or app.activeDocument!=self.doc):return None
        return set().union(*(source_ids(s.entity) for s in values(app.userInterface.activeSelections)))

    def select(self,identities):
        self.changing_selection=True
        try:
            self.selected_ids=set(identities)
            if self._in_result(adsk.core.Application.get()) and (not identities or self.result_ids.intersection(identities)):
                self._apply_selection()
                return
            self._find()
            if self._valid():
                self.doc.activate();self._apply_selection()
        finally:self.changing_selection=False

    def _apply_selection(self):
        app=adsk.core.Application.get()
        if self._in_result(app): root=self.result_root
        elif self._valid() and app.activeDocument==self.doc: root=self.root
        else: return
        selections=app.userInterface.activeSelections
        if selections is None:return
        selections.clear()
        for occurrence in values(root.allOccurrences):
            for entity in values(occurrence.bRepBodies):
                if source_ids(entity)&self.selected_ids:selections.add(entity)
            for sketch in values(occurrence.component.sketches):
                if source_ids(sketch)&self.selected_ids:selections.add(sketch.createForAssemblyContext(occurrence))
        app.activeViewport.refresh()

    def _valid(self):return self.doc is not None and self.doc.isValid

    def _find(self):
        if self._valid():return
        self.doc=None;self.root=None
        for doc in values(adsk.core.Application.get().documents):
            design=adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
            if design and design.rootComponent.attributes.itemByName(OWNER,'preview'):
                self.doc=doc;self.root=design.rootComponent;return

    def _owned(self):
        return [o for o in values(self.root.occurrences) if o.component.attributes.itemByName(OWNER,'previewContent')]

    @staticmethod
    def _line(graphics,points,color,width=2):
        coords=adsk.fusion.CustomGraphicsCoordinates.create([v/10 for p in points for v in p])
        line=graphics.addLines(coords,[],True);line.weight=width
        line.color=adsk.fusion.CustomGraphicsSolidColorEffect.create(adsk.core.Color.create(*color,255))
        line.isSelectable=False
        return line

    @staticmethod
    def frame(graphics,group,label):
        color=(57,117,181) if group.get('grain') else (190,62,43)
        top=group['top'];size=group['side']
        frame=Preview._line(graphics,[[0,top,0],[size,top,0],[size,top-size,0],[0,top-size,0],[0,top,0]],color);frame.id='perimeter'
        matrix=adsk.core.Matrix3D.create();matrix.translation=adsk.core.Vector3D.create(0,group['labelY']/10,0)
        caption=graphics.addText(label,'Arial',group['font']/10,matrix)
        caption.color=adsk.fusion.CustomGraphicsSolidColorEffect.create(adsk.core.Color.create(*color,255))
        caption.isSelectable=False

    @staticmethod
    def _arrow(graphics,pose,source):
        # A single transform moves the filled arrow and its outline together.
        group=graphics.addGroup()
        group.isSelectable=False
        # Use the original local axes, not the enlarged bounds of a turned part.
        xs,ys=zip(*source['points'])
        width,height=max(xs)-min(xs),max(ys)-min(ys)
        cx,cy=(max(xs)+min(xs))/2,(max(ys)+min(ys))/2
        turn=math.radians(pose['angle'])
        x=pose['x']-pose['offset'][0]+cx*math.cos(turn)-cy*math.sin(turn)
        y=pose['y']-pose['offset'][1]+cx*math.sin(turn)+cy*math.cos(turn)
        thickness=source.get('thickness') or 0
        length=max(width,height)*.70
        head=length*.15
        stem=head*.45
        tip=length/2
        points=[(-tip,-stem),(tip-head,-stem),(tip-head,-head),(tip,0),
                (tip-head,head),(tip-head,stem),(-tip,stem)]
        coords=adsk.fusion.CustomGraphicsCoordinates.create(
            [v/10 for a,b in points for v in (a,b,0)])
        mesh=group.addMesh(coords,[0,1,5,0,5,6,2,3,4],[],[])
        mesh.isSelectable=False
        mesh.color=adsk.fusion.CustomGraphicsSolidColorEffect.create(adsk.core.Color.create(245,2,1,255))
        Preview._line(group,[[a,b,.03] for a,b in points+[points[0]]],(0,0,0),1)
        arrow=(group,adsk.core.Vector3D.create(x/10,y/10,(thickness+1)/10),width,height,turn)
        Preview._turn_arrow(arrow,0)
        return arrow

    @staticmethod
    def _turn_arrow(arrow,degrees):
        group,center,width,height,turn=arrow
        matrix=adsk.core.Matrix3D.create()
        radians=math.radians(degrees)
        matrix.setToRotation(radians,adsk.core.Vector3D.create(0,0,1),adsk.core.Point3D.create(0,0,0))
        # Fit the 1 x 0.30 arrow envelope in the part's local rectangle.
        c,s=abs(math.cos(radians-turn)),abs(math.sin(radians-turn))
        scale=min(width/(c+.30*s),height/(s+.30*c))/max(width,height)
        for row in (0,1):
            for col in (0,1):
                matrix.setCell(row,col,matrix.getCell(row,col)*scale)
        matrix.translation=center
        group.transform=matrix

    def preview_angles(self,deltas):
        if not self._valid():return
        for identity in self.rotated | deltas.keys():
            for arrow in self.arrows.get(identity,()):
                if arrow[0].isValid:
                    self._turn_arrow(arrow,deltas.get(identity,0))
        self.rotated=set(deltas)
        app=adsk.core.Application.get()
        if app.activeDocument==self.doc:app.activeViewport.refresh()

    def reset_angles(self):
        if self.rotated:self.preview_angles({})
        self.rotated.clear()

    def sync(self,state):
        self.changing_selection=True
        try:
            self.selected_ids.intersection_update(p['id'] for p in state['parts'])
            if self._sync(state):self._apply_selection()
        finally:self.changing_selection=False

    def _sync(self,state):
        self.reset_angles()
        # Keep production quantities in the session. A positive Qty edit alone
        # must not rebuild the preview, reset its camera or disturb selection.
        parts=[dict(p,quantity=1) for p in state['parts'] if p['quantity']]
        language=state['settings']['language']
        signature=json.dumps([parts,language],sort_keys=True,allow_nan=False)
        self._find()
        if self._valid() and self.signature==signature:return
        if not parts:
            if self._valid():
                for old in self._owned():old.deleteMe()
            self.arrows.clear()
            self.signature=signature;return True
        app=adsk.core.Application.get()
        if not self._valid():
            self.doc=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType);self.doc.name='1stNesting_Preview'
            design=adsk.fusion.Design.cast(app.activeProduct);design.designType=adsk.fusion.DesignTypes.DirectDesignType
            self.root=design.rootComponent;self.root.attributes.add(OWNER,'preview',uuid.uuid4().hex)
        else:self.doc.activate()
        previous=self._owned()
        # Build a replacement first. A failure must leave the previous view intact.
        replacement=self.root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
        component=replacement.component;component.name=text('b_selected_parts_preview_mode_b',language).replace('<b>','').replace('</b>','')
        component.attributes.add(OWNER,'previewContent','1')
        sources={p['id']:p for p in parts};labels=[];groups=layout(parts);arrows={}
        try:
            for group in groups:
                occurrence=component.occurrences.addNewComponent(adsk.core.Matrix3D.create());target=occurrence.component
                label=text(group['key'],language);target.name=label
                labels.append((target,label))
                target.attributes.add(OWNER,'grain','X' if group['grain'] else 'None')
                graphics=target.customGraphicsGroups.add();graphics.isSelectable=False
                self.frame(graphics,group,label)
                for frame_pose in group['frames']:
                    from ..domain.placement import transform as project
                    source=sources[frame_pose['id']]
                    height=max(sources[m['id']].get('thickness') or 0 for m in source['members'])
                    dx,dy=frame_pose['offset']
                    outline=project(source['points'],frame_pose['angle'],frame_pose['x']-dx,frame_pose['y']-dy)
                    border=[[x,y,height+.4] for x,y in outline]
                    self._line(graphics,border+[border[0]],(0,160,91),3).id='match-'+source['id']
                    if group['grain']:
                        arrows[source['id']]=[self._arrow(graphics,frame_pose,dict(source,thickness=height))]
                for pose in group['placements']:
                    source=sources[pose['id']];identity=source['id']
                    if source.get('snapshot'):
                        bodies=self.manager.createFromFile(str(self.snapshots/(source['snapshot']+'.smt')))
                        if not bodies or not bodies.count:raise ValueError('Frozen body is unavailable')
                        body=bodies.item(0);angle=math.radians(pose['angle']);ox,oy=pose['offset']
                        transform=adsk.core.Matrix3D.create();transform.setToRotation(angle,adsk.core.Vector3D.create(0,0,1),adsk.core.Point3D.create(0,0,0))
                        transform.translation=adsk.core.Vector3D.create((pose['x']-ox)/10,(pose['y']-oy)/10,0)
                        if not self.manager.transform(body,transform):raise ValueError('Preview body transform failed')
                        copy=target.bRepBodies.add(body);copy.name=source['name']
                        copy.attributes.add(OWNER,'sourceId',pose.get('owner',identity))
                    else:
                        # Imported 2D profiles retain their contours in the preview.
                        a=math.radians(pose['angle']);c,s=math.cos(a),math.sin(a);ox,oy=pose['offset']
                        sketch=target.sketches.add(target.xYConstructionPlane);sketch.name=source['name'];sketch.areProfilesShown=False
                        sketch.attributes.add(OWNER,'sourceId',pose.get('owner',identity))
                        for ring in [source['points']]+source.get('holes',[]):
                            points=[[x*c-y*s-ox+pose['x'],x*s+y*c-oy+pose['y']] for x,y in ring]
                            for p,q in zip(points,points[1:]+points[:1]):
                                sketch.sketchCurves.sketchLines.addByTwoPoints(adsk.core.Point3D.create(p[0]/10,p[1]/10,0),adsk.core.Point3D.create(q[0]/10,q[1]/10,0))
                    if group['grain'] and 'owner' not in pose:
                        arrow=self._arrow(graphics,pose,source)
                        arrows.setdefault(pose.get('owner',identity),[]).append(arrow)
            definitions=[p for p in parts if p.get('kind')=='match']
            if definitions:
                component.attributes.add(OWNER,'textureGroups',json.dumps(definitions,ensure_ascii=False))
            for old in previous:old.deleteMe()
            # Fusion can suffix names while the replacement and old components
            # coexist. Restore the requested labels after removing old copies.
            for target,label in labels:target.name=label
        except Exception:
            replacement.deleteMe();raise
        self.arrows=arrows
        self.signature=signature
        # Fusion's default Fit can ignore custom-graphics captions/perimeters.
        # Frame the entire planned drawing, including the captions and a margin.
        right=max(max(g['side'],len(text(g['key'],language))*g['font']*.75) for g in groups)
        top=max(g['labelY']+g['font'] for g in groups);bottom=min(g['top']-g['side'] for g in groups)
        cx=right/20;cy=(top+bottom)/20;span=max(right,top-bottom)*1.2/10
        camera=app.activeViewport.camera;camera.isFitView=False;camera.cameraType=adsk.core.CameraTypes.OrthographicCameraType
        camera.target=adsk.core.Point3D.create(cx,cy,0);camera.eye=adsk.core.Point3D.create(cx,cy,span+100);camera.upVector=adsk.core.Vector3D.create(0,1,0)
        camera.setExtents(span,span)
        app.activeViewport.camera=camera;app.activeViewport.refresh()
        return True
