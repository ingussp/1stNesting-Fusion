'use strict';
// All poses map original XY coordinates to millimetres in the editor (Y up).
const MatchGeometry = (() => {
    const epsilon = 1e-6;
    const scale = 1e6;
    const sub = (a,b) => [a[0]-b[0], a[1]-b[1]];
    const add = (a,b) => [a[0]+b[0], a[1]+b[1]];
    const mul = (a,k) => [a[0]*k,a[1]*k];
    const dot = (a,b) => a[0]*b[0]+a[1]*b[1];
    const cross = (a,b) => a[0]*b[1]-a[1]*b[0];
    const length = a => Math.hypot(...a);
    const edge = (points,i) => points[(i+1)%points.length];
    const turn = (p,angle) => {
        const a = angle*Math.PI/180;
        return [p[0]*Math.cos(a)-p[1]*Math.sin(a),p[0]*Math.sin(a)+p[1]*Math.cos(a)];
    };
    function map(points,pose) {
        return points.map(p=>add(turn(p,pose.angle),[pose.x,pose.y]));
    }
    function bounds(points) {
        return [0,1].map(k=>{
            const values=points.map(p=>p[k]), lo=Math.min(...values), hi=Math.max(...values);
            return [lo,(lo+hi)/2,hi];
        });
    }
    function closest(p,a,b) {
        const v=sub(b,a);
        return add(a,mul(v,Math.max(0,Math.min(1,dot(sub(p,a),v)/dot(v,v)))));
    }
    function distance(a,b) {
        let best=Infinity, contact;
        for(const [first,second] of [[a,b],[b,a]]) {
            for(const p of first) for(let j=0;j<second.length;j++) {
                const q=closest(p,second[j],edge(second,j)), d=length(sub(q,p));
                if(d<best) {
                    best=d;
                    contact=first===a?[p,q]:[q,p];
                }
            }
        }
        return {distance:best,contact};
    }
    function path(points) {
        const result=points.map(([x,y])=>({X:Math.round(x*scale),Y:Math.round(y*scale)}));
        if(!ClipperLib.Clipper.Orientation(result)) result.reverse();
        return result;
    }
    function clear(a,b,spacing) {
        const left=bounds(a),right=bounds(b);
        if(left.some(([lo,,hi],k)=>hi+spacing<=right[k][0]+epsilon || lo>=right[k][2]+spacing-epsilon)) return true;
        const clip=new ClipperLib.Clipper(), overlap=[];
        clip.AddPath(path(a),ClipperLib.PolyType.ptSubject,true);
        clip.AddPath(path(b),ClipperLib.PolyType.ptClip,true);
        clip.Execute(ClipperLib.ClipType.ctIntersection,overlap);
        return !overlap.length && (spacing===0 || distance(a,b).distance>=spacing-epsilon);
    }
    // Continuous collision detection. Sweep vertices against edge strips and
    // endpoint circles in both frames so a single pointer jump cannot tunnel.
    function sweep(a,others,delta,gap) {
        let time=1, normal=null;
        const speed2=dot(delta,delta);
        if(speed2<1e-16) return {time,normal};
        function hit(t,n,sign) {
            if(t>=-epsilon && t<time && dot(delta,n)*sign < -1e-8) {
                time=Math.max(0,t);
                normal=mul(n,sign);
            }
        }
        const swept=bounds(a);
        for(const b of others) {
            if(bounds(b).some(([lo,,hi],k)=>lo>swept[k][2]+Math.max(delta[k],0)+gap ||
                hi<swept[k][0]+Math.min(delta[k],0)-gap)) continue;
            for(const [moving,fixed,sign] of [[a,b,1],[b,a,-1]]) {
                const v=mul(delta,sign);
                const orientation=ClipperLib.Clipper.Orientation(fixed.map(([X,Y])=>({X,Y})))?1:-1;
                for(let j=0;j<fixed.length;j++) {
                    const start=fixed[j], line=sub(edge(fixed,j),start), size=length(line);
                    const tangent=mul(line,1/size), n=mul([tangent[1],-tangent[0]],orientation);
                    const approach=dot(v,n);
                    for(const p of moving) {
                        const rel=sub(p,start);
                        if(approach < -1e-8) {
                            const t=(gap-dot(rel,n))/approach;
                            const along=dot(add(rel,mul(v,t)),tangent);
                            if(along>=-epsilon && along<=size+epsilon) {
                                if(!gap && (along<epsilon || along>size-epsilon)) {
                                    // A vertex grazing an endpoint can continue along the boundary.
                                    const probe=mul(delta,Math.max(0,t)+1e-4/Math.sqrt(speed2));
                                    if(clear(a.map(p=>add(p,probe)),b,0)) continue;
                                }
                                hit(t,n,sign);
                            }
                        }
                        if(sign===1 && gap>0) {
                            const d=dot(rel,v), disc=d*d-speed2*(dot(rel,rel)-gap*gap);
                            if(d<0 && disc>0) {
                                const t=(-d-Math.sqrt(disc))/speed2;
                                hit(t,mul(add(rel,mul(v,t)),1/gap),sign);
                            }
                        }
                    }
                }
            }
        }
        return {time,normal};
    }
    function move(points,others,delta,gap) {
        const valid=p=>others.every(b=>clear(p,b,gap));
        const shift=v=>points.map(p=>add(p,v));
        // Reopened layouts may need correction after an increased spacing.
        if(!valid(points)) return delta;
        const first=sweep(points,others,delta,gap);
        let step=mul(delta,first.time);
        if(first.normal) {
            const remaining=sub(delta,step);
            const slide=sub(remaining,mul(first.normal,dot(remaining,first.normal)));
            const next=sweep(shift(step),others,slide,gap);
            step=add(step,mul(slide,next.time));
        }
        return valid(shift(step)) ? step : [0,0];
    }
    function hull(points) {
        const sorted=points.sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
        function chain(order) {
            const result=[];
            for(const p of order) {
                while(result.length>1 && cross(sub(result.at(-1),result.at(-2)),sub(p,result.at(-1)))<=0) result.pop();
                result.push(p);
            }
            return result.slice(0,-1);
        }
        return chain(sorted).concat(chain(sorted.slice().reverse()));
    }
    // FreeCAD's local connectors span only facing parallel edges at minimum
    // distance. For a corner or curve use short anchors on the two boundaries.
    function connectors(first,second,{distance:d,contact}) {
        const bridges=[];
        for(let i=0;i<first.length;i++) {
            const a=first[i], line=sub(edge(first,i),a), size=length(line);
            const u=mul(line,1/size), n=[u[1],-u[0]];
            for(let j=0;j<second.length;j++) {
                const c=second[j], end=edge(second,j), v=sub(end,c);
                if(dot(u,v)>=0 || Math.abs(cross(u,v))>length(v)*1e-7) continue;
                if(Math.abs(dot(sub(c,a),n)-d)>epsilon) continue;
                const lo=Math.max(0,dot(sub(end,a),u)),hi=Math.min(size,dot(sub(c,a),u));
                if(hi-lo<=epsilon) continue;
                const p=add(a,mul(u,lo)),q=add(a,mul(u,hi));
                if(d>epsilon) bridges.push([p,q,closest(q,c,end),closest(p,c,end)]);
                else return [];
            }
        }
        if(bridges.length) return bridges;
        const anchors=[];
        const width=Math.max(.0001,Math.min(Math.max(.01,d/100),...[first,second].flatMap(r=>bounds(r).map(([lo,,hi])=>(hi-lo)/100))));
        [first,second].forEach((ring,k)=>{
            ring.forEach((p,i)=>{
                const q=edge(ring,i), centre=contact[k];
                if(length(sub(closest(centre,p,q),centre))>epsilon) return;
                for(const end of [p,q]) {
                    const v=sub(end,centre);
                    anchors.push(add(centre,mul(v,Math.min(1,width/(length(v)||1)))));
                }
            });
        });
        return [hull(anchors)];
    }
    function envelope(rings) {
        const polygons=rings.map(r=>ClipperLib.Clipper.Orientation(pathRaw(r))?r:r.slice().reverse());
        function pathRaw(r) { return r.map(([X,Y])=>({X,Y})); }
        const links=[], components=rings.map((_,i)=>i), paths=polygons.map(path);
        for(let i=0;i<rings.length;i++) for(let j=0;j<i;j++)
            links.push({i,j,...distance(polygons[i],polygons[j])});
        for(const link of links.sort((a,b)=>a.distance-b.distance)) {
            const {i,j}=link, from=components[i], to=components[j];
            if(from===to) continue;
            for(const bridge of connectors(polygons[i],polygons[j],link)) paths.push(path(bridge));
            components.forEach((id,k)=>{if(id===from) components[k]=to;});
        }
        const clip=new ClipperLib.Clipper(), result=[];
        clip.AddPaths(paths,ClipperLib.PolyType.ptSubject,true);
        const fill=ClipperLib.PolyFillType.pftNonZero;
        clip.Execute(ClipperLib.ClipType.ctUnion,result,fill,fill);
        const outer=result.filter(p=>ClipperLib.Clipper.Orientation(p));
        if(outer.length!==1) throw Error(t('failed_to_update_contour_state'));
        return outer[0].map(p=>[p.X/scale,p.Y/scale]);
    }
    return {map,turn,bounds,clear,move,envelope};
})();