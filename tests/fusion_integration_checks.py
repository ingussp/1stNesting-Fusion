"""Focused integration run in isolated unsaved Fusion designs."""
import importlib
import json
import traceback
import uuid
import adsk.core
import adsk.fusion


def run(package,base):
    folder=base/'tests/native-data'
    app=adsk.core.Application.get()
    previous=app.activeDocument
    source=result=geometry=None
    log={'passed':[],'errors':[]}
    def check(name,value):
        if not value: raise AssertionError(name)
        log['passed'].append(name)
    def save():
        (folder/'INTEGRATION_RESULTS.json').write_text(json.dumps(log,indent=2),encoding='utf8')
    try:
        cad=importlib.import_module(package+'.adapters.fusion_geometry')
        view=importlib.import_module(package+'.adapters.fusion_preview')
        view.OWNER='Test'+uuid.uuid4().hex
        model=importlib.import_module(package+'.domain.model')
        report=importlib.import_module(package+'.services.report')
        geometry=cad.Geometry(folder)
        settings=dict(model.DEFAULTS,language='lv',spacing=2)
        source=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design=adsk.fusion.Design.cast(app.activeProduct)
        design.designType=adsk.fusion.DesignTypes.DirectDesignType
        root=design.rootComponent
        sketch=root.sketches.add(root.xYConstructionPlane)
        pt=adsk.core.Point3D.create
        rect=sketch.sketchCurves.sketchLines.addTwoPointRectangle
        rect(pt(0,0,0),pt(6,4,0))
        circle=sketch.sketchCurves.sketchCircles.addByCenterRadius
        circle(pt(1,1,0),.55)
        circle(pt(4,2,0),.7)
        circle(pt(4,2,0),.3)
        rect(pt(7,0,0),pt(9,2,0))
        profiles=geometry.imported_profiles([sketch],settings,'Panel')
        check('Two exteriors and one island',len(profiles)==3)
        check('Two direct holes',sorted(len(p['holes']) for p in profiles)==[0,0,2])
        face=max(cad.items(sketch.profiles),key=lambda p:p.areaProperties().area)
        root.features.extrudeFeatures.addSimple(face,adsk.core.ValueInput.createByReal(.6),adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        part=geometry.body_record(root.bRepBodies.item(0),settings)
        part.update(id='a',selectedHoles=[0])
        check('Body has two openings',len(part['holes'])==2)
        for axis,angle in [('X',180),('Y',180),('Z',90),('Z',37)]:
            rotated=geometry.rotate_body(part,settings,axis,angle)
            check(axis+str(angle)+' keeps hole',abs(model.area(part['holes'][0])-model.area(rotated['holes'][rotated['selectedHoles'][0]]))<1)
        save()
        x,y=map(max,zip(*part['points']))
        other=dict(part,id='b')
        group=dict(id='pair',name='Pair',quantity=1,grain='Y',rotations='4',kind='match',
                   members=[dict(id='a',angle=0,x=0,y=0),dict(id='b',angle=0,x=x+6,y=0)],
                   points=[[0,0],[2*x+6,0],[2*x+6,y],[0,y]],holes=[])
        state=model.validate(dict(schema=1,settings=settings,parts=[part,other,group],stock=[]))
        geometry.sync_preview(state)
        preview=geometry.preview
        check('Group has a single arrow',list(preview.arrows)==['pair'] and len(preview.arrows['pair'])==1)
        preview.preview_angles({'pair':30})
        preview.reset_angles()
        changed=geometry.turn_assembly(group,{'a':part,'b':other},settings,'X',180)
        check('Turned pair keeps marks',all(len(changed[k]['selectedHoles'])==1 for k in ('a','b')))
        app.activeViewport.saveAsImageFile(str(folder/'groups.png'),1200,850)
        sheet=dict(id='sheet',name='Test',quantity=1,points=[[0,0],[100,0],[100,80],[0,80]],holes=[])
        job,session=model.make_job(dict(state,parts=[dict(part,quantity=3)],stock=[sheet]),'integration')
        placement=dict(id='a1',source='a',rotation=0,points=part['points'])
        raw=dict(job_id='integration',sheets=[dict(sheet,parts=[placement])],unplaced=[dict(source='a')]*2)
        data=report.presentation(raw,session)
        result=geometry.show_result(data,session)
        check('Result summary',bool(preview.result_root.attributes.itemByName(view.OWNER,'resultInfo')))
        unplaced=next(o.component for o in cad.items(preview.result_root.occurrences)
                      if o.component.attributes.itemByName(view.OWNER,'unplaced'))
        check('Unplaced sample deduplicated',unplaced.bRepBodies.count==1)
        app.activeViewport.saveAsImageFile(str(folder/'result.png'),1200,850)
        preview.select({'a'})
        check('Table to unplaced in active result',app.activeDocument==result and app.userInterface.activeSelections.count==1)
        check('Unplaced to table',preview.selection_from_canvas()=={'a'})
        save()
        source.activate()
        for file in sorted((folder/'import').glob('*')):
            try:
                before=root.sketches.count
                if file.suffix=='.svg':
                    s=root.sketches.add(root.xYConstructionPlane)
                    with importlib.import_module(package+'.services.svg_import').svg_source(file) as path:
                        check(file.name+' opened',s.importSVG(path,0,0,1))
                elif file.suffix=='.dxf':
                    opt=app.importManager.createDXF2DImportOptions(str(file),root.xYConstructionPlane)
                    opt.isSingleSketchResult=True
                    check(file.name+' opened',app.importManager.importToTarget(opt,root))
                else: continue
                rows=geometry.imported_profiles(cad.items(root.sketches)[before:],settings,file.stem)
                log[file.name]=[len(rows),sum(len(p['holes']) for p in rows)]
                if file.name in ('mrs-saint-delafield.svg','henny-penny.svg'):
                    check(file.name+' topology',log[file.name]==[27,17 if file.name.startswith('mrs') else 9])
            except Exception:
                log['errors'].append(traceback.format_exc())
            save()
    except Exception:
        log['errors'].append(traceback.format_exc())
    finally:
        save()
        for doc in (result,geometry.preview.doc if geometry else None,source):
            if doc and doc.isValid: doc.close(False)
        if previous and previous.isValid: previous.activate()
