import importlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import time
import traceback
import adsk.core
import adsk.fusion

BASE=Path(__file__).resolve().parents[2]
ROOT=BASE/'1stNesting'


def run(context):
    report={'passed':[],'failed':[],'fusionVersion':adsk.core.Application.get().version}
    engine=None
    try:
        spec=importlib.util.spec_from_file_location('nesting_integration',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
        module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
        model=importlib.import_module('nesting_integration.domain.model')
        geometry_module=importlib.import_module('nesting_integration.adapters.fusion_geometry')
        engine_module=importlib.import_module('nesting_integration.services.engine')
        reports=importlib.import_module('nesting_integration.services.report')
        app=adsk.core.Application.get();doc=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType);doc.name='Nesting_Integration_Source'
        design=adsk.fusion.Design.cast(app.activeProduct);design.designType=adsk.fusion.DesignTypes.DirectDesignType;root=design.rootComponent
        settings=dict(model.DEFAULTS,threads=1,margin=3,spacing=2)
        geometry=geometry_module.Geometry(BASE/'tests/native-data')
        def check(name,condition):
            if not condition: raise AssertionError(name)
            report['passed'].append(name)
        sketch=root.sketches.add(root.xYConstructionPlane);sketch.name='Rectangle 100 x 60 mm'
        sketch.sketchCurves.sketchLines.addTwoPointRectangle(adsk.core.Point3D.create(0,0,0),adsk.core.Point3D.create(10,6,0))
        profile=sketch.profiles.item(0);record=geometry.profile_record(profile,settings)
        check('Sketch cm-to-mm area = 6000 mm²',abs(model.area(record['points'])-6000)<1e-6)
        extrude=root.features.extrudeFeatures.addSimple(profile,adsk.core.ValueInput.createByReal(1.8),adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
        body=extrude.bodies.item(0);body.name='Test plate 18 mm';solid=geometry.body_record(body,settings)
        check('Solid thickness = 18 mm',abs(solid['thickness']-18)<.001)
        check('Solid footprint = 6000 mm²',abs(model.area(solid['points'])-6000)<1e-5)
        rotated=geometry.rotate_body(solid,settings,'X',180)
        check('Flip preserves thickness and area',abs(rotated['thickness']-18)<.001 and abs(model.area(rotated['points'])-6000)<1e-4)
        circle=root.sketches.add(root.xYConstructionPlane);circle.sketchCurves.sketchCircles.addByCenterRadius(adsk.core.Point3D.create(0,0,0),2)
        round_part=geometry.profile_record(circle.profiles.item(0),settings,'Circle 40 mm')
        check('Circular contour within tessellation tolerance',abs(model.area(round_part['points'])-math.pi*400)<2)
        solid['quantity']=2;solid['rotations']='[90]'
        state=dict(schema=1,settings=settings,parts=[solid,round_part],stock=[dict(id='sheet',name='Sheet 300 x 200',quantity=1,grain='None',width=300,height=200,points=[[0,0],[300,0],[300,200],[0,200]],holes=[])])
        engine=engine_module.Engine(ROOT/'clinesting/windows-x86_64/clinesting.exe',BASE/'tests/native-data')
        engine.start(state);engine.session['inputParts']=engine.job['parts'];deadline=time.monotonic()+25
        while engine.busy and time.monotonic()<deadline:
            engine.poll();adsk.doEvents();time.sleep(.05)
        engine.poll();check('Real CLI accepts Fusion contours',engine.status=='completed')
        check('Real CLI places all three instances',engine.result['placed']==3)
        result=reports.presentation(engine.result,engine.session)
        target=geometry.show_result(result,engine.session)
        result_design=adsk.fusion.Design.cast(app.activeProduct)
        bodies=[body for occ in geometry_module.items(result_design.rootComponent.occurrences) for body in geometry_module.items(occ.component.bRepBodies) if body.isSolid]
        check('Result reconstructs two BRep solids',len(bodies)==2)
        check('Result retains exact volume',all(abs(b.volume-108)<1e-5 for b in bodies))
        placements=[p for s in result['sheets'] for p in s['parts'] if p['source']==solid['id']]
        for b,p in zip(bodies,placements):
            bb=b.boundingBox
            check('BRep placement matches CLI XY '+str(p['id']),abs(bb.minPoint.x*10-min(q[0] for q in p['points']))<.001 and abs(bb.minPoint.y*10-min(q[1] for q in p['points']))<.001)
        (BASE/'INTEGRATION-REPORT.svg').write_text(reports.svg_report(engine.result,engine.session),encoding='utf-8')
        report['job_id']=engine.job['job_id'];report['result']=str(engine.folder/'result.json')
        app.activeViewport.saveAsImageFile(str(BASE/'FUSION-result.png'),1400,850)
    except Exception:
        report['failed'].append(traceback.format_exc())
    finally:
        if engine: engine.close()
        (BASE/'INTEGRATION_RESULTS.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        adsk.core.Application.get().userInterface.messageBox('1st Nesting integration tests: '+str(len(report['passed']))+' passed, '+str(len(report['failed']))+' failed.\nReport: '+str(BASE/'INTEGRATION_RESULTS.json'))
