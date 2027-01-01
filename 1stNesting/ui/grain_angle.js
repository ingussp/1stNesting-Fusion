'use strict';

// This is the preparation rotation, the inverse of the arrow's direction.
function grainRotation(part) {
    if (!part || !part.grain || part.grain==='None') return 0;
    return -(part.grain==='Y'?90:0)-(part.customAngle?Number(part.angle||0):0);
}

function grainArrow(length, height) {
    const tip=length/2, head=Math.min(length*.22,height*.22), stem=head*.32;
    return `<path class="grain-arrow" fill="#f62421" stroke="#000" stroke-width="1.7"
        stroke-linejoin="round" vector-effect="non-scaling-stroke"
        d="M${-tip} ${-stem} H${tip-head} V${-head} L${tip} 0 L${tip-head} ${head} V${stem} H${-tip} Z"/>`;
}

function grainDial(part) {
    const ticks=[], labels=[];
    for (let degree=0;degree<360;degree+=5) {
        const big=degree%45===0;
        ticks.push(`<path transform="rotate(${-degree})" d="M${big?112:degree%15===0?116:120} 0H125"
            stroke="${big?'#445563':'#9aaab6'}" stroke-width="${big?2:1.2}"/>`);
        if(big) {
            const a=degree*Math.PI/180;
            labels.push(`<text x="${145*Math.cos(a)}" y="${-145*Math.sin(a)}">${degree}°</text>`);
        }
    }
    // Show the part in its X/Y base orientation. The pointer reads the absolute
    // dial value, while the packed Fusion view already includes the saved turn.
    const pose={angle:part.grain==='Y'?-90:0,x:0,y:0};
    const outline=MatchGeometry.map(part.points,pose);
    const [[left,cx,right],[bottom,cy,top]]=MatchGeometry.bounds(outline);
    const scale=178/Math.max(1e-8,Math.hypot(right-left,top-bottom));
    const pieces=part.kind==='match'?part.members.map(m=>{
        const source=state.parts.find(p=>p.id===m.id);
        return [source.points,...(source.holes||[])].map(r=>MatchGeometry.map(r,m));
    }):[[part.points,...(part.machiningContours?.length?part.machiningContours:part.holes||[])]];
    const shapes=pieces.map(rings=>{
        const path=rings.map(r=>'M'+MatchGeometry.map(r,pose).map(p=>p.join(',')).join('L')+'Z').join(' ');
        return `<path d="${path}" fill="#dfe9ef" fill-rule="evenodd" stroke="#748897" vector-effect="non-scaling-stroke"/>`;
    });
    return `<svg id="angle-dial" viewBox="-166 -166 332 332" tabindex="0" role="slider"
        aria-valuemin="0" aria-valuemax="360" aria-label="${escapeHTML(t('grain_angle'))}">
        <circle r="126" fill="#ecf1f5" stroke="#c3cfd9"/>
        <circle r="106" fill="white" stroke="#bccbd6"/>
        ${ticks.join('')}<g text-anchor="middle" dominant-baseline="central">${labels.join('')}</g>
        <g transform="scale(${scale} ${-scale}) translate(${-cx} ${-cy})">${shapes.join('')}</g>
        <g id="angle-pointer">
            ${grainArrow(135,91)}
            <circle r="4" fill="white" stroke="black" stroke-width="1.5"/>
            <circle cx="116" r="9" fill="#f62421" stroke="#000" stroke-width="1.6"/>
            <circle cx="116" r="3" fill="white"/>
        </g>
    </svg>`;
}

