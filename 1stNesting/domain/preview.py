"""Fast shelf packing for the CAD preview, in mm (not the production job)."""
import math
from .model import grain_rotation, rotate_rings


def _pack(entries,spacing):
    entries=sorted(entries,key=lambda p:(-p['height'],-p['width'],p['id']))
    side=max(max(max(p['width'],p['height']) for p in entries),
             math.sqrt(sum((p['width']+spacing)*(p['height']+spacing) for p in entries)*1.3))
    # FreeCAD uses height-sorted shelves and an area-based starting width.
    # Expand until the contents fit an actual square, including the last row.
    for _ in range(100):
        x=y=row_height=0.;planned=[]
        for p in entries:
            if x and x+p['width']>side+1e-7:
                x=0.;y+=row_height+spacing;row_height=0.
            planned.append(dict(p,x=x,y=-(y+p['height'])))
            x+=p['width']+spacing;row_height=max(row_height,p['height'])
        if y+row_height<=side+1e-7:return side,planned
        side*=1.1
    raise ValueError('Could not pack preview square')


def layout(parts,spacing=4.):
    """Pack each active row once, with texture parts below ordinary parts.

    Grain Y/custom angles use exactly the same rotation as make_job, so grain
    arrows can point along world +X without changing the source model.
    """
    from .matching import owners, expand_preview
    grouped = owners(parts)
    subsets={False:[],True:[],'matched':[]}
    for p in parts:
        if p['id'] in grouped or not p['quantity']: continue
        grain=p.get('grain','None')!='None'
        angle=grain_rotation(p)
        rings,offset=rotate_rings(p['points'],[],angle)
        width=max(x for x,y in rings[0]);height=max(y for x,y in rings[0])
        key = 'matched' if p.get('kind')=='match' and not grain else grain
        subsets[key].append(dict(id=p['id'],width=width,height=height,angle=angle,offset=offset))
    groups=[];top=0.
    for grain in (False,True,"matched"):
        entries=subsets[grain]
        if not entries:continue
        side,placed=_pack(entries,spacing);margin=max(4.,side*.025);size=side+2*margin
        font=size*.035
        if groups:
            upper=groups[-1];top=upper['top']-upper['side']-max(size*.18,60.)
        group=dict(grain=grain is True,key='perimeter.matched' if grain=='matched' else 'perimeter.with_grain' if grain else 'perimeter.without_grain',
                   side=size,top=top,labelY=top+font*1.7,font=font,placements=[])
        for p in placed:group['placements'].append(dict(p,x=p['x']+margin,y=p['y']+top-margin))
        groups.append(group)
    # Captions share a world-space size, so a small second group remains
    # readable when both groups are fitted into the same viewport.
    if groups:
        font=max(g['side'] for g in groups)*.035
        for index,g in enumerate(groups):
            anchor=0. if index==0 else groups[index-1]['top']-groups[index-1]['side']-max(g['side']*.18,font*2.5,60.)
            delta=anchor-g['top']
            for p in g['placements']:p['y']+=delta
            g.update(top=anchor,font=font,labelY=anchor+font*1.7)
    expand_preview(groups,{p['id']:p for p in parts})
    return groups
