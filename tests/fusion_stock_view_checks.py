"""Opt-in Fusion test for an existing single-sheet job and its original DXF.
Set tests/native-data/stock-view.json to {"job": "<job id>", "dxf": "<path>"}.
The test changes an in-memory copy and creates one temporary document.
"""
import importlib
import json
import traceback
import adsk.core
import adsk.fusion


def run(package,base):
    out=base/'tests/native-data'
    app=adsk.core.Application.get()
    previous=app.activeDocument
    doc=None
    checks=[]
    log=dict(passed=checks,version=app.version)
    def check(message,ok):
        if not ok: raise AssertionError(message)
        checks.append(message)
    def read(path): return json.loads(path.read_text('utf8'))
    def capture(name):
        app.activeViewport.refresh()
        adsk.doEvents()
        app.activeViewport.saveAsImageFile(str(out/(name+'.png')),1200,850)
    try:
        cad=importlib.import_module(package+'.adapters.fusion_geometry')
        bridges=importlib.import_module(package+'.adapters.fusion_bridges')
        dxf=importlib.import_module(package+'.adapters.fusion_dxf')
        view=importlib.import_module(package+'.adapters.result_view')
        report=importlib.import_module(package+'.services.report')
        cfg=read(out/'stock-view.json')
        data=base/'1stNesting/data'
        job=data/'jobs'/cfg['job']
        geometry=cad.Geometry(data)
        session=read(job/'session.json')
        raw=read(job/'result.json')
        stock=session['state']['stock'][0]
        settings=session['state']['settings']
        settings['areaUnit']='m2'
        fresh=cad.read_stock(cfg['dxf'],settings['tolerance'])
        check('DXF and session match',all(stock[k]==fresh[k] for k in ('sourceId','points','holes')))
        stock['dxfContours']=fresh['dxfContours']
        raw['unplaced']=[{'source':session['state']['parts'][0]['id']}]*2
        raw['unplacedCount']=2
        result=report.presentation(raw,session)
        doc=geometry.show_result(result,session)
        root=adsk.fusion.Design.cast(app.activeProduct).rootComponent
        layers={}
        for obj in cad.items(root.occurrences):
            for key in ('resultLayer','partSheet','unplaced'):
                tag=obj.component.attributes.itemByName('1stNesting',key)
                if tag: layers[tag.value if key=='resultLayer' else key]=obj
        check('Five independent occurrences',set(layers)=={'partSheet','sheet','offcut','summary','unplaced'})
        log['summary']=root.attributes.itemByName('1stNesting','resultInfo').value
        check('Areas in square metres',log['summary'].count(' m²')==4)
        boundary=layers['sheet'].component
        curves=boundary.sketches.item(0).sketchCurves
        def circles(curves):
            return sorted((round(c.centerSketchPoint.geometry.x*10,5),round(c.centerSketchPoint.geometry.y*10,5),
                           round(c.radius*10,5)) for c in cad.items(curves.sketchCircles))
        log['circles']=circles(curves)
        check('Six lines and two exact circles',curves.sketchLines.count==6 and
              log['circles']==[(340,1000,141.5),(940,826,300)])
        missing=layers['unplaced'].component
        graphics=cad.items(missing.customGraphicsGroups.item(0))
        check('Single frame and single caption',len(graphics)==2 and sum(g.id=='perimeter' for g in graphics)==1)
        check('One example for two missing copies',missing.bRepBodies.count+missing.sketches.count==1)
        capture('stock-result')
        for key in ('offcut','sheet','summary','unplaced','partSheet'):
            obj=layers[key]
            obj.isLightBulbOn=False
            check(key+' independent visibility',not obj.isVisible and all(o.isVisible for k,o in layers.items() if k!=key))
            if key in ('offcut','sheet'): capture('stock-without-'+key)
            obj.isLightBulbOn=True
        layout=bridges.Layout(bridges.read(root)[0])
        log['exportCount']=len(list(dxf.document_parts(root,layout,geometry.manager)))
        check('CAD export includes only placed parts',log['exportCount']==result['placed'])
        sketch=boundary.sketches.add(boundary.xYConstructionPlane)
        view.draw_dxf(sketch,dict(stock,grain='Y',selectedHoles=[1]),150)
        check('Rotated and offset selection',circles(sketch.sketchCurves)==[(1150,1364,141.5)])
    except Exception:
        log['error']=traceback.format_exc()
    finally:
        if doc and doc.isValid: doc.close(False)
        if previous and previous.isValid: previous.activate()
        (out/'STOCK_VIEW_RESULTS.json').write_text(json.dumps(log,indent=2,ensure_ascii=False),encoding='utf8')
