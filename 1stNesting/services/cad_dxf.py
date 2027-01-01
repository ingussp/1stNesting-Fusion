"""Small DXF writer for top-view CAD curves. Inputs are in mm. Convert once on export."""
import math
import os
from pathlib import Path
import re
import tempfile
import unicodedata

EPS = 1e-7


def merged(ranges):
    result = []
    for a, b in sorted(ranges):
        if result and a <= result[-1][1] + EPS:
            result[-1][1] = max(result[-1][1], b)
        else:
            result.append([a, b])
    return result


def point(xy, code=10):
    return [(code, xy[0]), (code+10, xy[1]), (code+20, 0.)]


class Contours:
    """Combine overlapping projections within one part, never across parts."""
    def __init__(self):
        self.lines = {}
        self.arcs = {}
        self.splines = {}

    def line(self, a, b):
        length = math.dist(a, b)
        if length <= EPS:
            return
        ux, uy = (b[0]-a[0])/length, (b[1]-a[1])/length
        if ux < -1e-10 or (abs(ux) <= 1e-10 and uy < 0):
            ux, uy = -ux, -uy
        d = a[1]*ux-a[0]*uy
        key = (round(ux, 10), round(uy, 10), round(d, 6))
        ranges = self.lines.setdefault(key, (ux, uy, d, []))[3]
        ranges.append(sorted(x*ux+y*uy for x, y in (a, b)))

    def arc(self, center, radius, start=0., sweep=360.):
        if not (radius > 0 and 0 < sweep <= 360.+EPS):
            raise ValueError('Invalid circular edge')
        key = tuple(round(v, 6) for v in (*center, radius))
        ranges = self.arcs.setdefault(key, (center, radius, []))[2]
        start %= 360.
        end = start + sweep
        ranges.append((start, min(end, 360.)))
        if end > 360.:
            ranges.append((0., end-360.))

    def spline(self, poles, degree, knots, weights, periodic):
        if (len(poles) <= degree or degree < 1 or len(knots) != len(poles)+degree+1
                or any(a > b for a,b in zip(knots,knots[1:]))
                or weights and (len(weights) != len(poles) or min(weights) <= 0)):
            raise ValueError('Invalid CAD spline')
        closed = periodic or math.dist(poles[0],poles[-1]) < EPS
        flags = 8 | int(closed) | (2 if periodic else 0) | (4 if weights else 0)
        tags = [(210,0.), (220,0.), (230,1.), (70,flags), (71,degree),
                (72,len(knots)), (73,len(poles)), (74,0)]
        tags.extend((40,k) for k in knots)
        tags.extend((41,w) for w in weights)
        for pole in poles:
            tags.extend(point(pole))
        self.splines[tuple(tags)] = tags

    def entities(self):
        for ux, uy, d, ranges in self.lines.values():
            def at(t):
                return (ux*t-uy*d, uy*t+ux*d)
            for a,b in merged(ranges):
                yield 'LINE', point(at(a))+point(at(b),11)
        for center, radius, ranges in self.arcs.values():
            spans = merged(ranges)
            if len(spans)>1 and spans[0][0]<EPS and spans[-1][1]>360.-EPS:
                spans[-1][1] = spans.pop(0)[1]+360.
            for a,b in spans:
                tags = point(center)+[(40,radius)]
                if b-a >= 360.-EPS:
                    yield 'CIRCLE', tags
                else:
                    yield 'ARC', tags+[(100,'AcDbArc'),(50,a%360.),(51,b%360.)]
        for tags in self.splines.values():
            yield 'SPLINE', tags


