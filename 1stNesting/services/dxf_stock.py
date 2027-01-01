"""Read planar ASCII DXF stock directly, without creating a Fusion document.

Supports lines, circular/elliptic arcs and 2D polylines (including bulges).
Unknown geometry and ambiguous topology fail rather than dropping boundaries.
Coordinates are converted to mm before tessellation and endpoint stitching.
Keep exact curves beside each sampled loop for the result sketch. Only the
sampled loops are submitted to the nesting engine.
"""
import hashlib
import math
from pathlib import Path
import uuid
from ..domain.model import area, inside, intersects, ring

TAU=2*math.pi
UNIT_MM={0:1.,1:25.4,2:304.8,3:1609344.,4:1.,5:10.,6:1000.,7:1e6,
         8:.0000254,9:.0254,10:914.4,11:1e-7,12:1e-6,13:.001,14:100.,15:1e4,16:1e5}
ANNOTATIONS={'TEXT','MTEXT','DIMENSION','POINT','HATCH','LEADER','MLEADER','VIEWPORT','ATTDEF','ATTRIB'}


def _number(value):
    result=float(value)
    if not math.isfinite(result): raise ValueError('Non-finite DXF coordinate')
    return result


def _arc(center,radius,start,sweep,tolerance):
    if radius<=0: raise ValueError('Invalid DXF arc radius')
    step=min(math.pi/8,2*math.acos(max(-1.,1.-min(tolerance/radius,1.))))
    count=max(1,math.ceil(abs(sweep)/max(step,1e-6)))
    if count>15000: raise ValueError('DXF curve exceeds contour point limit')
    return [[center[0]+radius*math.cos(start+sweep*i/count),center[1]+radius*math.sin(start+sweep*i/count)] for i in range(count+1)]


def _polyline(vertices,closed,tolerance):
    result=[];curves=[]
    for index in range(len(vertices) if closed else len(vertices)-1):
        a,bulge=vertices[index];b,_=vertices[(index+1)%len(vertices)]
        if abs(bulge)<1e-12:
            segment=[a,b]
            if a!=b: curves.append(dict(type='line',points=[a,b]))
        else:
            chord=math.dist(a,b)
            if chord<1e-9: raise ValueError('Degenerate DXF bulge')
            center=[(a[0]+b[0])/2-(b[1]-a[1])*(1-bulge*bulge)/(4*bulge),
                    (a[1]+b[1])/2+(b[0]-a[0])*(1-bulge*bulge)/(4*bulge)]
            segment=_arc(center,math.dist(a,center),math.atan2(a[1]-center[1],a[0]-center[0]),4*math.atan(bulge),tolerance)
            segment[0]=a;segment[-1]=b
            curves.append(dict(type='arc',points=[center,a],sweep=4*math.atan(bulge)))
        result.extend(segment if not result else segment[1:])
    if not result: raise ValueError('DXF polyline has too few vertices')
    return result,curves


def _join(chains,tolerance):
    """Every open endpoint must have exactly one continuation, in either order."""
    loops=[];remaining=[]
    for chain,curves in chains:
        if math.dist(chain[0],chain[-1])<=tolerance: loops.append((ring(chain),curves))
        else: remaining.append((chain,curves))
    while remaining:
        chain,curves=remaining.pop(0)
        result=list(chain)
        while math.dist(result[0],result[-1])>tolerance:
            matches=[]
            for i,(chain,_) in enumerate(remaining):
                if math.dist(result[-1],chain[0])<=tolerance: matches.append((i,False))
                if math.dist(result[-1],chain[-1])<=tolerance: matches.append((i,True))
            if len(matches)!=1: raise ValueError('Open or branching DXF contour')
            index,reverse=matches[0];chain,segments=remaining.pop(index)
            # Sketch curves keep their DXF sweep and endpoints. Only the sampled
            # polygon needs a consistent traversal order.
            curves.extend(segments)
            if reverse: chain=list(reversed(chain))
            result.extend(chain[1:])
            if len(result)>20000: raise ValueError('DXF contour point limit exceeded')
        loops.append((ring(result),curves))
    return loops