function editGrainAngle() {
    // Capture the enabled checkboxes once for both live preview and Save.
    // Matched members inherit their group's direction and have disabled controls.
    const checked=activeRows().filter(p=>p.customAngle);
    if(!checked.length)throw Error(t('angle_hint'));
    const parts=checked.filter(p=>p.grain==='X'||p.grain==='Y');
    const skipped=checked.filter(p=>p.grain!=='X'&&p.grain!=='Y');
    const hint=t('enable_custom_angle_for_this_part_the_set_custom_angle_command_can_only_modify_parts_where');
    if(!parts.length)throw Error(hint);
    const ids=parts.map(p=>p.id), sessionId=state.sessionId;
    const wrap=v=>v<0?(v%360+360)%360:v%360;
    let value=wrap(Number(parts[0].angle||0));
    const names=parts.map(p=>`<li>${escapeHTML(p.name)}</li>`).join('');
    modal('set_custom_angle',`<div class="angle-layout">
        ${grainDial(parts[0])}
        <div class="angle-options">
            <label for="angle-value">${escapeHTML(t('angle'))}</label>
            <div class="angle-number" dir="ltr">
                <button type="button" data-step="-1" aria-label="−1°">−</button>
                <input id="angle-value" name="angle" inputmode="decimal" autocomplete="off" value="${value}">
                <button type="button" data-step="1" aria-label="+1°">+</button>
            </div>
            <div class="angle-presets" dir="ltr">${[0,90,180,270].map(a=>`<button type="button" data-angle="${a}">${a}°</button>`).join('')}</div>
            <div class="hint">${escapeHTML(t('selected_parts_arrows'))}</div>
            <ul>${names}</ul>
        </div></div>
        ${skipped.length?`<div class="warning">${escapeHTML(hint)}<br>${escapeHTML(skipped.map(p=>p.name).join(', '))}</div>`:''}`,
        async form=>{
            const angle=wrap(number(form.get('angle'),-360,360));
            saving=true;
            clearTimeout(timer);
            try {
                await backend('angle',{ids,angle});
                saved=true;
            } finally { saving=false; }
        });
    const dialog=$('#modal'), dial=$('#angle-dial'), input=$('#angle-value');
    dialog.classList.add('angle-modal');
    let timer=null, pendingAngle=null, busy=false, closed=false, saved=false, saving=false, sent=false;
    // At most one CAD update in flight. Coalesce drag events without queuing
    // whole model snapshots or allowing an old update to follow Cancel.
    async function flush() {
        timer=null;
        if(closed||saving||busy||pendingAngle===null||!dialog.open)return;
        const angle=pendingAngle;
        pendingAngle=null;
        busy=sent=true;
        try { await request('angle_preview',{sessionId,ids,angle}); }
        catch(error) { if(!closed)notify(error.message,true); }
        finally {
            busy=false;
            if(!closed&&!saving&&pendingAngle!==null&&!timer)timer=setTimeout(flush,40);
        }
    }
    function update(degrees,fromInput=false,preview=true) {
        if(saving||closed)return;
        value=wrap(degrees);
        if(!fromInput)input.value=String(value);
        input.removeAttribute('aria-invalid');
        $('#dialog-save').disabled=false;
        $('#angle-pointer').setAttribute('transform',`rotate(${-value})`);
        dial.setAttribute('aria-valuenow',value);
        dial.setAttribute('aria-valuetext',value+'°');
        for(const b of $$('.angle-presets button'))b.setAttribute('aria-pressed',Number(b.dataset.angle)===value);
        if(preview&&connected){
            pendingAngle=value;
            if(!timer&&!busy)timer=setTimeout(flush,40);
        }
    }
    function turn(e) {
        const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(dial.getScreenCTM().inverse());
        if(Math.hypot(p.x,p.y)>7)update(Math.round(Math.atan2(-p.y,p.x)*180/Math.PI));
    }
    dial.onpointerdown=e=>{
        if(e.button!==0||!e.isPrimary)return;
        dial.focus({preventScroll:true});
        dial.setPointerCapture(e.pointerId);
        turn(e);
    };
    dial.onpointermove=e=>{if(dial.hasPointerCapture(e.pointerId))turn(e);};
    dial.onpointerup=e=>{if(dial.hasPointerCapture(e.pointerId))turn(e);};
    dial.addEventListener('wheel',e=>{
        if(!e.deltaY)return;
        e.preventDefault();
        update(value-Math.sign(e.deltaY)*(e.shiftKey?10:1));
    },{passive:false});
    function step(e) {
        const delta={ArrowLeft:-1,ArrowRight:1,ArrowUp:1,ArrowDown:-1,PageUp:10,PageDown:-10}[e.key];
        if(delta){e.preventDefault();update(value+delta);}
        else if(e.target===dial&&['Home','End'].includes(e.key)){e.preventDefault();update(e.key==='Home'?0:359);}
    }
    dial.onkeydown=step;
    input.onkeydown=e=>{if(!['ArrowLeft','ArrowRight'].includes(e.key))step(e);};
    input.oninput=()=>{
        try {update(number(input.value,-360,360),true);}
        catch {input.setAttribute('aria-invalid','true');$('#dialog-save').disabled=true;}
    };
    for(const b of $$('.angle-number button'))b.onclick=()=>update(value+Number(b.dataset.step));
    for(const b of $$('.angle-presets button'))b.onclick=()=>update(Number(b.dataset.angle));
    dialog.addEventListener('close',()=>{
        closed=true;
        clearTimeout(timer);
        if(sent&&!saved)request('angle_preview',{sessionId,angle:null}).catch(()=>{});
    },{once:true});
    update(value,false,false);
    dial.focus({preventScroll:true});
}
