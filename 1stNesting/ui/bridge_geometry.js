'use strict';
// A strip is convex. Clip each (possibly concave) source ring against its
// four half-planes, retaining points for the local attachment radius test.
const BridgeGeometry=(()=>{
    const eps=1e-6;
    const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
    const cross=(a,b,p)=>(b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0]);
    const next=(r,i)=>r[(i+1)%r.length];
    const area=r=>Math.abs(r.reduce((sum,p,i)=>sum+cross(r[0],p,next(r,i)),0))/2;
    const fail=key=>{throw Error(t(`bridge.${key}`));};
    function clip(r,strip) {
        for(let i=0;i<4 && r.length;i++) {
            const a=strip[i], b=next(strip,i), out=[];
            let p=r.at(-1), u=cross(a,b,p);
            for(const q of r) {
                const v=cross(a,b,q);
                if((u>0&&v<0)||(v>0&&u<0)) out.push(p.map((n,k)=>n+(q[k]-n)*u/(u-v)));
                if(v>=0) out.push(q);
                p=q; u=v;
            }
            r=out;
        }
        return r;
    }
    function nearest(r,point) {
        let best=Infinity, snap;
        for(let i=0;i<r.length;i++) {
            const a=r[i], b=next(r,i), x=b[0]-a[0], y=b[1]-a[1];
            const f=Math.min(1,Math.max(0,((point[0]-a[0])*x+(point[1]-a[1])*y)/(x*x+y*y||1)));
            const q=[a[0]+x*f,a[1]+y*f], d=dist(q,point);
            if(d<best) {best=d; snap=q;}
        }
        return {distance:best,point:snap};
    }
    function layout(data) {
        const parts=data.sheets.flatMap((s,sheet)=>(s.parts||[]).map(p=>({...p,sheet,
            bounds:MatchGeometry.bounds(p.points),holes:p.holes||[]})));
        if(!parts.length) fail('no_result');
        const near=(bounds,p,tol)=>bounds.every(([lo,,hi],k)=>lo<=p[k]+tol&&hi>=p[k]-tol);
        function snap(sheet,point,tol) {
            let ref=null;
            parts.forEach((p,part)=>{
                if(p.sheet!==sheet||!near(p.bounds,point,tol)) return;
                const hit=nearest(p.points,point);
                if(hit.distance<=tol && (!ref||hit.distance<tol)){
                    tol=hit.distance; ref={part,point:hit.point};
                }
            });
            return ref;
        }
        function make(first,second,width,existing=[]) {
            if(!Number.isFinite(width)||width<.001||width>1000000) fail('width_invalid');
            const a=parts[first.part], b=parts[second.part], p=first.point, q=second.point;
            if(!a||!b) fail('geometry');
            if(a===b) fail('different_parts');
            if(a.sheet!==b.sheet) fail('same_sheet');
            if(nearest(a.points,p).distance>eps||nearest(b.points,q).distance>eps) fail('edge_required');
            const length=dist(p,q);
            if(length<=eps) fail('too_short');
            const ext=Math.max(.001,Math.min(width/4,length/4));
            const dx=(q[0]-p[0])/length, dy=(q[1]-p[1])/length;
            const at=(d,w)=>[p[0]+dx*d-dy*w,p[1]+dy*d+dx*w];
            const h=width/2;
            const strip=[at(-ext,-h),at(length+ext,-h),at(length+ext,h),at(-ext,h)];
            const sheet=data.sheets[a.sheet], bounds=MatchGeometry.bounds(strip);
            if(area(strip)-area(clip(sheet.points,strip))>eps ||
                (sheet.holes||[]).some(r=>area(clip(r,strip))>eps)) fail('outside_sheet');
            for(const part of parts) {
                if(part.sheet!==a.sheet||bounds.some(([lo,,hi],k)=>lo>part.bounds[k][2]+eps||hi<part.bounds[k][0]-eps)) continue;
                const common=clip(part.points,strip);
                if(part===a||part===b) {
                    const ref=part===a?p:q;
                    if(area(common)<=eps||common.some(v=>dist(v,ref)>width+ext+.001)) fail('attachment');
                    if(part.holes.some(r=>area(clip(r,strip))>eps)) fail('hole_collision');
                } else {
                    const touches=r=>r.some(v=>nearest(strip,v).distance<=eps)||strip.some(v=>nearest(r,v).distance<=eps);
                    if(area(common)-part.holes.reduce((n,r)=>n+area(clip(r,strip)),0)>eps ||
                        touches(part.points)||part.holes.some(touches)) fail('collision');
                }
            }
            const same=(ref,end)=>ref.part===end.part&&dist(ref.point,end.point)<eps;
            if(existing.some(o=>same(first,o.first)&&same(second,o.second)||same(second,o.first)&&same(first,o.second))) fail('duplicate');
            return {first,second,sheet:a.sheet,width_mm:width,length_mm:length,outer:strip};
        }
        return {parts,make,snap};
    }
    return {layout};
})();