"""Non-cutting CAD result annotations and selectable unplaced examples."""
import adsk.core
import adsk.fusion
from ..domain.result_view import annotations, summary_lines
from ..domain.placement import transform
from ..i18n import text
from .fusion_preview import OWNER, Preview

RED=(232,55,39)
INK=(76,157,212)


def caption(graphics,label,x,y,size,color):
    matrix=adsk.core.Matrix3D.create()
    matrix.translation=adsk.core.Vector3D.create(x/10,y/10,0)
    item=graphics.addText(label,'Arial',size/10,matrix)
    item.color=adsk.fusion.CustomGraphicsSolidColorEffect.create(adsk.core.Color.create(*color,255))
    item.isSelectable=False


def draw(geometry,root,result,session):
    settings=session['state']['settings']
    sources={p['id']:p for p in session['state']['parts']}
    font,top,bottom,samples=annotations(result,session)
    info=root.customGraphicsGroups.add()
    info.id='Result_info'
    info.isSelectable=False
    lines=summary_lines(result,settings)
    for i,line in enumerate(lines):
        color=RED if i==2 and samples else (5,178,109) if i==len(lines)-1 else INK
        caption(info,line,0,top+font*1.65*(len(lines)-i),font,color)
    root.attributes.add(OWNER,'resultInfo','\n'.join(lines))
    # Fusion Fit can ignore non-selectable custom graphics.
    width=sum(max(x for x,y in s['points'])-min(x for x,y in s['points'])+50 for s in result['sheets'])
    right=max(width-50,max(map(len,lines))*font*.74,max((p['x']+p['width'] for p in samples),default=0))
    limits=(right,top+font*18,min([bottom]+[p['y'] for p in samples]))
    if not samples: return limits
    component=root.occurrences.addNewComponent(adsk.core.Matrix3D.create()).component
    component.name=text('unplaced_parts',settings['language'])
    component.attributes.add(OWNER,'unplaced','1')
    graphics=component.customGraphicsGroups.add()
    graphics.isSelectable=False
    caption(graphics,component.name,0,bottom-3*font,1.3*font,RED)
    for sample in samples:
        source=sources[sample['id']]
        pose=sample['angle'],sample['x']-sample['ox'],sample['y']+font*2.5-sample['oy']
        rings=[transform(r,*pose) for r in [source['points']]+source['holes']]
        key=source.get('snapshot') or source.get('profileSnapshot')
        if key:
            entity=component.bRepBodies.add(geometry.placed_snapshot(key,pose,0))
        else:
            entity=component.sketches.add(component.xYConstructionPlane)
            for loop in rings: geometry.draw_ring(entity,loop)
        entity.name=sample['label']
        entity.attributes.add(OWNER,'sourceId',sample['owner'])
        z=(source.get('thickness') or 0)+.1
        for loop in rings:
            Preview._line(graphics,[[x,y,z] for x,y in loop+[loop[0]]],RED,3)
        caption(graphics,sample['label'],sample['x'],sample['y'],font,RED)
    return limits
