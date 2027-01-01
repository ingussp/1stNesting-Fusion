"""Optional native reconstruction audit for an explicitly selected local job."""
import json
from pathlib import Path
import adsk.core
import adsk.fusion


def run(base,cad,check,report):
    request=base/'tests/native-data/result-job-path.txt'
    if not request.exists():return
    folder=Path(request.read_text(encoding='utf-8').strip())
    session=json.loads((folder/'session.json').read_text(encoding='utf-8'))
    result=json.loads((folder/'result.json').read_text(encoding='utf-8'))
    from importlib import import_module
    result=import_module(cad.__package__.rsplit('.',1)[0]+'.services.report').presentation(result,session)
    geometry=cad.Geometry(base/'1stNesting/data');manager=geometry.manager
    doc=geometry.show_result(result,session);doc.name='1stNesting_Result_Checked'
    design=adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
    offsets=import_module(cad.__package__.rsplit('.',1)[0]+'.domain.placement').sheet_offsets
    sources={p['id']:p for p in session['state']['parts']};checked=0;pairs=0;frozen={}
    def top_signature(body):
        signatures=[]
        for face in cad.items(body.faces):
            if not adsk.core.Plane.cast(face.geometry):continue
            ok,normal=face.evaluator.getNormalAtPoint(face.pointOnFace)
            if ok and normal.z>.9999:signatures.append((round(face.area,5),face.loops.count))
        return sorted(signatures)
    for occurrence,sheet,offset in zip(cad.items(design.rootComponent.occurrences),result['sheets'],offsets(result['sheets'])):
        bodies=cad.items(occurrence.component.bRepBodies)
        placements={str(p['id']):p for p in sheet['parts']}
        for body in bodies:
            entry=placements[body.attributes.itemByName('1stNesting','resultPlacement').value];source=sources[str(entry['source'])]
            if source['id'] not in frozen:frozen[source['id']]=manager.createFromFile(str(geometry.snapshots/(source['snapshot']+'.smt'))).item(0)
            original=frozen[source['id']];bb=body.boundingBox;points=entry['points']
            error=max(abs(bb.minPoint.x*10-offset-min(p[0] for p in points)),abs(bb.maxPoint.x*10-offset-max(p[0] for p in points)),abs(bb.minPoint.y*10-min(p[1] for p in points)),abs(bb.maxPoint.y*10-max(p[1] for p in points)))
            check('Published contour matches BRep '+str(entry['id']),error<.05)
            check('Prepared top and volume retained '+str(entry['id']),top_signature(original)==top_signature(body) and abs(original.volume-body.volume)<1e-5 and abs(original.boundingBox.minPoint.z-bb.minPoint.z)<1e-6)
            # This local production test uses rectangular sheets. Exact contour
            # agreement above also covers nonrectangular part outlines.
            check('BRep inside sheet bounds '+str(entry['id']),bb.minPoint.x*10>=offset+min(p[0] for p in sheet['points'])-.05 and bb.maxPoint.x*10<=offset+max(p[0] for p in sheet['points'])+.05 and bb.minPoint.y*10>=min(p[1] for p in sheet['points'])-.05 and bb.maxPoint.y*10<=max(p[1] for p in sheet['points'])+.05)
            checked+=1
        for i,a in enumerate(bodies):
            for b in bodies[:i]:
                aa,bb=a.boundingBox,b.boundingBox
                if aa.minPoint.x>=bb.maxPoint.x or bb.minPoint.x>=aa.maxPoint.x or aa.minPoint.y>=bb.maxPoint.y or bb.minPoint.y>=aa.maxPoint.y:continue
                intersection=manager.copy(a)
                check('BRep intersection calculation',manager.booleanOperation(intersection,manager.copy(b),adsk.fusion.BooleanTypes.IntersectionBooleanType))
                check('BRep pair does not overlap',intersection.volume<1e-7);pairs+=1
    report['resultAudit']=dict(job=folder.name,bodies=checked,sheets=len(result['sheets']),exactIntersectionPairs=pairs)
    adsk.core.Application.get().activeViewport.saveAsImageFile(str(base.parent/'Fusion-nesting-result-checked.png'),1800,1100)
