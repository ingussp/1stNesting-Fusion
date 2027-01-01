"""Non-cutting CAD result annotations and selectable unplaced examples."""
import math
import adsk.core
import adsk.fusion
from ..domain.result_view import annotations, summary_lines
from ..domain.model import sheet_source, stock_transform
from ..domain.placement import sheet_offsets
from ..domain.placement import transform
from ..i18n import text
from .fusion_preview import OWNER, Preview

RED=(232,55,39)
INK=(76,157,212)


def layer(root,kind,name):
    """Top-level occurrences give each non-cutting layer its own browser eye."""
    component=root.occurrences.addNewComponent(adsk.core.Matrix3D.create()).component
    component.name=name
    component.attributes.add('1stNesting','resultLayer',kind)
    return component


def draw_dxf(sketch,material,offset):
    """Draw frozen DXF entities with the exact same transform as the sheet."""
    transform=stock_transform(material)
    def point(pair):
        x,y=transform(*pair)
        return adsk.core.Point3D.create((x+offset)/10,y/10,0)
    curves=sketch.sketchCurves
    loops=material['dxfContours']
    selected=material.get('selectedHoles',range(len(loops)-1))
    for index in [0]+[i+1 for i in selected]:
        for entity in loops[index]:
            points=[point(p) for p in entity['points']]
            kind=entity['type']
            if kind=='line':
                created=curves.sketchLines.addByTwoPoints(*points)
            elif kind=='circle':
                created=curves.sketchCircles.addByCenterRadius(points[0],entity['radius']/10)
            elif kind=='arc':
                created=curves.sketchArcs.addByCenterStartSweep(points[0],points[1],entity['sweep'])
            elif kind=='ellipse':
                center,major,minor=points
                if math.isclose(entity['sweep'],math.tau,abs_tol=1e-10):
                    created=curves.sketchEllipses.add(center,major,minor)
                else:
                    created=curves.sketchEllipticalArcs.addByAngle(
                        center,center.vectorTo(major),center.vectorTo(minor),entity['start'],entity['sweep'])
            else:
                raise ValueError('Unsupported DXF geometry')
            if not created: raise ValueError('Failed to draw DXF geometry')


def draw_materials(geometry,root,result,session):
    language=session['state']['settings']['language']
    stock=session['state'].get('stock',[])
    sheets=result['sheets']
    for i,(sheet,offset) in enumerate(zip(sheets,sheet_offsets(sheets)),1):
        material=sheet_source(stock,sheet)
        name=text('sheet_boundary',language)+' '+str(i)
        if material.get('dxfContours'):
            name+=' · '+material['name']
        boundary=layer(root,'sheet',name)
        sketch=boundary.sketches.add(boundary.xYConstructionPlane)
        sketch.name=name
        sketch.isComputeDeferred=True
        try:
            if material.get('dxfContours'):
                draw_dxf(sketch,material,offset)
            else:
                # Rectangular stock and jobs saved before DXF curves were retained.
                for contour in [sheet['points']]+sheet.get('holes',[]):
                    geometry.draw_ring(sketch,[[x+offset,y] for x,y in contour])
        finally:
            sketch.isComputeDeferred=False
        offcut=result.get('reusableOffcutInfo')
        if offcut and offcut['sheetIndex']==i-1:
            component=layer(root,'offcut',text('reusable_offcut',language)+' '+str(i))
            graphics=component.customGraphicsGroups.add()
            graphics.id='reusable-offcut'
            graphics.isSelectable=False
            for contour in [offcut['points']]+offcut['holes']:
                points=[[x+offset,y,.05] for x,y in contour]
                Preview._line(graphics,points+[points[0]],(0,166,102),3)
            component.attributes.add('1stNesting','reusableAreaMm2',str(offcut['area']))
            component.attributes.add('1stNesting','reusableMinWidthMm',str(offcut['minWidthMm']))


def caption(graphics,label,x,y,size,color):
    matrix=adsk.core.Matrix3D.create()
    matrix.translation=adsk.core.Vector3D.create(x/10,y/10,0)
    item=graphics.addText(label,'Arial',size/10,matrix)
    item.color=adsk.fusion.CustomGraphicsSolidColorEffect.create(adsk.core.Color.create(*color,255))
    item.isSelectable=False


def draw(geometry,root,result,session):
    settings=session['state']['settings']
    sources={p['id']:p for p in session['state']['parts']}
    font,top,bottom,group=annotations(result,session)
    draw_materials(geometry,root,result,session)
    summary=layer(root,'summary',text('result_info',settings['language']))
    info=summary.customGraphicsGroups.add()
    info.id='Result_info'
    info.isSelectable=False
    lines=summary_lines(result,settings)
    for i,line in enumerate(lines):
        color=RED if i==2 and group else (5,178,109) if i==len(lines)-1 else INK
        caption(info,line,0,top+font*1.65*(len(lines)-i),font,color)
    root.attributes.add(OWNER,'resultInfo','\n'.join(lines))
    # Fusion Fit can ignore non-selectable custom graphics.
    width=sum(max(x for x,y in s['points'])-min(x for x,y in s['points'])+50 for s in result['sheets'])
    right=max(width-50,max(map(len,lines))*font*.74)
    if not group: return right,top+font*18,bottom
    component=root.occurrences.addNewComponent(adsk.core.Matrix3D.create()).component
    component.name=text('unplaced_parts',settings['language'])
    component.attributes.add(OWNER,'unplaced','1')
    graphics=component.customGraphicsGroups.add()
    graphics.isSelectable=False
    label=text('unplaced_parts_label',settings['language'],sum(p['count'] for p in result['missing']))
    Preview.frame(graphics,group,label)
    for sample in group['placements']:
        source=sources[sample['id']]
        pose=sample['angle'],sample['x']-sample['ox'],sample['y']-sample['oy']
        key=source.get('snapshot') or source.get('profileSnapshot')
        if key:
            entity=component.bRepBodies.add(geometry.placed_snapshot(key,pose,0))
        else:
            entity=component.sketches.add(component.xYConstructionPlane)
            for loop in [source['points']]+source['holes']: geometry.draw_ring(entity,transform(loop,*pose))
        entity.name=sample['label']
        entity.attributes.add(OWNER,'sourceId',sample['owner'])
    right=max(right,group['side'],len(label)*group['font']*.75)
    return right,top+font*18,group['top']-group['side']
