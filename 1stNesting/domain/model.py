"""Canonical millimetre model. No Fusion, Qt or third-party dependencies."""
import copy
import json
import math
import os
import re

DEFAULTS = dict(units='mm', areaUnit='m2', language='en', margin=5., spacing=6., holeClearance=6.,
                clearanceMode='same', mode='first', fillDirection='narrow-to-wide', timeLimit=0., roundSeconds=30.,
                threads=min(16, os.cpu_count() or 1), gpuEnabled=False, gpuDevice=-1,
                defaultRotations='4', tolerance=.01, resolution=1., step=1,
                cacheRejects=True, curveTolerance=.3, batchSize=65536)


def number(value, minimum=0, maximum=1e9, integer=False):
    if isinstance(value, bool):
        raise ValueError('Boolean is not a numeric value')
    n = float(str(value).strip().replace(',', '.'))
    if not math.isfinite(n) or not minimum <= n <= maximum or integer and n != int(n):
        raise ValueError('Value must be %s between %s and %s' % ('an integer' if integer else 'finite', minimum, maximum))
    return int(n) if integer else n


def rotations(value):
    text = str(value).strip()
    if re.fullmatch(r'\d+', text):
        count = number(text, 1, 360, True)
        return [i * 360. / count for i in range(count)]
    if text.startswith('(') and text.endswith(')'):
        step = number(text[1:-1], .1, 360)
        return [i * step for i in range(math.ceil(360 / step))]
    if text.startswith('[') and text.endswith(']'):
        values = json.loads(text)
        if not isinstance(values, list) or not 1 <= len(values) <= 360:
            raise ValueError('Invalid angle list')
        return list(dict.fromkeys([0.] + [number(v, -1e9, 1e9) % 360 for v in values]))
    raise ValueError('Invalid rotations: use 4, (45), or [0,180]')


def area(points):
    return abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1]))) / 2


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def on_segment(a,b,p):
    return abs(cross(a,b,p)) < 1e-8 and min(a[0],b[0])-1e-8<=p[0]<=max(a[0],b[0])+1e-8 and min(a[1],b[1])-1e-8<=p[1]<=max(a[1],b[1])+1e-8


def intersects(a,b,c,d):
    return (cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0) or any((on_segment(a,b,c),on_segment(a,b,d),on_segment(c,d,a),on_segment(c,d,b)))


def inside(p, ring):
    result=False
    for a,b in zip(ring,ring[1:]+ring[:1]):
        if on_segment(a,b,p): return True
        if (a[1]>p[1]) != (b[1]>p[1]) and p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0]: result=not result
    return result


def ring(points):
    if not isinstance(points,list) or not 3<=len(points)<=20000:
        raise ValueError('A contour needs 3–20,000 points')
    cleaned=[]
    for p in points:
        if not isinstance(p,(list,tuple)) or len(p)!=2: raise ValueError('Expected XY pair')
        q=[number(v,-1e7,1e7) for v in p]
        if not cleaned or math.dist(cleaned[-1],q)>1e-8: cleaned.append(q)
    if len(cleaned)>1 and math.dist(cleaned[0],cleaned[-1])<1e-8: cleaned.pop()
    if len(cleaned)<3 or area(cleaned)<=1e-9: raise ValueError('Degenerate contour')
    # Sweep by bounding boxes before testing segment intersections.
    edges=sorted([(min(a[0],b[0]),max(a[0],b[0]),i,a,b) for i,(a,b) in enumerate(zip(cleaned,cleaned[1:]+cleaned[:1]))])
    active=[]
    for lo,hi,i,a,b in edges:
        active=[e for e in active if e[1]>=lo]
        for _,_,j,c,d in active:
            if abs(i-j) in (0,1,len(cleaned)-1): continue
            if max(min(a[1],b[1]),min(c[1],d[1]))<=min(max(a[1],b[1]),max(c[1],d[1])) and intersects(a,b,c,d): raise ValueError('Self-intersecting contour')
        active.append((lo,hi,i,a,b))
    return cleaned


def rotate_rings(outer, holes, angle):
    a=math.radians(angle);c,s=math.cos(a),math.sin(a)
    rings=[[[x*c-y*s,x*s+y*c] for x,y in r] for r in [outer]+holes]
    ox=min(p[0] for p in rings[0]);oy=min(p[1] for p in rings[0])
    return [[[round(x-ox,6),round(y-oy,6)] for x,y in r] for r in rings],(ox,oy)


