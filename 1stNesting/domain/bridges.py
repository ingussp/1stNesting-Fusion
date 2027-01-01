"""Cutting bridges on frozen sheet-local coordinates, always in millimetres."""
import copy
import math
from .model import area, cross, number, ring
from .placement import placement_pose, transform

EPS = 1e-6


def freeze(result, session):
    """Use expanded placements, including individual Match texture members."""
    sources = {p['id']: p for p in session['state']['parts']}
    sheets = []
    for sheet in result['sheets']:
        parts = []
        for obj in sheet.get('parts', []):
            source = sources[str(obj['source'])]
            pose = placement_pose(source, session['poses'][source['id']], obj)
            edges = source.get('displayEdges') or source.get('machiningContours', [])
            parts.append(dict(name=source['name'], points=obj['points'], holes=obj.get('holes', []),
                              displayEdges=[transform(line, *pose) for line in edges],
                              snapshot=source.get('snapshot'), profileSnapshot=source.get('profileSnapshot'), pose=pose))
        sheets.append(dict(points=sheet['points'], holes=sheet.get('holes', []), parts=parts))
    return dict(version=1, units='mm', job_id=session.get('job_id'), sheets=sheets, bridges=[])


def edges(poly):
    return zip(poly, poly[1:]+poly[:1])


def nearest(point, poly):
    best = math.inf
    for a, b in edges(poly):
        dx, dy = b[0]-a[0], b[1]-a[1]
        x, y = point[0]-a[0], point[1]-a[1]
        t = max(0., min(1., (dx*x+dy*y)/(dx*dx+dy*dy)))
        best = min(best, math.hypot(x-dx*t, y-dy*t))
    return best


def clip(poly, strip):
    """Clip to a CCW rectangle. Disconnected spans cancel in the area sum."""
    for a, b in edges(strip):
        if not poly:
            break
        result = []
        p = poly[-1]
        u = cross(a, b, p)
        for q in poly:
            v = cross(a, b, q)
            if u*v < 0:
                result.append([p[k]+(q[k]-p[k])*u/(u-v) for k in (0, 1)])
            if v >= 0:
                result.append(q)
            p, u = q, v
        poly = result
    return poly


def bounds(poly):
    xs, ys = zip(*poly)
    return min(xs), min(ys), max(xs), max(ys)


def separate(a, b):
    return any(a[k+2]+EPS < b[k] or b[k+2]+EPS < a[k] for k in (0, 1))


def touching(a, b):
    return any(nearest(p,b) <= EPS for p in a) or any(nearest(p,a) <= EPS for p in b)


def strip_polygon(p, q, width):
    length = math.dist(p,q)
    if length <= EPS:
        raise ValueError('bridge.too_short')
    extension = max(.001, min(width/4, length/4))
    x, y = (q[0]-p[0])/length, (q[1]-p[1])/length
    def at(d,w):
        return [p[0]+x*d-y*w, p[1]+y*d+x*w]
    h = width/2
    return [at(-extension,-h), at(length+extension,-h),
            at(length+extension,h), at(-extension,h)], extension


def width_mm(value):
    try:
        return number(value,.001,1000000)
    except (TypeError, ValueError):
        pass
    raise ValueError('bridge.width_invalid')


