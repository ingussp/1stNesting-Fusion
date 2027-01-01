"""Exercise native custom graphics without editing the current design."""
import importlib
import json
import math
import tempfile
import traceback

import adsk.core
import adsk.fusion


def run(package,base):
    app=adsk.core.Application.get()
    original=app.activeDocument
    preview_module=importlib.import_module(package+'.adapters.fusion_preview')
    Controller=importlib.import_module(package+'.controller').Controller
    report={'passed':[],'failed':[]}
    folder=base/'tests/native-data'
    folder.mkdir(exist_ok=True)
    def check(name,result):
        if not result:raise AssertionError(name)
        report['passed'].append(name)
    old_owner=preview_module.OWNER
    preview_module.OWNER='1stNestingAngleTest'
    controller=None
    try:
        with tempfile.TemporaryDirectory() as root:
            controller=Controller(root)
            preview=controller.geometry.preview
            doc=app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
            doc.name='1stNesting_AngleTest'
            preview.doc=doc
            design=adsk.fusion.Design.cast(app.activeProduct)
            design.designType=adsk.fusion.DesignTypes.DirectDesignType
            preview.root=design.rootComponent
            point=adsk.core.Point3D.create
            vector=adsk.core.Vector3D.create
            box=adsk.core.OrientedBoundingBox3D.create(point(0,0,0),vector(1,0,0),vector(0,1,0),12,4,1.8)
            body=controller.geometry.manager.createBox(box)
            panel=controller.geometry._capture_body(body,'Panel',controller.state['settings'],'angle-test')
            parts=[dict(panel,id='A',grain='X',customAngle=True,angle=0,quantity=2),
                   dict(panel,id='B',grain='Y',customAngle=True,angle=30,quantity=1)]
            controller.state['parts']=parts
            # Use the same validated state as a real Add Selected / Save cycle.
            controller.dispatch('save',dict(sessionId=controller.session_id,state=controller.state))
            def count_bodies():
                return sum(o.bRepBodies.count for o in preview_module.values(preview.root.allOccurrences))
            def set_quantity(qty):
                incoming=dict(controller.state,parts=[dict(controller.state['parts'][0],quantity=qty),
                                                     controller.state['parts'][1]])
                result=controller.dispatch('save',dict(sessionId=controller.session_id,state=incoming))
                check('Table retains Qty '+str(qty),result['state']['parts'][0]['quantity']==qty)
            check('One body per row',count_bodies()==2)
            preview.select({'A'})
            before=preview._owned()[0].component.id
            set_quantity(25)
            check('Positive Qty keeps one body per row',count_bodies()==2)
            check('Positive Qty reuses the same preview',preview._owned()[0].component.id==before)
            check('Positive Qty keeps one selected body',app.userInterface.activeSelections.count==1)
            set_quantity(0)
            check('Zero Qty hides the row',count_bodies()==1 and 'A' not in preview.arrows)
            set_quantity(4)
            check('Restoring Qty shows one body and arrow per row',count_bodies()==2 and
                  len(preview.arrows['A'])==1 and len(preview.arrows['B'])==1)
            parts=controller.state['parts']
            def angle(arrow):
                m=arrow[0].transform
                return math.degrees(math.atan2(m.getCell(1,0),m.getCell(0,0)))
            def update(value):
                controller.dispatch('angle_preview',dict(sessionId=controller.session_id,ids=['A','B'],angle=value))
            def fits(arrow):
                group,center,width,height,turn=arrow
                matrix=group.transform
                for x,y in [(-.35,-.105),(.35,-.105),(.35,.105),(-.35,.105)]:
                    p=point(x*max(width,height)/10,y*max(width,height)/10,0)
                    p.transformBy(matrix)
                    dx,dy=p.x-center.x,p.y-center.y
                    if abs(dx*math.cos(turn)+dy*math.sin(turn))>width/20+1e-6:return False
                    if abs(-dx*math.sin(turn)+dy*math.cos(turn))>height/20+1e-6:return False
                return True
            initial=preview._owned()[0].component.id
            for value in (45,90,120,315,37.5):
                update(value)
                for key,start in [('A',0),('B',30)]:
                    check(key+' angle '+str(value),all(abs(math.remainder(angle(a)-value+start,360))<1e-5 for a in preview.arrows[key]))
                check('Arrows inside panel bounds '+str(value),all(fits(a) for arrows in preview.arrows.values() for a in arrows))
            check('Dragging preserves CAD copies',initial==preview._owned()[0].component.id)
            check('No draft committed',[p['angle'] for p in parts]==[0,30])
            app.activeViewport.refresh()
            app.activeViewport.saveAsImageFile(str(folder/'angle-live.png'),980,680)
            update(None)
            check('Cancel restores arrows',all(abs(angle(a))<1e-6 for arrows in preview.arrows.values() for a in arrows))
            controller.dispatch('angle',dict(sessionId=controller.session_id,ids=['A','B'],angle=45))
            check('Accepted angle committed',all(p['angle']==45 for p in controller.state['parts']))
            check('Accepted arrows horizontal',all(abs(angle(a))<1e-6 for arrows in preview.arrows.values() for a in arrows))
    except Exception:
        report['failed'].append(traceback.format_exc())
    finally:
        if controller:
            temp=controller.geometry.preview.doc
            if temp and temp!=original and temp.isValid and temp.name.startswith('1stNesting_AngleTest'):
                temp.close(False)
        if original and original.isValid:original.activate()
        preview_module.OWNER=old_owner
        (folder/'ANGLE_RESULTS.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