def validate_holes(outer,holes):
    if not holes:
        return
    edges=[(min(a[0],b[0]),max(a[0],b[0]),min(a[1],b[1]),max(a[1],b[1]),a,b)
           for a,b in zip(outer,outer[1:]+outer[:1])]
    for hole in holes:
        # Both rings are simple. If one point is inside and no edge touches
        # the boundary, the entire ring is inside, including for concave parts.
        if not inside(hole[0],outer):
            raise ValueError('Hole outside its contour')
        for a,b in zip(hole,hole[1:]+hole[:1]):
            left,right=sorted((a[0],b[0]))
            bottom,top=sorted((a[1],b[1]))
            for x0,x1,y0,y1,c,d in edges:
                if x0>right+1e-8 or x1<left-1e-8 or y0>top+1e-8 or y1<bottom-1e-8:
                    continue
                if intersects(a,b,c,d):
                    raise ValueError('Hole crosses or touches outer contour')
    if sum(area(h) for h in holes)>=area(outer):
        raise ValueError('Invalid net material area')


def validate(state):
    data=copy.deepcopy(state)
    if data.get('schema')!=1: raise ValueError('Unsupported session schema')
    settings={**DEFAULTS,**data.get('settings',{})}
    for key,low,high,integer in [('margin',0,1e7,False),('spacing',0,1e7,False),('holeClearance',0,1e7,False),('timeLimit',0,86400,False),('roundSeconds',.01,86400,False),('threads',1,16,True),('gpuDevice',-1,1024,True),('tolerance',1e-6,1000,False),('resolution',1e-6,1e6,False),('step',1,100000,True),('curveTolerance',0,1e6,False),('batchSize',256,262144,True)]:
        settings[key]=number(settings[key],low,high,integer)
    for key in ('gpuEnabled','cacheRejects'):
        if not isinstance(settings[key],bool): raise ValueError('Expected boolean for '+key)
    for key,allowed in [('units',('mm','inch')),('areaUnit',('m2','mm2')),('mode',('first','continuous')),('fillDirection',('narrow-to-wide','wide-to-narrow')),('clearanceMode',('same','custom'))]:
        if settings[key] not in allowed: raise ValueError('Invalid '+key)
    if not re.fullmatch('[A-Za-z-]{2,12}',str(settings['language'])): raise ValueError('Invalid language')
    rotations(settings['defaultRotations']);data['settings']=settings
    identities=set()
    for kind in ('parts','stock'):
        if not isinstance(data.get(kind),list) or len(data[kind])>10000: raise ValueError('Invalid '+kind)
        for item in data[kind]:
            identity=str(item.get('id',''))
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',identity) or identity in identities: raise ValueError('Invalid or duplicate identity')
            identities.add(identity)
            item['name']=str(item.get('name',identity))[:1000]
            item['quantity']=number(item['quantity'],0 if kind=='parts' else 1,100000,True)
            item['points']=ring(item['points']);item['holes']=[ring(h) for h in item.get('holes',[])]
            validate_holes(item['points'],item['holes'])
            if item.get('grain','None') not in ('None','X','Y'): raise ValueError('Invalid texture direction')
            # Legacy stock treated every inner contour as a hole. New DXF stock
            # explicitly starts with none selected, matching the FreeCAD editor.
            item['selectedHoles']=list(dict.fromkeys(number(i,0,len(item['holes'])-1,True) for i in item.get('selectedHoles',range(len(item['holes'])) if kind=='stock' else [])))
            if kind=='parts':
                rotations(item['rotations'])
                if item.get('thickness') is not None: item['thickness']=number(item['thickness'],.000001,1e7)
                item['angle']=number(item.get('angle',0),-360,360)
    from .matching import check_groups
    check_groups(data["parts"])
    return data


def grain_rotation(part):
    # A positive dial angle turns the texture counterclockwise on the part.
    # Rotate the part the other way to take that texture back to world +X.
    if part.get('grain','None') == 'None':
        return 0
    base = 90 if part['grain']=='Y' else 0
    return -base - (part.get('angle',0) if part.get('customAngle') else 0)


def sheet_source(stock,sheet):
    """Resolve the CLI material ID, which is shared by all copies of a sheet."""
    source=str(sheet.get('source',''))
    for i,item in enumerate(stock,1):
        if source==f'sheet_{i}': return item
    for item in stock:
        if source==item.get('id'): return item
    return stock[0] if len(stock)==1 else {}


