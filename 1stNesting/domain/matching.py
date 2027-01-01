"""Rigid assemblies in the preview, engine export and original-part results."""
import math
from .placement import transform, placement_pose
from .model import number, inside, cross, on_segment, intersects, area


def owners(parts):
    return {m['id']: group for group in parts if group.get('kind') == 'match'
            for m in group['members']}


def local_points(part, member):
    return transform(part['points'], member['angle'], member['x'], member['y'])


def point_distance(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    t = ((p[0]-a[0])*dx + (p[1]-a[1])*dy) / (dx*dx+dy*dy)
    t = max(0., min(1., t))
    return math.hypot(p[0]-a[0]-t*dx, p[1]-a[1]-t*dy)


def edges(poly):
    return list(zip(poly, poly[1:]+poly[:1]))


def clear(first, second, spacing):
    limit = max(0., spacing-2e-6)
    for k in (0, 1):
        a = [p[k] for p in first]
        b = [p[k] for p in second]
        if max(a)+limit <= min(b) or max(b)+limit <= min(a):
            return True
    second_edges = edges(second)
    for a, b in edges(first):
        for c, d in second_edges:
            if limit:
                if intersects(a,b,c,d) or min(point_distance(a,c,d), point_distance(b,c,d),
                                               point_distance(c,a,b), point_distance(d,a,b)) < limit:
                    return False
            elif cross(a,b,c)*cross(a,b,d) < -1e-12 and cross(c,d,a)*cross(c,d,b) < -1e-12:
                return False
    for polygon, other in ((first,second),(second,first)):
        boundary = edges(other)
        for a,b in edges(polygon):
            for point in (a, [(a[0]+b[0])/2, (a[1]+b[1])/2]):
                if inside(point,other) and not any(on_segment(c,d,point) for c,d in boundary):
                    return False
    return True


def check_groups(parts, spacing=None):
    sources = {p['id']:p for p in parts if p.get('kind') != 'match'}
    used = set()
    for group in parts:
        if group.get('kind') != 'match':
            continue
        members = group.get('members')
        if not isinstance(members,list) or len(members)<2:
            raise ValueError('grain_match.select')
        contours, holes = [], []
        for member in members:
            identity = member['id']
            if identity in used or identity not in sources:
                raise ValueError('grain_match.single_group')
            used.add(identity)
            part = sources[identity]
            if part['quantity'] != group['quantity']:
                raise ValueError('grain_match.equal')
            for key in ('x','y','angle'):
                member[key] = number(member[key],-1e7,1e7)
            outline = local_points(part,member)
            if spacing is not None:
                if any(not clear(outline,other,spacing) for other in contours):
                    raise ValueError('grain_match.overlap')
                boundary = edges(group['points'])
                for a,b in edges(outline):
                    mid = [(a[0]+b[0])/2, (a[1]+b[1])/2]
                    for point in (a,mid):
                        if not inside(point,group['points']) and not any(
                                point_distance(point,c,d)<2e-6 for c,d in boundary):
                            raise ValueError('failed_to_update_contour_state')
            contours.append(outline)
            for i in part.get('selectedHoles',[]):
                holes.append(transform(part['holes'][i],member['angle'],member['x'],member['y']))
        if area(group['points'])+max(.0001,area(group['points'])*1e-6) < sum(map(area,contours)):
            raise ValueError('grain_match.overlap')
        group['holes'] = holes
        group['selectedHoles'] = list(range(len(holes)))


def rotate_group(group,axis,angle):
    if axis!='Z':
        raise ValueError('grain_match.rotation_blocked')
    from .model import rotate_rings
    rings,offset=rotate_rings(group['points'],group['holes'],angle)
    members=[]
    for m in group['members']:
        x,y=transform([[m['x'],m['y']]],angle,-offset[0],-offset[1])[0]
        members.append(dict(m,x=x,y=y,angle=(m['angle']+angle)%360))
    return dict(group,points=rings[0],holes=rings[1:],members=members)


def expand_preview(groups, parts):
    for group in groups:
        expanded = []
        group['frames'] = []
        for pose in group['placements']:
            source = parts[pose['id']]
            if source.get('kind') != 'match':
                expanded.append(pose)
                continue
            group['frames'].append(pose)
            for member in source['members']:
                angle = pose['angle']+member['angle']
                dx,dy = transform([[member['x'],member['y']]],pose['angle'])[0]
                x = pose['x']-pose['offset'][0]+dx
                y = pose['y']-pose['offset'][1]+dy
                outline = transform(parts[member['id']]['points'],angle)
                xs,ys = zip(*outline)
                expanded.append(dict(id=member['id'], owner=source['id'],
                    angle=angle, x=x+min(xs), y=y+min(ys), offset=[min(xs),min(ys)],
                    width=max(xs)-min(xs),height=max(ys)-min(ys)))
        group['placements'] = expanded


def expand_result(result,session):
    """Expand a copied result once. CLI validation always uses the packed IDs."""
    sources = {p['id']:p for p in session['state']['parts']}
    groups = {k:p for k,p in sources.items() if p.get('kind')=='match'}
    if not groups:
        return
    def expand(entries,placed):
        for entry in entries:
            group = groups.get(str(entry.get('source',entry.get('id'))))
            if group is None:
                yield entry
                continue
            if placed:
                angle,x,y = placement_pose(group,session['poses'][group['id']],entry)
            for member in group['members']:
                source = sources[member['id']]
                identity = str(entry.get('id',group['id']))+'_'+source['id']
                item = dict(id=identity,source=source['id'],matchingGroup=group['id'])
                if placed:
                    tx,ty = transform([[member['x'],member['y']]],angle,x,y)[0]
                    rotation = (angle+member['angle'])%360
                    item.update(x=tx,y=ty,rotation=rotation,
                                points=transform(source['points'],rotation,tx,ty))
                else:
                    item.update(points=source['points'],holes=source.get('holes',[]))
                yield item
    for sheet in result['sheets']:
        sheet['parts'] = list(expand(sheet.get('parts',[]),True))
    result['placed'] = sum(len(s['parts']) for s in result['sheets'])
    result['unplaced'] = list(expand(result.get('unplaced',[]),False))
    result['unplacedCount'] = len(result['unplaced'])
