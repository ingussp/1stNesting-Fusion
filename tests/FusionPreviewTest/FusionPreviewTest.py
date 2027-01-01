"""Run inside Fusion. Only generated unsaved test documents are modified."""
import copy
import importlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import traceback
import adsk.core
import adsk.fusion

BASE=Path(__file__).resolve().parents[2];ROOT=BASE/'1stNesting'


def run(context):
    app=adsk.core.Application.get();report=dict(passed=[],failed=[],fusionVersion=app.version)
    def check(name,condition):
        if not condition:raise AssertionError(name)
        report['passed'].append(name)
    try:
        for name in list(sys.modules):
            if name=='nesting_preview_tests' or name.startswith('nesting_preview_tests.'):del sys.modules[name]
        spec=importlib.util.spec_from_file_location('nesting_preview_tests',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        if (BASE/'tests/native-data/stock-view.json').exists():
            checks=importlib.util.spec_from_file_location('stock_view_checks',BASE/'tests/fusion_stock_view_checks.py')
            stocktest=importlib.util.module_from_spec(checks);checks.loader.exec_module(stocktest)
            stocktest.run(spec.name,BASE)
            return
        if (BASE/'tests/native-data/integration-only').exists():
            checks=importlib.util.spec_from_file_location('integration_checks',BASE/'tests/fusion_integration_checks.py')
            integration=importlib.util.module_from_spec(checks);checks.loader.exec_module(integration)
            integration.run(spec.name,BASE)
            return
        if (BASE/'tests/native-data/angle-only').exists():
            checks=importlib.util.spec_from_file_location('angle_checks',BASE/'tests/fusion_angle_checks.py')
            angle_checks=importlib.util.module_from_spec(checks);checks.loader.exec_module(angle_checks)
            angle_checks.run(spec.name,BASE)
            return
        cad=importlib.import_module(spec.name+'.adapters.fusion_geometry')
        view=importlib.import_module(spec.name+'.adapters.fusion_preview');view.OWNER='1stNestingPreviewTest'
        model=importlib.import_module(spec.name+'.domain.model')
        for document in cad.items(app.documents):
            if document.name.startswith('1stNesting_Test_Source'):document.close(False)
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType).name='1stNesting_Test_Source'
        design=adsk.fusion.Design.cast(app.activeProduct);design.designType=adsk.fusion.DesignTypes.DirectDesignType;root=design.rootComponent
        sketch=root.sketches.add(root.xYConstructionPlane)
        sketch.sketchCurves.sketchLines.addTwoPointRectangle(adsk.core.Point3D.create(0,0,0),adsk.core.Point3D.create(12,8,0))
        root.features.extrudeFeatures.addSimple(sketch.profiles.item(0),adsk.core.ValueInput.createByReal(1.8),adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        def bore(x,y,z,distance):
            plane=root.xYConstructionPlane
            if z:
                definition=root.constructionPlanes.createInput();definition.setByOffset(plane,adsk.core.ValueInput.createByReal(z));plane=root.constructionPlanes.add(definition)
            hole=root.sketches.add(plane);hole.sketchCurves.sketchCircles.addByCenterRadius(adsk.core.Point3D.create(x,y,0),.4)
            root.features.extrudeFeatures.addSimple(hole.profiles.item(0),adsk.core.ValueInput.createByReal(distance),adsk.fusion.FeatureOperations.CutFeatureOperation)
        bore(3,3,1.8,-.5);bore(8,5,1.8,-.5);bore(6,4,0,.4)
        source=root.bRepBodies.item(0);source.name='Plate: 2 top bores, 1 bottom bore';volume=source.volume
        geometry=cad.Geometry(BASE/'tests/native-data');settings=dict(model.DEFAULTS,language='en')
        record=geometry.body_record(source,settings)
        check('Top side with two blind bores is selected',len(record['machiningContours'])==2)
        frozen=geometry.manager.createFromFile(str(geometry.snapshots/(record['snapshot']+'.smt'))).item(0)
        faces=[f for f in cad.items(frozen.faces) if adsk.core.Plane.cast(f.geometry)]
        top=max(faces,key=lambda f:f.pointOnFace.z)
        check('Frozen top face has two inner loops',sum(not l.isOuter for l in cad.items(top.loops))==2)
        check('Frozen copy retains exact volume',abs(frozen.volume-volume)<1e-7)
        check('Blind bores on both sides are not nesting holes',not record['holes'])
        # Cut only the in-memory copy. Drill through the floor of a wider pocket.
        step=geometry.manager.createCylinderOrCone(adsk.core.Point3D.create(3,3,-1),.2,
                                                   adsk.core.Point3D.create(3,3,3),.2)
        stepped=geometry.manager.copy(source)
        check('Cut stepped bore',geometry.manager.booleanOperation(stepped,step,adsk.fusion.BooleanTypes.DifferenceBooleanType))
        contour=geometry._capture_body(stepped,'Stepped bore',settings,'sample')
        check('Only the narrow through opening is available',len(contour['holes'])==1 and
              abs(cad.area(contour['holes'][0])-math.pi*4)<.2 and not contour['selectedHoles'])
        turned=geometry.manager.copy(source);matrix=adsk.core.Matrix3D.create();matrix.setToRotation(math.pi/2,adsk.core.Vector3D.create(1,0,0),adsk.core.Point3D.create(0,0,0));geometry.manager.transform(turned,matrix)
        # Temporary bodies have no stable document token; add the rotated copy
        # to our generated source document before the same public extraction.
        turned_source=root.bRepBodies.add(turned);turned_source.name='Upright machined panel'
        upright=geometry.body_record(turned_source,settings)
        check('Upright panel is laid flat with machining up',len(upright['machiningContours'])==2 and abs(upright['thickness']-18)<1e-5)
        # When the user's cabinet is open, exercise its previously unsupported
        # edge-milled side panels using transient copies only.
        for document in cad.items(app.documents):
            if document.name!='3 durvju skapis 2 atvilknes':continue
            cabinet=adsk.fusion.Design.cast(document.products.itemByProductType('DesignProductType'))
            for occurrence in cad.items(cabinet.rootComponent.allOccurrences):
                for body in cad.items(occurrence.bRepBodies):
                    if body.name not in ('L sans','K Sans'):continue
                    projected=geometry.body_record(body,settings)
                    check('Cabinet milled side silhouette: '+occurrence.fullPathName,bool(projected['points']))
        parts=[]
        for i in range(7):
            p=copy.deepcopy(record);p.update(id='test_'+str(i),name='Panel '+str(i+1));parts.append(p)
        parts[0].update(grain='X',quantity=2);parts[1].update(grain='Y');parts[2].update(grain='Y',customAngle=True,angle=30)
        state=dict(schema=1,parts=parts,stock=[],settings=settings)
        geometry.sync_preview(state);preview=geometry.preview;preview.doc.name='1stNesting_Test_Preview';doc=preview.doc
        def groups():return [o.component for o in cad.items(preview._owned()[0].component.occurrences)]
        groups_now=groups();report['groupNames']=[g.name for g in groups_now]
        captions=[next(adsk.fusion.CustomGraphicsText.cast(e).formattedText for e in cad.items(g.customGraphicsGroups.item(0)) if adsk.fusion.CustomGraphicsText.cast(e)) for g in groups_now]
        check('Two labelled preview groups exist',len(groups_now)==2 and captions==['Parts without texture direction','Parts with texture direction'])
        check('One preview body per active row',sum(g.bRepBodies.count for g in groups_now)==7)
        coordinates=[next(adsk.fusion.CustomGraphicsLines.cast(e).coordinates.coordinates for e in cad.items(g.customGraphicsGroups.item(0)) if e.id=='perimeter') for g in groups_now]
        boxes=[(min(c[0::3]),min(c[1::3]),max(c[0::3]),max(c[1::3])) for c in coordinates]
        report['perimeters']=boxes
        check('Preview perimeter is square',all(abs((b[2]-b[0])-(b[3]-b[1]))<1e-4 for b in boxes))
        check('Texture group is below the ordinary group',boxes[1][3]<boxes[0][1])
        for g in groups_now:
            for body in cad.items(g.bRepBodies):
                check('Copy volume retained: '+body.name,abs(body.volume-volume)<1e-7)
                face=max((f for f in cad.items(body.faces) if adsk.core.Plane.cast(f.geometry)),key=lambda f:f.pointOnFace.z)
                check('Machining remains up: '+body.name,sum(not l.isOuter for l in cad.items(face.loops))==2)
        first=preview._owned()[0];geometry.sync_preview(state)
        check('Unchanged saves do not recreate the preview',preview._owned()[0].component.id==first.component.id)
        preview.select({'test_0','test_3'})
        report['selectionDiagnostics']=dict(count=app.userInterface.activeSelections.count,activePreview=app.activeDocument==preview.doc,occurrences=[dict(path=o.fullPathName,bodies=[dict(name=b.name,ids=sorted(view.source_ids(b))) for b in cad.items(o.bRepBodies)]) for o in cad.items(preview.root.allOccurrences)])
        check('Table selection highlights one body per selected row',app.userInterface.activeSelections.count==2)
        check('Native multi-selection resolves to two table rows',preview.selection_from_canvas()=={'test_0','test_3'})
        selected_body=app.userInterface.activeSelections.item(0).entity
        app.userInterface.activeSelections.clear();app.userInterface.activeSelections.add(selected_body.faces.item(0))
        check('Selecting a face resolves to its part',preview.selection_from_canvas()==view.source_ids(selected_body))
        app.userInterface.activeSelections.clear();app.userInterface.activeSelections.add(selected_body.edges.item(0))
        check('Selecting an edge resolves to its part',preview.selection_from_canvas()==view.source_ids(selected_body))
        branch=preview._owned()[0].component.occurrences.item(0)
        check('Selecting a tree group resolves its rows',view.source_ids(branch)=={'test_3','test_4','test_5','test_6'})
        app.userInterface.activeSelections.clear()
        check('Clearing native selection clears row identities',preview.selection_from_canvas()==set())
        source.parentComponent.parentDesign.parentDocument.activate()
        check('Original document selection is ignored',preview.selection_from_canvas() is None)
        profile=dict(id='profile_test',name='Imported profile',kind='profile',quantity=5,grain='None',points=[[0,0],[20,0],[20,12],[0,12]],holes=[])
        parts.append(profile);geometry.sync_preview(state);preview.select({'profile_test'})
        check('Table selection highlights a 2D sketch',app.userInterface.activeSelections.count==1 and adsk.fusion.Sketch.cast(app.userInterface.activeSelections.item(0).entity) is not None)
        sketch=adsk.fusion.Sketch.cast(app.userInterface.activeSelections.item(0).entity)
        app.userInterface.activeSelections.clear();app.userInterface.activeSelections.add(sketch.sketchCurves.sketchLines.item(0))
        check('Selecting a 2D curve resolves to its row',preview.selection_from_canvas()=={'profile_test'})
        parts.pop();preview.select({'test_0','test_3'})
        parts[0]['grain']='None';parts[1]['quantity']=0;geometry.sync_preview(state)
        check('Toggle/quantity edits reuse the document',preview.doc==doc and sum(g.bRepBodies.count for g in groups())==6)
        check('Grain group loses the toggled copies',groups()[1].bRepBodies.count==1)
        check('Selection survives group and quantity rebuild',preview.selection_from_canvas()=={'test_0','test_3'} and app.userInterface.activeSelections.count==2)
        check('Source models are unchanged',root.bRepBodies.count==2 and abs(source.volume-volume)<1e-7)
        empty=dict(state,parts=[]);geometry.reset_preview();geometry.sync_preview(empty)
        check('Fresh empty session clears previous copies',len(preview._owned())==0)
        geometry.sync_preview(state);doc=preview.doc;doc.close(False);geometry.sync_preview(state)
        check('Closed preview document is recreated',preview.doc.isValid and preview.doc!=doc)
        preview.doc.name='1stNesting_Test_Preview'
        app.activeViewport.saveAsImageFile(str(BASE.parent/'Fusion-preview-tests.png'),1600,1100)
        for document in cad.items(app.documents):
            product=adsk.fusion.Design.cast(document.products.itemByProductType('DesignProductType'))
            if product and product.rootComponent.attributes.itemByName('1stNesting','preview'):
                document.activate();app.activeViewport.saveAsImageFile(str(BASE.parent/'Fusion-preview-cabinet.png'),1600,1100);break
        import time
        service=importlib.import_module(spec.name+'.services.engine')
        presentation=importlib.import_module(spec.name+'.services.report').presentation
        first=dict(copy.deepcopy(record),id='left',name='Matched L',quantity=1)
        second=dict(copy.deepcopy(record),id='right',name='Matched R',quantity=1)
        xs,ys=zip(*record['points'])
        w,h=max(xs)-min(xs),max(ys)-min(ys)
        check('Projected machining and edge geometry available',len(record['displayEdges'])>=6)
        pair=dict(id='pair',name='Matched panels',quantity=1,kind='match',grain='None',
                  rotations='4',holes=[],points=[[0,0],[2*w+6,0],[2*w+6,h],[0,h]],
                  members=[dict(id='left',angle=0,x=-min(xs),y=-min(ys)),
                           dict(id='right',angle=-180,x=w+6+max(xs),y=max(ys))])
        stock=dict(id='sheet',name='Test',quantity=1,grain='X',width=500,height=500,
                   points=[[0,0],[500,0],[500,500],[0,500]],holes=[])
        test=model.validate(dict(state,parts=[first,second,pair],stock=[stock]))
        geometry.sync_preview(test)
        check('Two solids in one match preview',len(groups())==1 and groups()[0].bRepBodies.count==2)
        check('Assembly recipe present',bool(preview._owned()[0].component.attributes.itemByName(view.OWNER,'textureGroups')))
        preview.select({'pair'})
        check('Match selects both copies',app.userInterface.activeSelections.count==2)
        check('Canvas returns group ID',preview.selection_from_canvas()=={'pair'})
        for axis,angle in [('X',180),('Y',180),('X',90),('Y',90)]:
            try:
                changed=geometry.turn_assembly(pair,{'left':first,'right':second},settings,axis,angle)
                rotated=dict(test,parts=[changed[k] for k in ('left','right','pair')])
                model.make_job(rotated,'rotated')
                check('Rigid turn '+axis+str(angle),axis!='Y' or angle==180)
                if angle==180:
                    check('Turn reveals bottom bore '+axis,len(changed['left']['machiningContours'])==1)
            except ValueError as exc:
                check('Overlapping turn blocked',axis=='Y' and angle==90 and str(exc)=='grain_match.rotation_blocked')
        test['parts'][-1]['grain']='Y'
        geometry.sync_preview(test)
        boxes=sorted((b.boundingBox.minPoint.y,b.boundingBox.maxPoint.y) for b in cad.items(groups()[0].bRepBodies))
        check('Y grain aligns pair with 6 mm gap',abs(10*(boxes[1][0]-boxes[0][1])-6)<.01)
        engine=service.Engine(ROOT/'clinesting/windows-x86_64/clinesting.exe',BASE/'tests/native-data')
        try:
            engine.start(test)
            deadline=time.monotonic()+15
            while engine.busy and time.monotonic()<deadline:
                engine.poll()
                time.sleep(.04)
            engine.poll()
            check('Native match calculation '+str(engine.error),engine.status=='completed')
            output=presentation(engine.result,engine.session)
            result=geometry.show_result(output,engine.session)
            result.name='1stNesting_Test_Matched'
            component=adsk.fusion.Design.cast(app.activeProduct).rootComponent.occurrences.item(0).component
            check('Paired solids reconstructed',component.bRepBodies.count==2)
            offcut=next(o.component for o in cad.items(adsk.fusion.Design.cast(app.activeProduct).rootComponent.occurrences)
                        if o.component.attributes.itemByName('1stNesting','reusableAreaMm2'))
            check('Reusable offcut independent of parts',offcut!=component)
            check('Green perimeter present',offcut.customGraphicsGroups.item(0).count>0)
            placements={p['id']:p for p in output['sheets'][0]['parts']}
            for body in cad.items(component.bRepBodies):
                placement=placements[body.attributes.itemByName('1stNesting','resultPlacement').value]
                xx,yy=zip(*placement['points'])
                bb=body.boundingBox
                check('Match BRep position '+body.name,abs(bb.minPoint.x*10-min(xx))<.01 and abs(bb.minPoint.y*10-min(yy))<.01)
                top=max((f for f in cad.items(body.faces) if adsk.core.Plane.cast(f.geometry)),key=lambda f:f.pointOnFace.z)
                check('Bores up and volume intact '+body.name,top.loops.count==3 and abs(body.volume-volume)<1e-6)
        finally:
            engine.close()
        dxf=importlib.import_module(spec.name+'.adapters.fusion_dxf')
        writer=importlib.import_module(spec.name+'.services.cad_dxf')
        dxf_dir=BASE/'tests/native-data/dxf'
        dxf_dir.mkdir(exist_ok=True)
        def export_check(name,lines,circles,layers):
            filename,parts=dxf.source(geometry,engine)
            path=writer.save(dxf_dir/name,parts)
            rows=path.read_text().splitlines()
            tags=[(k.strip(),v) for k,v in zip(rows[::2],rows[1::2])]
            check(name+' DXF units mm',('9','$INSUNITS') in tags and tags[tags.index(('9','$INSUNITS'))+1]==('70','4'))
            check(name+' DXF lines '+str(tags.count(('0','LINE'))),tags.count(('0','LINE'))==lines)
            check(name+' DXF circles '+str(tags.count(('0','CIRCLE'))),tags.count(('0','CIRCLE'))==circles)
            check(name+' DXF layers',len(set(v for k,v in tags if k=='8' and v!='0'))==layers)
            from collections import Counter
            ends=Counter()
            for n,tag in enumerate(tags):
                if tag!=('0','LINE'): continue
                fields=dict(tags[n+1:n+12])
                for a,b in [('10','20'),('11','21')]:
                    ends[fields['8'],round(float(fields[a]),6),round(float(fields[b]),6)]+=1
            check(name+' DXF closed contours',bool(ends) and all(count==2 for count in ends.values()))
            return path.read_bytes()
        placed=export_check('matched',8,4,2)
        direct=writer.save(dxf_dir/'direct',dxf.calculated_parts(geometry,output,engine.session))
        check('No result tab needed for identical DXF',direct.read_bytes()==placed)
        temp=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        try:
            root=adsk.fusion.Design.cast(app.activeProduct).rootComponent
            options=app.importManager.createDXF2DImportOptions(str(direct),root.xYConstructionPlane)
            check('Fusion can reimport the CAD DXF',app.importManager.importToTarget(options,root))
            radii=[c.radius for sk in cad.items(root.sketches) for c in cad.items(sk.sketchCurves.sketchCircles)]
            check('Reimport retains four 8 mm bores',len(radii)==4 and all(abs(r-.4)<1e-6 for r in radii))
            sketch=root.sketches.add(root.xYConstructionPlane)
            point=adsk.core.Point3D.create
            sketch.sketchCurves.sketchCircles.addByCenterRadius(point(9,8,0),2)
            profile=geometry.profile_record(sketch.profiles.item(0),settings)
            bodies=geometry.manager.createFromFile(str(geometry.snapshots/(profile['profileSnapshot']+'.smt')))
            entities=list(dxf.project(bodies.item(0)).entities())
            check('Circular sketch preserved as a 40 mm circle',len(entities)==1 and entities[0][0]=='CIRCLE' and abs(dict(entities[0][1])[40]-20)<1e-6)
            check('Frozen profile normalized in mm',abs(dict(entities[0][1])[10]-20)<.02)
            sketch=root.sketches.add(root.xYConstructionPlane)
            arc=sketch.sketchCurves.sketchArcs.addByCenterStartSweep(point(0,0,0),point(1,0,0),math.pi)
            sketch.sketchCurves.sketchLines.addByTwoPoints(arc.startSketchPoint,arc.endSketchPoint)
            profile=geometry.profile_record(sketch.profiles.item(0),settings)
            bodies=geometry.manager.createFromFile(str(geometry.snapshots/(profile['profileSnapshot']+'.smt')))
            half=dxf.project(bodies.item(0))
            writer.save(dxf_dir/'half',[(0,'Arc',half)])
            check('Semicircle remains an ARC and LINE',[k for k,t in half.entities()]==['LINE','ARC'])
            sketch=root.sketches.add(root.xYConstructionPlane)
            pt=adsk.core.ObjectCollection.create()
            for x,y in [(0,0),(1,1),(3,.5),(4,0)]:
                pt.add(point(x,y,0))
            fit=sketch.sketchCurves.sketchFittedSplines.add(pt)
            sketch.sketchCurves.sketchLines.addByTwoPoints(fit.startSketchPoint,fit.endSketchPoint)
            profile=geometry.profile_record(sketch.profiles.item(0),settings)
            bodies=geometry.manager.createFromFile(str(geometry.snapshots/(profile['profileSnapshot']+'.smt')))
            curve=dxf.project(bodies.item(0))
            writer.save(dxf_dir/'spline',[(0,'Spline',curve)])
            for name in ('half','spline'):
                options=app.importManager.createDXF2DImportOptions(str(dxf_dir/(name+'.dxf')),root.xYConstructionPlane)
                check('Fusion reimports '+name,app.importManager.importToTarget(options,root))
            check('Fitted curve kept as SPLINE',[k for k,t in curve.entities()]==['LINE','SPLINE'])
        finally:
            temp.close(False)
            result.activate()
        bridge_spec=importlib.util.spec_from_file_location('nesting_bridge_checks',BASE/'tests/fusion_bridge_checks.py')
        bridge_checks=importlib.util.module_from_spec(bridge_spec);bridge_spec.loader.exec_module(bridge_checks)
        bridge_checks.run(spec.name,geometry,volume,check,export_check)
        result_spec=importlib.util.spec_from_file_location('nesting_result_checks',BASE/'tests/fusion_result_checks.py')
        result_checks=importlib.util.module_from_spec(result_spec);result_spec.loader.exec_module(result_checks)
        result_checks.run(BASE,cad,check,report)
    except Exception:report['failed'].append(traceback.format_exc())
    folder=BASE/'tests/native-data';folder.mkdir(exist_ok=True)
    (folder/'PREVIEW_RESULTS.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    app.userInterface.messageBox('1stNesting preview tests: '+str(len(report['passed']))+' passed, '+str(len(report['failed']))+' failed.')