def stock_transform(stock):
    """Use one origin and grain rotation for exact CAD curves and CLI polygons."""
    outer=stock['points']
    left=min(x for x,y in outer)
    right=max(x for x,y in outer)
    bottom=min(y for x,y in outer)
    vertical=stock.get('grain')=='Y'

    def transform(x,y):
        return (y-bottom,right-x) if vertical else (x-left,y-bottom)
    return transform


def oriented_stock(stock):
    """Match stockView in the editor. Keep hole indices and original geometry."""
    transform=stock_transform(stock)
    def orient(ring):
        return [[round(v,6) for v in transform(x,y)] for x,y in ring]

    points=orient(stock['points'])
    # Start a turned rectangle at the lower left without changing its winding.
    if stock.get('grain')=='Y' and len(points)==4 and [0,0] in points:
        first=points.index([0,0])
        points=points[first:]+points[:first]
    return dict(points=points,holes=[orient(stock['holes'][i]) for i in stock['selectedHoles']],
                quantity=stock['quantity'])


def make_job(state, job_id):
    state=validate(state);s=state['settings'];parts=[];sheets=[];poses={}
    from .matching import check_groups, owners
    check_groups(state['parts'],s['spacing'])
    grouped = owners(state['parts'])
    for p in state['parts']:
        if p['id'] in grouped:
            poses[p['id']] = dict(angle=0,offset=[0,0])
            continue
        if p['quantity']==0: continue
        angle=grain_rotation(p)
        rings,offset=rotate_rings(p['points'],p['holes'],angle)
        parts.append(dict(id=p['id'],name=p['name'],points=rings[0],holes=[rings[1+i] for i in p.get('selectedHoles',[])],quantity=p['quantity'],allowedAngles=[0,180] if p.get('grain','None')!='None' else rotations(p['rotations'])))
        poses[p['id']]=dict(angle=angle,offset=offset)
    for p in state['stock']:
        sheets.append(oriented_stock(p))
    if not parts: raise ValueError('At least one part must be added.')
    if not sheets: raise ValueError('At least one sheet or offcut must be added.')
    config=dict(mode=s['mode'],fillDirection=s['fillDirection'],resolution=s['resolution'],threads=s['threads'],curveTolerance=s['curveTolerance'],cacheRejects=s['cacheRejects'],bitmapSearchStepPx=s['step'],spacing=s['spacing'],partToSheet=s['margin'],partToHole=s['spacing'] if s['clearanceMode']=='same' else s['holeClearance'],timeLimitSeconds=s['timeLimit'] if s['mode']=='continuous' else 0,continuousRoundSeconds=s['roundSeconds'],gpu=dict(enabled=s['gpuEnabled'],device=s['gpuDevice'],batchSize=s['batchSize']))
    config['reusableOffcut']=dict(enabled=True,minWidthMm=s['spacing']+1.)
    return dict(units='mm',job_id=job_id,config=config,parts=parts,sheets=sheets,output=dict(json='result.json',cancelFile='.clinesting-cancel-'+job_id)),dict(state=state,poses=poses,job_id=job_id)


def validate_result(result, job):
    if result.get('job_id')!=job['job_id']: raise ValueError('Result belongs to another job')
    if not isinstance(result.get('sheets'),list): raise ValueError('Invalid result schema')
    sources={p['id']:p for p in job['parts']};counts={k:0 for k in sources}
    for sheet in result['sheets']:
        ring(sheet['points'])
        for part in sheet.get('parts',[]):
            identity=str(part.get('source'))
            if identity not in sources: raise ValueError('Unknown result source '+identity)
            ring(part['points']);counts[identity]+=1
            if counts[identity]>sources[identity]['quantity']: raise ValueError('Excess result quantity')
            for key in ('x','y','angle','rotation'):
                if key in part: number(part[key],-1e9,1e9)
            angle=number(part['rotation'],-1e9,1e9)%360
            if not any(abs((angle-allowed+180)%360-180)<1e-5 for allowed in sources[identity]['allowedAngles']):
                raise ValueError('Result rotation violates allowed part angles')
    if result.get('placed',sum(counts.values()))!=sum(counts.values()): raise ValueError('Placement count mismatch')
    return result