def read_stock(filename,tolerance=.01):
    path=Path(filename);raw=path.read_bytes()
    if raw.startswith(b'AutoCAD Binary DXF'): raise ValueError('Binary DXF is not supported; export ASCII DXF')
    lines=raw.decode('utf-8-sig',errors='replace').splitlines()
    if len(lines)%2: raise ValueError('Invalid DXF group pairs')
    pairs=[(int(code.strip()),value.strip()) for code,value in zip(lines[::2],lines[1::2])]
    units=0
    for index,(code,value) in enumerate(pairs):
        if code==9 and value=='$INSUNITS': units=int(pairs[index+1][1]);break
    if units not in UNIT_MM: raise ValueError('Unsupported DXF drawing units')
    scale=UNIT_MM[units];entities=[];section=None;current=None;index=0
    while index<len(pairs):
        code,value=pairs[index]
        if code==0 and value=='SECTION': section=pairs[index+1][1];index+=2;continue
        if code==0 and value=='ENDSEC': section=None
        if section=='ENTITIES':
            if code==0:
                current=[value,[]];entities.append(current)
            elif current is not None: current[1].append((code,value))
        index+=1
    chains=[];index=0
    while index<len(entities):
        kind,fields=entities[index];index+=1
        def get(code,default='0'): return next((v for c,v in fields if c==code),default)
        def n(code,default='0'): return _number(get(code,default))
        def point(x=10,y=20): return [n(x)*scale,n(y)*scale]
        if kind in ANNOTATIONS or kind=='SEQEND': continue
        if int(n(67))==1: continue  # Paper-space annotation, not stock geometry.
        if abs(n(210))>1e-9 or abs(n(220))>1e-9 or abs(n(230,'1')-1)>1e-9:
            raise ValueError('Non-XY DXF extrusion is not supported')
        if kind=='LINE':
            if abs(n(30)-n(31))>1e-7: raise ValueError('Non-planar DXF line')
            segment=[point(),point(11,21)]
            chains.append((segment,[dict(type='line',points=segment)]))
        elif kind in ('CIRCLE','ARC'):
            start=math.radians(n(50));sweep=TAU if kind=='CIRCLE' else (math.radians(n(51))-start)%TAU
            if sweep<1e-12: raise ValueError('Degenerate DXF arc')
            center=point();radius=n(40)*scale
            sampled=_arc(center,radius,start,sweep,tolerance)
            curve=(dict(type='circle',points=[center],radius=radius) if kind=='CIRCLE' else
                   dict(type='arc',points=[center,sampled[0]],sweep=sweep))
            chains.append((sampled,[curve]))
        elif kind=='ELLIPSE':
            center=point();axis=point(11,21);radius=math.hypot(*axis);ratio=n(40)
            if radius<=0 or not 0<ratio<=1 or abs(n(31))>1e-9: raise ValueError('Invalid planar DXF ellipse')
            start=n(41);sweep=(n(42,str(TAU))-start)%TAU or TAU
            sampled=_arc([0,0],radius,start,sweep,tolerance)
            outline=[[center[0]+x*axis[0]/radius-y*axis[1]*ratio/radius,
                      center[1]+x*axis[1]/radius+y*axis[0]*ratio/radius] for x,y in sampled]
            major=[center[0]+axis[0],center[1]+axis[1]]
            minor=[center[0]-axis[1]*ratio,center[1]+axis[0]*ratio]
            chains.append((outline,[dict(type='ellipse',points=[center,major,minor],start=start,sweep=sweep)]))
        elif kind in ('LWPOLYLINE','POLYLINE'):
            flags=int(n(70));vertices=[]
            if kind=='POLYLINE':
                if flags & 126: raise ValueError('Mesh or fitted DXF polyline is not supported')
                while index<len(entities) and entities[index][0]=='VERTEX':
                    vertex=dict(entities[index][1]);index+=1
                    if abs(_number(vertex.get(30,'0'))-n(30))>1e-7: raise ValueError('Non-planar DXF polyline')
                    vertices.append(([_number(vertex.get(10,'0'))*scale,_number(vertex.get(20,'0'))*scale],_number(vertex.get(42,'0'))))
            else:
                vertex=None
                for code,value in fields:
                    if code==10:
                        if vertex is not None: vertices.append(vertex)
                        vertex=([_number(value)*scale,0.],0.)
                    elif code==20 and vertex is not None: vertex[0][1]=_number(value)*scale
                    elif code==42 and vertex is not None: vertex=(vertex[0],_number(value))
                if vertex is not None: vertices.append(vertex)
            chains.append(_polyline(vertices,bool(flags&1),tolerance))
        else: raise ValueError('Unsupported DXF geometry: '+kind)
    loops=_join(chains,max(1e-6,min(tolerance*.01,1e-4)))
    if not loops: raise ValueError('No closed outer DXF contour')
    loops.sort(key=lambda pair:area(pair[0]),reverse=True)
    polygons,contours=zip(*loops)
    outer,*holes=polygons
    # Disconnected islands / overlapping contours must never silently become holes.
    for index,hole in enumerate(holes):
        if not all(inside(p,outer) for p in hole): raise ValueError('DXF has more than one outer contour')
        for other in [outer]+holes[:index]:
            if any(intersects(a,b,c,d) for a,b in zip(hole,hole[1:]+hole[:1]) for c,d in zip(other,other[1:]+other[:1])):
                raise ValueError('Crossing DXF contours')
            if other is not outer and (inside(hole[0],other) or inside(other[0],hole)):
                raise ValueError('Nested DXF hole islands are ambiguous')
    ox=min(x for x,y in outer);oy=min(y for x,y in outer)
    normalized=[[[round(x-ox,8),round(y-oy,8)] for x,y in loop] for loop in [outer]+holes]
    exact=[[dict(curve,points=[[x-ox,y-oy] for x,y in curve['points']]) for curve in curves]
           for curves in contours]
    return dict(id=uuid.uuid4().hex,name=path.stem,sourceId=hashlib.sha256(raw).hexdigest(),kind='offcut',dxfContours=exact,
                quantity=1,grain='None',points=normalized[0],holes=normalized[1:],selectedHoles=[],
                width=max(x for x,y in outer)-ox,height=max(y for x,y in outer)-oy)
