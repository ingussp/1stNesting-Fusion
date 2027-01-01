"""Read-only geometric audit of a saved CLI job; no CAD imports required."""
import importlib
import json
import math
from pathlib import Path
import sys

BASE=Path(__file__).resolve().parents[1];sys.path.insert(0,str(BASE))
model=importlib.import_module('1stNesting.domain.model')
pose=importlib.import_module('1stNesting.domain.placement')


def strictly_inside(p,ring):
    return model.inside(p,ring) and not any(model.on_segment(a,b,p) for a,b in zip(ring,ring[1:]+ring[:1]))


def overlap(a,b):
    if any(min(max(p[i] for p in a),max(p[i] for p in b))-max(min(p[i] for p in a),min(p[i] for p in b))<1e-6 for i in (0,1)):return False
    for p,q in zip(a,a[1:]+a[:1]):
        for r,s in zip(b,b[1:]+b[:1]):
            if model.cross(p,q,r)*model.cross(p,q,s)<-1e-8 and model.cross(r,s,p)*model.cross(r,s,q)<-1e-8:return True
    return any(strictly_inside(p,b) for p in a) or any(strictly_inside(p,a) for p in b) or strictly_inside([sum(p[i] for p in a)/len(a) for i in (0,1)],b)


def audit(folder):
    folder=Path(folder);job=json.loads((folder/'input.json').read_text(encoding='utf-8'));session=json.loads((folder/'session.json').read_text(encoding='utf-8'));result=json.loads((folder/'result.json').read_text(encoding='utf-8'))
    model.validate_result(result,job);sources={p['id']:p for p in session['state']['parts']};count=0;rotations=set();max_error=0.
    for sheet in result['sheets']:
        for i,p in enumerate(sheet['parts']):
            source=sources[str(p['source'])];angle,x,y=pose.placement_pose(source,session['poses'][source['id']],p)
            actual=pose.transform(source['points'],angle,x,y);assert len(actual)==len(p['points'])
            error=max(math.dist(a,b) for a,b in zip(actual,p['points']));max_error=max(max_error,error)
            assert error<.001,(source['name'],error)
            assert all(model.inside(point,sheet['points']) for point in p['points']),source['name']+' outside sheet'
            for hole in sheet.get('holes',[]):assert not overlap(p['points'],hole),source['name']+' intersects stock hole'
            for other in sheet['parts'][:i]:
                # A legal placement in an explicitly enabled part hole is allowed.
                if any(all(model.inside(q,h) for q in p['points']) for h in other.get('holes',[])):continue
                if any(all(model.inside(q,h) for q in other['points']) for h in p.get('holes',[])):continue
                assert not overlap(p['points'],other['points']),(source['name'],'overlaps',other['source'])
            rotations.add(p['rotation']);count+=1
    return dict(placed=count,sheets=len(result['sheets']),rotations=sorted(rotations),maxTransformErrorMm=max_error,overlaps=0,outsideSheets=0)


if __name__=='__main__':print(json.dumps(audit(sys.argv[1]),ensure_ascii=False))