def encode(parts, units='mm'):
    if units not in ('mm','inch'):
        raise ValueError('Unsupported DXF units')
    inches = units == 'inch'
    layers = ['0']
    entries = []
    for index,(sheet,name,curves) in enumerate(parts,1):
        label = re.sub(r'[^a-zA-Z0-9_-]+','_',unicodedata.normalize('NFKD',name).encode('ascii','ignore').decode()).strip('_')[:120]
        layer = f'Sheet_{sheet+1}_Part_{index}' + ('_'+label if label else '')
        layers.append(layer)
        entities = list(curves.entities())
        if not entities:
            raise ValueError('Empty part')
        entries.extend((layer,kind,tags) for kind,tags in entities)
    if not entries:
        raise ValueError('No validated result')
    handle = 256
    def next_handle():
        nonlocal handle
        handle += 1
        return (5,format(handle,'X'))
    tags = [(0,'SECTION'),(2,'HEADER'),(9,'$ACADVER'),(1,'AC1015'),
            (9,'$INSUNITS'),(70,1 if inches else 4),(9,'$MEASUREMENT'),(70,0 if inches else 1),
            (9,'$HANDSEED'),(5,format(handle+len(layers)+len(entries)+16,'X')),
            (0,'ENDSEC'),(0,'SECTION'),(2,'TABLES')]

    # Fusion's importer requires the standard symbol tables even for
    # drawings containing only lines. Reserve low handles for those records.
    def table(kind, owner, subclass, records):
        tags.extend([(0,'TABLE'),(2,kind),(5,owner),(330,'0'),(100,'AcDbSymbolTable'),(70,len(records))])
        if kind=='DIMSTYLE':
            tags.append((100,'AcDbDimStyleTable'))
        for identity,name,values in records:
            tags.extend([(0,kind),identity,(330,owner),(100,'AcDbSymbolTableRecord'),
                         (100,'AcDb'+subclass+'TableRecord'),(2,name),(70,0)])
            tags.extend(values)
        tags.append((0,'ENDTAB'))

    table('VPORT','8','Viewport',[((5,'9'),'*Active',[
        (10,0.),(20,0.),(11,1.),(21,1.),(12,0.),(22,0.),(16,0.),(26,0.),(36,1.),
        (40,1000.),(41,1.33),(42,50.),(72,1000),(73,1),(74,3)])])
    table('LTYPE','1','Linetype',[
        ((5,h),name,[(3,''),(72,65),(73,0),(40,0.)])
        for h,name in [('2','CONTINUOUS'),('A','ByBlock'),('B','ByLayer')]])
    # Fusion rejects layers without a plot style reference (group 390).
    table('LAYER','3','Layer',[(next_handle(),name,[
        (62,7),(6,'CONTINUOUS'),(370,-3),(390,'15')]) for name in layers])
    table('STYLE','C','TextStyle',[((5,'D'),'Standard',[
        (40,0.),(41,1.),(50,0.),(71,0),(42,2.5),(3,'txt'),(4,'')])])
    table('VIEW','E','View',[])
    table('UCS','F','UCS',[])
    table('APPID','10','RegApp',[((5,'11'),'ACAD',[])])
    table('DIMSTYLE','12','DimStyle',[((105,'13'),'Standard',[(40,1.),(41,2.5),(140,2.5),(271,2)])])
    spaces = [('5','*Model_Space'),('6','*Paper_Space')]
    table('BLOCK_RECORD','4','Block',[((5,owner),name,[]) for owner,name in spaces])
    tags.extend([(0,'ENDSEC'),(0,'SECTION'),(2,'BLOCKS')])
    for owner,name in spaces:
        tags.extend([(0,'BLOCK'),next_handle(),(330,owner),(100,'AcDbEntity'),(8,'0'),
                     (100,'AcDbBlockBegin'),(2,name),(70,0),(10,0.),(20,0.),(30,0.),
                     (3,name),(1,''),(0,'ENDBLK'),next_handle(),(330,owner),
                     (100,'AcDbEntity'),(8,'0'),(100,'AcDbBlockEnd')])
    tags.extend([(0,'ENDSEC'),(0,'SECTION'),(2,'ENTITIES')])
    for layer,kind,values in entries:
        subclass = 'Circle' if kind == 'ARC' else kind.title()
        tags.extend([(0,kind),next_handle(),(330,'5'),(100,'AcDbEntity'),(8,layer),(100,'AcDb'+subclass)])
        if inches:
            # Convert XYZ coordinates and circular radii only. SPLINE uses
            # code 40 for its knot vector, which must stay dimensionless.
            for code,v in values:
                if code in (10,20,30,11,21,31) or (code==40 and kind in ('ARC','CIRCLE')):
                    v /= 25.4
                tags.append((code,v))
        else:
            tags.extend(values)
    tags.extend([(0,'ENDSEC'),(0,'SECTION'),(2,'OBJECTS'),(0,'DICTIONARY'),
                 (5,'7'),(330,'0'),(100,'AcDbDictionary'),(281,1),(3,'ACAD_PLOTSTYLENAME'),(350,'14'),
                 (0,'ACDBDICTIONARYWDFLT'),(5,'14'),(330,'7'),(100,'AcDbDictionary'),(281,1),
                 (3,'Normal'),(350,'15'),(100,'AcDbDictionaryWithDefault'),(340,'15'),
                 (0,'ACDBPLACEHOLDER'),(5,'15'),(330,'14'),(0,'ENDSEC'),(0,'EOF')])
    def value(v):
        if isinstance(v,float):
            if not math.isfinite(v):
                raise ValueError('Invalid CAD coordinate')
            return format(v,'.16g')
        return str(v)
    return ''.join(f'{code:3d}\r\n{value(v)}\r\n' for code,v in tags).encode('ascii')


def save(filename, parts, units='mm'):
    path = Path(filename)
    if path.suffix.lower() != '.dxf':
        path = Path(str(path)+'.dxf')
    content = encode(parts,units)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,suffix='.tmp') as out:
            tmp = Path(out.name)
            out.write(content)
        os.replace(tmp,path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    return path
