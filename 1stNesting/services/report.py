"""SVG report of frozen nesting polygons, in millimetres."""
import copy
from ..domain.model import area
from ..domain.placement import placement_pose,transform
from ..domain.matching import expand_result
from ..domain.offcut import reusable_offcut


def presentation(result,session):
    result=copy.deepcopy(result)
    expand_result(result,session)
    sources={p['id']:p for p in session['state']['parts']}
    part_area=net_area=stock_area=0.
    for sheet in result['sheets']:
        sheet['materialArea']=area(sheet['points'])-sum(area(h) for h in sheet.get('holes',[]))
        sheet['occupiedArea']=sheet['netArea']=0.
        if sheet.get('parts'): stock_area+=sheet['materialArea']
        for part in sheet.get('parts',[]):
            source=sources[str(part['source'])];part['name']=source['name']
            pose=session['poses'][source['id']]
            angle,x,y=placement_pose(source,pose,part)
            part['holes']=[transform(h,angle,x,y) for h in source['holes']]
            outer=area(source['points'])
            holes=[area(h) for h in source['holes']]
            part['netArea']=outer-sum(holes)
            part['occupiedArea']=outer-sum(holes[i] for i in source.get('selectedHoles',[]))
            sheet['occupiedArea']+=part['occupiedArea']
            sheet['netArea']+=part['netArea']
        part_area+=sheet['occupiedArea']
        net_area+=sheet['netArea']
    missing={}
    for entry in result.get('unplaced',[]):
        key=str(entry.get('source',entry.get('id')))
        row=missing.setdefault(key,dict(source=key,owner=entry.get('matchingGroup',key),
                                       name=sources.get(key,{}).get('name',key),count=0))
        row['count']+=1
    used=sum(bool(s.get('parts')) for s in result['sheets'])
    placed=sum(len(s.get('parts',[])) for s in result['sheets'])
    result.update(occupiedArea=part_area,netArea=net_area,sheetArea=stock_area,
                  placed=placed,usedSheets=used,missing=list(missing.values()),
                  reusableOffcutInfo=reusable_offcut(result))
    result['utilisation']=part_area/stock_area*100 if stock_area else 0
    result['netUtilisation']=net_area/stock_area*100 if stock_area else 0
    result['waste']=max(0.,100-result['utilisation']) if stock_area else 0
    return result


def svg_report(result,session):
    from .svg_report import render
    return render(presentation(result,session),session)
