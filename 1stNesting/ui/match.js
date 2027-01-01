'use strict';
function matchedOwners(parts=state.parts) {
    const owners=new Map();
    for(const group of parts.filter(p=>p.kind==='match'))
        for(const m of group.members) owners.set(m.id,group);
    return owners;
}
function activeRows() {
    const owners=matchedOwners();
    return state.parts.filter(p=>!owners.has(p.id));
}
function partCount() {
    return state.parts.reduce((n,p)=>n+(p.kind==='match'?0:p.quantity),0);
}
function refreshMatchedRows() {
    const owners=matchedOwners();
    for(const row of $$('#parts-table tbody tr')) {
        const owner=owners.get(row.dataset.id);
        const part=state.parts.find(p=>p.id===row.dataset.id);
        if(owner) {
            row.classList.add('match-member');
            row.querySelectorAll('input,select').forEach(e=>e.disabled=true);
            row.title=owner.name;
        } else if(part.kind==='match') {
            row.classList.add('match-row');
            row.querySelector('.sub').textContent=t('perimeter.matched')+' · '+part.members.length;
            row.querySelector('.name').textContent=part.name;
            if(part.members.some(m=>document.querySelector('tr.mismatch[data-id="'+CSS.escape(m.id)+'"]')))
                row.classList.add('mismatch');
        }
    }
}
function updateQuantities() {
    const owners=matchedOwners();
    for(const p of state.parts) if(owners.has(p.id)) p.quantity=owners.get(p.id).quantity;
}
function openMatch() {
    const geometry=MatchGeometry;
    const groups=state.parts.filter(p=>p.kind==='match' &&
        (selected.has(p.id)||p.members.some(m=>selected.has(m.id))));
    if(groups.length>1) throw Error(t('grain_match.single_group'));
    const existing=groups[0], saved=existing?.members||[];
    const byId=new Map(state.parts.map(p=>[p.id,p]));
    const ids=new Set([...saved.map(m=>m.id),...selected]);
    const parts=[...ids].map(id=>byId.get(id)).filter(p=>p&&p.kind!=='match');
    if(parts.length<2) throw Error(t('grain_match.select'));
    if(parts.some(p=>p.quantity!==parts[0].quantity)) throw Error(t('grain_match.equal'));
    const gap=state.settings.spacing;
    // When reopening, edit exactly the orientation shown in the Fusion preview.
    // Undo this common rotation on save so the grain rule is applied only once.
    const pre=existing?grainRotation(existing):0;
    function turnPose(p,angle) {
        const [x,y]=geometry.turn([p.x,p.y],angle);
        return {...p,x,y,angle:p.angle+angle};
    }
    const poses=parts.map((p,i)=>{
        if(saved[i]) return turnPose(saved[i],pre);
        const angle=grainRotation(p);
        const box=geometry.bounds(geometry.map(p.points,{angle,x:0,y:0}));
        return {id:p.id,x:-box[0][0],y:-box[1][0],angle};
    });
    const ring=i=>geometry.map(parts[i].points,poses[i]);
    const boxes=parts.map((p,i)=>geometry.bounds(ring(i)));
    const sizes=boxes.map(box=>box.map(([lo,,hi])=>hi-lo));
    const smallest=sizes.slice().sort((a,b)=>a[0]*a[1]-b[0]*b[1])[0];
    const grid=Math.max(1,Math.round(Math.min(...smallest)/10));
    const side=1.4*Math.sqrt(sizes.reduce((sum,[w,h])=>sum+w*h,0));
    // Leave enough room to turn a newly added member about its centre.
    const extra=Math.max(0,...sizes.slice(saved.length).map(([w,h])=>Math.abs(w-h)/2));
    const step=n=>Math.ceil((n+Math.max(20,gap+extra))/grid)*grid;
    let x=0,y=saved.length?Math.max(...boxes.slice(0,saved.length).map(b=>b[1][2]))+step(0):0,height=0;
    for(let i=saved.length;i<parts.length;i++) {
        const [w,h]=sizes[i];
        if(x && x+w>side) { x=0; y+=step(height); height=0; }
        poses[i].x+=x; poses[i].y+=y;
        x+=step(w); height=Math.max(height,h);
    }
    function valid() {
        const rings=parts.map((_,i)=>ring(i));
        return rings.every((a,i)=>rings.slice(0,i).every(b=>geometry.clear(a,b,gap)));
    }
    async function commit(group) {
        const next=state.parts.filter(p=>p!==existing);
        if(group) next.push(group);
        const ids=group?[group.id]:[];
        if(connected) {
            const answer=await request('match',{sessionId:state.sessionId,state:{...serialState(),parts:next}});
            applyState(answer.state);
        } else { state.parts=next; render(); }
        applySelection(ids);
        syncSelection();
    }
    async function save() {
        if(!valid()) throw Error(t('grain_match.overlap'));
        const local=poses.map(p=>turnPose(p,-pre));
        const box=geometry.bounds(parts.flatMap((p,i)=>geometry.map(p.points,local[i])));
        const members=local.map(p=>({...p,x:p.x-box[0][0],y:p.y-box[1][0]}));
        const points=geometry.envelope(members.map((m,i)=>geometry.map(parts[i].points,m)));
        const holes=members.flatMap((m,i)=>(parts[i].selectedHoles||[]).map(h=>geometry.map(parts[i].holes[h],m)));
        const group={id:existing?.id||crypto.randomUUID(),kind:'match',name:parts.map(p=>p.name).join(' + '),
            rotations:existing?.rotations||state.settings.defaultRotations,quantity:parts[0].quantity,
            grain:existing?.grain||'None',angle:existing?.angle||0,customAngle:existing?.customAngle||false,
            members,points,holes,selectedHoles:holes.map((_,i)=>i)};
        await commit(group);
    }
    modal('grain_match.title',`
        <p class="hint" id="match-hint">${escapeHTML(t('grain_match.hint'))}</p>
        <div class="toolbar match-tools">
            <button type="button" id="match-rotate">${escapeHTML(t('rotate'))} ↻ 90°</button>
            <span class="hint">${escapeHTML(t('part_spacing'))} · ${display(gap)} ${state.settings.units}</span>
            <span class="spacer"></span>
            <button type="button" id="match-out" aria-label="${escapeHTML(t('bridge.zoom_out'))}">−</button>
            <button type="button" id="match-in" aria-label="${escapeHTML(t('bridge.zoom_in'))}">+</button>
            <button type="button" id="match-fit">${escapeHTML(t('bridge.fit'))}</button>
        </div>
        <div class="match-work">
            <div class="match-list">${parts.map((p,i)=>`<button type="button" data-member="${i}">${i+1}. ${escapeHTML(p.name)}</button>`).join('')}</div>
            <svg id="group-canvas" class="canvas" aria-describedby="match-hint" tabindex="0"></svg>
        </div>
        <div class="toolbar match-status"><span role="status" id="match-message"></span><span class="spacer"></span>
        <button type="button" id="match-remove">${escapeHTML(t('grain_match.remove'))}</button></div>`,save,'grain_match.save');
    $('#modal').classList.add('match-modal');
    const svg=$('#group-canvas'), status=$('#match-message');
    let current=0, drag=null;
    const path=(points,closed)=>'M'+points.map(p=>p.join(',')).join('L')+(closed?'Z':'');
    svg.innerHTML=parts.map((p,i)=>{
        const details=[...(p.holes||[]).map(h=>path(h,true)),...(p.displayEdges||p.machiningContours||[]).map(h=>path(h,!p.displayEdges))];
        return `<g data-piece="${i}" style="--piece:${colors[i%colors.length]}"><title>${escapeHTML(p.name)}</title>
            <path class="outline" d="${path(p.points,true)}"/><path class="machining" d="${details.join(' ')}"/></g>`;
    }).join('');
    const pieces=[...svg.querySelectorAll('[data-piece]')];
    const buttons=$$('.match-list button');
    function draw(message) {
        const ok=valid();
        for(const [i,pose] of poses.entries()) {
            pieces[i].setAttribute('transform',`scale(1 -1) translate(${pose.x} ${pose.y}) rotate(${pose.angle})`);
            pieces[i].classList.toggle('current',i===current);
            buttons[i].setAttribute('aria-pressed',String(i===current));
        }
        status.textContent=message||t(ok?'grain_match.ready':'grain_match.overlap');
        status.classList.toggle('invalid',!ok||!!message);
        $('#dialog-save').disabled=!ok;
    }
    function fit() {
        const [[lo,,hi],[bottom,,top]]=geometry.bounds(parts.flatMap((_,i)=>ring(i)));
        const pad=Math.max(hi-lo,top-bottom)*.16;
        svg.setAttribute('viewBox',[lo-pad,-top-pad,hi-lo+2*pad,top-bottom+2*pad].join(' '));
    }
    function zoom(factor,anchor) {
        const {x,y,width,height}=svg.viewBox.baseVal;
        const [cx,cy]=anchor||[x+width/2,y+height/2];
        if(width*factor<.001 || width*factor>1e8) return;
        svg.setAttribute('viewBox',[cx+(x-cx)*factor,cy+(y-cy)*factor,width*factor,height*factor].join(' '));
    }
    function rotate() {
        const pose=poses[current], original={...pose}, box=geometry.bounds(ring(current));
        const centre=box.map(axis=>axis[1]);
        pose.x=centre[0]+original.y-centre[1];
        pose.y=centre[1]-original.x+centre[0];
        pose.angle=(pose.angle-90)%360;
        if(!valid()) { Object.assign(pose,original); draw(t('grain_match.rotation_blocked')); }
        else draw();
    }
    function move(target) {
        const pose=poses[current], points=ring(current);
        const others=parts.flatMap((_,i)=>i===current?[]:[ring(i)]);
        const start=[pose.x,pose.y], box=geometry.bounds(points);
        const boxes=others.map(geometry.bounds);
        const delta=target.map((value,k)=>{
            const offsets=box[k].map(p=>p-start[k]);
            const candidates=boxes.flatMap(b=>[
                b[k][2]+gap-offsets[0], b[k][0]-gap-offsets[2],
                ...b[k].flatMap(a=>offsets.map(offset=>a-offset))
            ]);
            const nearest=candidates.reduce((a,b)=>Math.abs(a-value)<=Math.abs(b-value)?a:b);
            const snapped=Math.abs(nearest-value)<=7/svg.getScreenCTM().a?nearest:Math.round(value/grid)*grid;
            return snapped-start[k];
        });
        const [dx,dy]=geometry.move(points,others,delta,gap);
        pose.x+=dx; pose.y+=dy;
        draw();
    }
    function point(e,matrix=svg.getScreenCTM().inverse()) {
        const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix);
        return [p.x,p.y];
    }
    svg.onpointerdown=e=>{
        if(e.button!==0&&e.button!==1) return;
        e.preventDefault();
        const piece=e.target.closest('[data-piece]');
        if(piece&&e.button===0) current=Number(piece.dataset.piece);
        const {x,y,width,height}=svg.viewBox.baseVal;
        drag={pan:!piece||e.button===1,from:point(e),matrix:svg.getScreenCTM().inverse(),
              pose:{...poses[current]},view:[x,y,width,height]};
        svg.setPointerCapture(e.pointerId);
        draw();
    };
    svg.onpointermove=e=>{
        if(!drag) return;
        const p=point(e,drag.matrix), dx=p[0]-drag.from[0], dy=p[1]-drag.from[1];
        if(drag.pan) {
            const [x,y,w,h]=drag.view;
            svg.setAttribute('viewBox',[x-dx,y-dy,w,h].join(' '));
        } else move([drag.pose.x+dx,drag.pose.y-dy]);
    };
    svg.onlostpointercapture=svg.onpointercancel=svg.onpointerup=()=>{drag=null;};
    svg.onwheel=e=>{e.preventDefault();zoom(e.deltaY<0?.85:1/.85,point(e));};
    buttons.forEach((button,i)=>button.onclick=()=>{current=i;draw();});
    $('#match-rotate').onclick=rotate;
    $('#match-fit').onclick=fit;
    $('#match-in').onclick=()=>zoom(.8);
    $('#match-out').onclick=()=>zoom(1.25);
    $('#match-remove').hidden=!existing;
    $('#match-remove').onclick=async()=>{
        try { if(existing) await commit(null); $('#modal').close(); }
        catch(error) { $('#dialog-error').hidden=false; $('#dialog-error').textContent=error.message; }
    };
    fit(); draw();
}