class Layout:
    """Rebuild strips from only the two attachment references and width."""
    def __init__(self, data):
        if data.get('version') != 1 or data.get('units') != 'mm':
            raise ValueError('bridge.geometry')
        self.data = copy.deepcopy(data)
        self.sheets = self.data['sheets']
        self.parts = []
        self.bridges = []
        for i, sheet in enumerate(self.sheets):
            for shape in [sheet]+sheet['parts']:
                shape['points'] = ring(shape['points'])
                shape['holes'] = [ring(h) for h in shape.get('holes', [])]
            for part in sheet['parts']:
                part.update(index=len(self.parts), sheet=i, box=bounds(part['points']))
                self.parts.append(part)
        if not self.parts:
            raise ValueError('bridge.no_result')
        for ref in self.data.get('bridges', []):
            self.add(ref)

    def endpoint(self, ref):
        i = ref['part']
        if type(i) is not int or not 0 <= i < len(self.parts) or len(ref['point']) != 2:
            raise ValueError('bridge.geometry')
        point = [number(n, -1e7, 1e7) for n in ref['point']]
        if nearest(point, self.parts[i]['points']) > EPS:
            raise ValueError('bridge.edge_required')
        return dict(part=i, point=point)

    def add(self, ref):
        identity = number(ref['id'],1,1e9,True)
        width = width_mm(ref['width_mm'])
        a, b = self.endpoint(ref['first']), self.endpoint(ref['second'])
        if a['part'] == b['part']:
            raise ValueError('bridge.different_parts')
        index = self.parts[a['part']]['sheet']
        if index != self.parts[b['part']]['sheet']:
            raise ValueError('bridge.same_sheet')
        sheet = self.sheets[index]
        p, q = a['point'], b['point']
        strip, extension = strip_polygon(p, q, width)
        if (area(strip)-area(clip(sheet['points'],strip)) > EPS or
                any(area(clip(h,strip)) > EPS for h in sheet['holes'])):
            raise ValueError('bridge.outside_sheet')
        box = bounds(strip)
        for part in sheet['parts']:
            if separate(box,part['box']):
                continue
            outer, holes = part['points'], part['holes']
            common = clip(outer,strip)
            if part['index'] in (a['part'],b['part']):
                end = p if part['index']==a['part'] else q
                if area(common) <= EPS or any(math.dist(v,end)>width+extension+.001 for v in common):
                    raise ValueError('bridge.attachment')
                if any(area(clip(h,strip))>EPS for h in holes):
                    raise ValueError('bridge.hole_collision')
            elif (area(common)-sum(area(clip(h,strip)) for h in holes)>EPS or
                  any(touching(r,strip) for r in [outer]+holes)):
                raise ValueError('bridge.collision')
        for old in self.bridges:
            if old['id']==identity or all(any(end['part']==other['part'] and
                    math.dist(end['point'],other['point'])<EPS for other in (old['first'],old['second']))
                    for end in (a,b)):
                raise ValueError('bridge.duplicate')
        bridge = dict(first=a,second=b,id=identity,width_mm=width,length_mm=math.dist(p,q),
                      outer=strip,sheet=index)
        self.bridges.append(bridge)
        return bridge

    def snapshot(self):
        data = copy.deepcopy(self.data)
        data['bridges'] = [{k:b[k] for k in ('id','first','second','width_mm')} for b in self.bridges]
        for sheet in data['sheets']:
            for p in sheet['parts']:
                for key in ('index','sheet','box'):
                    del p[key]
        return data

    def groups(self):
        """Traverse material adjacency in a valid order for pairwise Fusion unions."""
        count = len(self.parts)
        nodes = self.parts+self.bridges
        graph = [[] for _ in nodes]
        def link(i,j):
            graph[i].append(j)
            graph[j].append(i)
        for i,b in enumerate(self.bridges):
            link(count+i,b['first']['part'])
            link(count+i,b['second']['part'])
            for j,other in enumerate(self.bridges[:i]):
                if b['sheet']!=other['sheet'] or separate(bounds(b['outer']),bounds(other['outer'])):
                    continue
                overlap = clip(b['outer'],other['outer'])
                # A shared edge connects material, an isolated vertex does not.
                if overlap and any(math.dist(p,overlap[0])>EPS for p in overlap):
                    link(count+i,count+j)
        seen = set()
        for start in range(count):
            if start in seen:
                continue
            order = [start]
            seen.add(start)
            for i in order:
                for j in graph[i]:
                    if j not in seen:
                        seen.add(j)
                        order.append(j)
            yield dict(sheet=self.parts[start]['sheet'], items=[nodes[i] for i in order],
                       parts=[nodes[i] for i in order if i<count],
                       bridges=[nodes[i] for i in order if i>=count])
