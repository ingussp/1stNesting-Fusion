"""Result annotations in world millimetres, independent of production geometry."""
from .preview import _pack
from .model import rotate_rings
from ..i18n import text


def summary_lines(result,settings):
    language=settings['language']
    def tr(key,*args): return text(key,language,*args)
    inch=settings['units']=='inch'
    factor=25.4**2 if inch else 1
    unit='in²' if inch else 'mm²'
    placed=result['placed']
    pending=sum(row['count'] for row in result['missing'])
    offcut=result.get('reusableOffcutInfo')
    return [
        tr('result_info')+'   ·   '+tr('nesting_completed_partially' if pending else 'nesting_completed'),
        tr('result_info_placed_total',placed,placed+pending),
        tr('unplaced_parts_label',pending),
        tr('result_info_sheets',result['usedSheets']),
        tr('result_info_utilisation',result['utilisation']),
        tr('result_info_waste',result['waste']),
        tr('result_info_sheet_area',result['sheetArea']/factor,unit),
        f"{tr('occupied_area')}   {result['occupiedArea']/factor:.2f} {unit}",
        f"{tr('net_area')}   {result['netArea']/factor:.2f} {unit}   ({result['netUtilisation']:.2f}%)",
        (tr('result_info_single_piece_offcut',offcut['area']/factor,unit,offcut['percentage'])
         if offcut else tr('result_info_single_piece_offcut_unavailable'))]


def annotations(result,session):
    sources={p['id']:p for p in session['state']['parts']}
    entries=[]
    for row in result['missing']:
        key=row['source']
        source=sources[key]
        angle=session['poses'][key]['angle']
        rings,(ox,oy)=rotate_rings(source['points'],source['holes'],angle)
        w,h=map(max,zip(*rings[0]))
        entries.append(dict(row,id=key,w=w,h=h,angle=angle,ox=ox,oy=oy))
    sheets=result['sheets']
    extents=[(max(x for x,y in s['points'])-min(x for x,y in s['points']),
              max(y for x,y in s['points'])-min(y for x,y in s['points'])) for s in sheets]
    reference=max((max(w,h) for w,h in extents),default=0) or max((max(e['w'],e['h']) for e in entries),default=100)
    font=reference*.031
    top=max((y for s in sheets for x,y in s['points']),default=0)
    bottom=min((y for s in sheets for x,y in s['points']),default=0)
    samples=[]
    if entries:
        for entry in entries:
            entry['label']=entry['name'][:24]+' ×'+str(entry['count'])
            entry['width']=max(entry['w'],font*len(entry['label']))
            entry['height']=entry['h']+font*2.5
        _,samples=_pack(entries,font*2)
        for sample in samples:
            sample['y']+=bottom-font*6
    return font,top,bottom,samples
