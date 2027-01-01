"""Native checks on generated parts and a local F3D round trip."""
import copy
import importlib
import math
import tempfile
import adsk.core
import adsk.fusion


def rect(x,y,w,h):
    return [[x,y],[x+w,y],[x+w,y+h],[x,y+h]]


def bridge(a,p,b,q,width=2,identity=1):
    return dict(id=identity,first=dict(part=a,point=p),second=dict(part=b,point=q),width_mm=width)


def run(package,geometry,volume,check,export_check):
    native=importlib.import_module(package+'.adapters.fusion_bridges')
    app=adsk.core.Application.get()
    def design():
        return adsk.fusion.Design.cast(app.activeProduct)
    def component(i=0):
        return design().rootComponent.occurrences.item(i).component
    data,solids=native.active()
    check('Result embeds two source parts',len(data['sheets'][0]['parts'])==2 and bool(solids))
    assembly=native.Assembly(geometry,data,solids)
    boxes=[p['box'] for p in assembly.layout.parts]
    i,j=sorted(range(2),key=lambda k:boxes[k][1])
    x=(boxes[i][0]+boxes[i][2])/2
    recipe=assembly.layout.snapshot()
    recipe.update(bridges=[bridge(i,[x,boxes[i][3]],j,[x,boxes[j][1]])],width_mm=2)
    original=app.activeDocument
    doc=assembly.create(recipe,'en')
    check('New document for joined solids',doc!=original and doc.name.startswith('Nesting_Bridges'))
    bodies=component().bRepBodies
    check('Single connected solid',bodies.count==1 and bodies.item(0).isSolid and bodies.item(0).lumps.count==1)
    body=bodies.item(0)
    check('Solid volume includes only exposed 6 x 2 x 18 mm connector',abs(body.volume-2*volume-.216)<1e-5)
    check('Four blind top bores retained',sum(f.loops.count-1 for f in
        [body.faces.item(k) for k in range(body.faces.count)] if abs(f.pointOnFace.z-1.8)<1e-6)>=4)
    check('No duplicate cutting sketch',component().sketches.count==1)
    check('Original result still has two separate solids',original.products.itemByProductType(
        'DesignProductType').rootComponent.occurrences.item(0).component.bRepBodies.count==2)
    original_dxf=export_check('bridges',12,4,1)
    with tempfile.TemporaryDirectory() as folder:
        export=design().exportManager
        options=export.createFusionArchiveExportOptions(folder+'/bridge.f3d')
        check('Local archive exported',export.execute(options))
        reopened=app.importManager.importToNewDocument(app.importManager.createFusionArchiveImportOptions(folder+'/bridge.f3d'))
        check('Archive reopened',bool(reopened))
        recovered,raw=native.active()
        check('Reopened DXF geometry retained',original_dxf==export_check('reopened',12,4,1))
        check('Bridge width, endpoints and SMT survived F3D',recovered['bridges']==recipe['bridges'] and raw==solids)
        editor=native.Assembly(geometry,recovered,raw)
        recovered['bridges']=[]
        split=editor.create(recovered,'en')
        check('Removing last bridge restores both originals',component().bRepBodies.count==2 and
              all(abs(component().bRepBodies.item(k).volume-volume)<1e-5 for k in range(2)))
        split.close(False)
        reopened.close(False)

    def planar(x):
        return dict(points=rect(x,10,20,30),name='Profile',holes=[])
    a,b,c=planar(5),planar(35),planar(65)
    a['holes']=[rect(10,20,5,5)]
    sheet=dict(points=rect(0,0,90,60),parts=[a,b,c],holes=[])
    profiles=dict(version=1,units='mm',sheets=[sheet,copy.deepcopy(sheet)],bridges=[
        bridge(0,[25,15],1,[35,15],3.25),bridge(3,[25,15],4,[35,35],2,2)])
    flat=native.Assembly(geometry,profiles,{})
    result=flat.create(profiles,'lv')
    check('Two sheets with individual networks',design().rootComponent.occurrences.count==2)
    check('Standalone part kept on both sheets',all(component(i).bRepBodies.count==2 for i in range(2)))
    face=component().bRepBodies.item(0)
    check('One 2D face with hole and no internal seams',not face.isSolid and face.faces.count==1 and face.faces.item(0).loops.count==2)
    check('Planar union has exact net area',abs(face.area*100-1207.5)<.001)
    check('Second sheet translated by width + 50 mm',abs(component(1).bRepBodies.item(0).boundingBox.minPoint.x-14.5)<.001)
    export_check('two-sheets',42,0,4)
    check('Latvian joined body name',face.name.startswith('Apvienot'))
    result.close(False)

    mixed=copy.deepcopy(recipe)
    mixed['sheets'][0]['parts'][0]['snapshot']=None
    test=native.Assembly(geometry,mixed,solids)
    result=test.create(mixed,'en')
    check('Mixed network is one planar cutting face',component().bRepBodies.count==1 and
          not component().bRepBodies.item(0).isSolid and component().bRepBodies.item(0).faces.count==1)
    result.close(False)
    invalid=copy.deepcopy(recipe)
    invalid['bridges'][0]['second']['part']=i
    count=app.documents.count
    try:
        assembly.create(invalid,'en')
        raise AssertionError('Bad bridge accepted')
    except ValueError:
        check('Invalid bridge produces no document',app.documents.count==count)
    # Different material thicknesses, real through holes and mixed output.
    import base64
    from pathlib import Path
    manager=geometry.manager
    point=adsk.core.Point3D.create
    vector=adsk.core.Vector3D.create
    pair=copy.deepcopy(profiles)
    pair['sheets']=pair['sheets'][:1]
    pair['bridges']=pair['bridges'][:1]
    pair['sheets'][0]['parts']=pair['sheets'][0]['parts'][:2]
    base_volume=0
    sources={}
    with tempfile.TemporaryDirectory() as folder:
        for i,p in enumerate(pair['sheets'][0]['parts']):
            height=.6 if i==0 else .9
            box=adsk.core.OrientedBoundingBox3D.create(point(1,1.5,height/2),vector(1,0,0),vector(0,1,0),2,3,height)
            block=manager.createBox(box)
            drill=manager.createCylinderOrCone(point(1,1.5,-1),.2,point(1,1.5,2),.2)
            check('Cut real through hole '+str(i),manager.booleanOperation(block,drill,adsk.fusion.BooleanTypes.DifferenceBooleanType))
            base_volume+=block.volume
            path=Path(folder)/(str(i)+'.smt')
            manager.exportToFile([block],str(path))
            sources[str(i)]=base64.b64encode(path.read_bytes()).decode('ascii')
            p.update(snapshot=str(i),pose=[0,5+i*30,10],holes=[])
    test=native.Assembly(geometry,pair,sources)
    check('Physical hole contours extracted',all(len(p['holes'])==1 for p in test.layout.parts))
    group=next(test.layout.groups())
    body=test.fuse(group)
    check('Unequal thickness common height',abs(body.volume-base_volume-.195)<1e-5)
    check('Through holes kept in solid',body.isSolid and body.lumps.count==1)
    projector=importlib.import_module(package+'.adapters.fusion_dxf')
    entities=list(projector.project(body).entities())
    check('DXF contains two real through holes exactly once',sum(k=='CIRCLE' for k,t in entities)==2)
    group['parts'][1]['snapshot']=None
    face=test.fuse(group)
    check('Through holes kept in mixed profile',face.faces.count==1 and face.faces.item(0).loops.count==3)
    cross_parts=[dict(name='P',points=rect(x,y,10,10),holes=[]) for x,y in [(0,20),(40,20),(20,0),(20,40)]]
    crossed=dict(version=1,units='mm',sheets=[dict(points=rect(0,0,50,50),parts=cross_parts)],bridges=[
        bridge(0,[10,25],1,[40,25]),bridge(2,[25,10],3,[25,40],2,2)])
    test=native.Assembly(geometry,crossed,{})
    merged=test.fuse(next(test.layout.groups()))
    check('Crossing strips create one face without double-counting',abs(merged.area*100-516)<.001)
    doc.activate()
