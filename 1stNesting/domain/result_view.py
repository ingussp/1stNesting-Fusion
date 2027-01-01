"""Result annotations in world millimetres, independent of production geometry."""
from decimal import Decimal, ROUND_HALF_UP
from .preview import pack_square
from .model import rotate_rings
from ..i18n import text


def area_value(value,settings,group=False):
    """Format mm² only at display time, rounding half up like Intl.NumberFormat."""
    mm=settings.get('areaUnit')=='mm2'
    number=Decimal(str(value)) / (1 if mm else 1_000_000)
    number=number.quantize(Decimal('1' if mm else '0.001'),rounding=ROUND_HALF_UP)
    digits=format(number,',f').replace(',', '\u202f') if group else format(number,'f')
    return digits, 'mm²' if mm else 'm²'


def area_line(key,settings,value,*args):
    template=text(key,settings.get('language','en')).replace('%.2f','%s',1)
    return template % (*area_value(value,settings),*args)


def summary_lines(result,settings):
    language=settings['language']
    def tr(key,*args): return text(key,language,*args)
    def area(value): return ' '.join(area_value(value,settings))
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
        area_line('result_info_sheet_area',settings,result['sheetArea']),
        f"{tr('occupied_area')}   {area(result['occupiedArea'])}",
        f"{tr('net_area')}   {area(result['netArea'])}   ({result['netUtilisation']:.2f}%)",
        (area_line('result_info_single_piece_offcut',settings,offcut['area'],offcut['percentage'])
         if offcut else tr('result_info_single_piece_offcut_unavailable'))]


def annotations(result,session):
    sources={p['id']:p for p in session['state']['parts']}
    entries=[]
    for row in result['missing']:
        key=row['source']
        source=sources[key]
        angle=session['poses'][key]['angle']
        rings,(ox,oy)=rotate_rings(source['points'],[],angle)
        w,h=map(max,zip(*rings[0]))
        entries.append(dict(row,id=key,width=w,height=h,angle=angle,ox=ox,oy=oy))
    sheets=result['sheets']
    extents=[(max(x for x,y in s['points'])-min(x for x,y in s['points']),
              max(y for x,y in s['points'])-min(y for x,y in s['points'])) for s in sheets]
    reference=max((max(w,h) for w,h in extents),default=0) or max((max(e['width'],e['height']) for e in entries),default=100)
    font=reference*.031
    top=max((y for s in sheets for x,y in s['points']),default=0)
    bottom=min((y for s in sheets for x,y in s['points']),default=0)
    group=None
    if entries:
        group=pack_square(entries)
        title_size=max(font,group['side']*.035)
        anchor=bottom-max(title_size*4,group['side']*.18,60.)
        group.update(top=anchor,font=title_size,labelY=anchor+title_size*1.7)
        for sample in group['placements']:
            sample['y']+=anchor
            sample['label']=sample['name']+' ×'+str(sample['count'])
    return font,top,bottom,group
