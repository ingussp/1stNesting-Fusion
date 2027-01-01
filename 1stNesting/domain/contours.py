"""Planar topology in millimetres. Keep native curve references outside this module."""
import math
from .model import area, ring, validate_holes
from .matching import edges, point_distance
from .placement import transform


def bounds(points):
    x,y=zip(*points)
    return min(x),min(y),max(x),max(y)


def coincident(a,b,tolerance):
    if any(abs(x-y)>tolerance for x,y in zip(bounds(a),bounds(b))):
        return False

    def follows(first,second):
        segments=edges(second)
        # Walk the segments in order where possible, including reversed loops.
        index=0
        for p in first:
            for j in (index,(index+1)%len(second),index-1):
                if point_distance(p,*segments[j])<=tolerance:
                    index=j%len(second)
                    break
            else:
                index=next((k for k,e in enumerate(segments) if point_distance(p,*e)<=tolerance),None)
                if index is None: return False
        return True
    return follows(a,b) and follows(b,a)


def material_regions(contours, tolerance=1e-6):
    """Return original outer and direct hole indices, even across SVG groups."""
    unique={}
    for i,points in enumerate(contours):
        box=bounds(points)
        if any(all(abs(a-b)<=tolerance for a,b in zip(box,other)) and
               coincident(points,contours[k],tolerance) for k,(other,_) in unique.items()):
            continue
        unique[i]=box,area(points)
    parents={}
    depth={}
    # A containing simple ring always has greater area.
    for i in sorted(unique,key=lambda k:-unique[k][1]):
        (x,y,r,t),size=unique[i]
        for j in reversed(parents):
            (l,b,right,top),other=unique[j]
            if other<=size or l>=x or b>=y or right<=r or top<=t: continue
            try: validate_holes(contours[j],[contours[i]])
            except ValueError: continue
            parents[i]=j
            depth[i]=depth[j]+1
            break
        else:
            parents[i]=None
            depth[i]=0
    return [(i,[k for k in unique if parents[k]==i]) for i in unique if depth[i]%2==0]


def closed_chains(samples,tolerance=1e-5):
    """Join original sketch curves before Fusion splits intersecting profiles."""
    pending=set(range(len(samples)))
    result=[]
    while pending:
        first=min(pending)
        pending.remove(first)
        points=list(samples[first])
        ids=[first]
        while math.dist(points[0],points[-1])>tolerance:
            options=[]
            for i in pending:
                for end in (0,-1):
                    distance=math.dist(points[-1],samples[i][end])
                    if distance<=tolerance:
                        options.append((distance,abs(i-ids[-1]),i,end))
            if not options: raise ValueError('Open contour')
            _,_,i,end=min(options)
            pending.remove(i)
            ids.append(i)
            chain=samples[i] if end==0 else samples[i][::-1]
            points.extend(chain[1:])
        result.append((ring(points),ids))
    return result


def retain_marks(source,target,axis,angle,tolerance,pre=0):
    """A changed projection must never silently open a different hole."""
    selected=source.get('selectedHoles',[])
    if not selected: return
    if axis!='Z' and angle%180:
        raise ValueError('rotation_marks')
    flip=bool(angle%360)
    sx=-1 if axis=='Y' and flip else 1
    sy=-1 if axis=='X' and flip else 1

    def turn(points):
        return [[sx*x,sy*y] for x,y in transform(points,pre+(angle if axis=='Z' else 0))]

    x,y,_,_=bounds(turn(source['points']))
    tx,ty,_,_=bounds(target['points'])
    marks=[]
    for index in selected:
        projected=[[u-x+tx,v-y+ty] for u,v in turn(source['holes'][index])]
        choices=[i for i,h in enumerate(target['holes']) if coincident(projected,h,max(1e-5,3*tolerance))]
        if len(choices)!=1 or choices[0] in marks: raise ValueError('rotation_marks')
        marks.append(choices[0])
    target['selectedHoles']=marks
