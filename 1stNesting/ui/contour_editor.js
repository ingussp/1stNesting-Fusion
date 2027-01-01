'use strict';
// Part and stock editors use the same pan, zoom and contour selection gestures.
function contourTools(kind){
    return `<div class="toolbar stock-view-tools">
        <button type="button" data-${kind}-view="in" data-t-title="bridge.zoom_in" aria-label="${escapeHTML(t('bridge.zoom_in'))}">＋</button>
        <button type="button" data-${kind}-view="out" data-t-title="bridge.zoom_out" aria-label="${escapeHTML(t('bridge.zoom_out'))}">−</button>
        <button type="button" data-${kind}-view="fit" data-t="bridge.fit"></button></div>`;
}

function bindContourView(svg,kind,toggle){
    const read=()=>svg.getAttribute('viewBox').split(' ').map(Number);
    const set=box=>svg.setAttribute('viewBox',box.join(' '));
    const hole='data-'+kind+'-hole', tool='data-'+kind+'-view';
    let drag=null;
    function zoom(factor,anchor){
        const [x,y,w,h]=read(), initial=Number(svg.dataset.fit.split(' ')[2]);
        if(w*factor<initial*.015 || w*factor>initial*12)return;
        const {x:cx,y:cy}=anchor||{x:x+w/2,y:y+h/2};
        set([cx+(x-cx)*factor,cy+(y-cy)*factor,w*factor,h*factor]);
    }
    for(const button of svg.parentElement.querySelectorAll('['+tool+']')){
        button.addEventListener('click',()=>{
            const action=button.getAttribute(tool);
            if(action==='fit')svg.setAttribute('viewBox',svg.dataset.fit);
            else zoom(action==='in'?.8:1.25);
        });
    }
    const point=(e,matrix)=>new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix);
    svg.addEventListener('wheel',e=>{
        e.preventDefault();
        zoom(e.deltaY<0?.85:1/.85,point(e,svg.getScreenCTM().inverse()));
    },{passive:false});
    svg.addEventListener('pointerdown',e=>{
        if(!e.isPrimary||![0,1].includes(e.button))return;
        drag={id:e.pointerId,x:e.clientX,y:e.clientY,view:read(),matrix:svg.getScreenCTM().inverse(),
              index:e.button===0?e.target.getAttribute(hole):null,moved:false};
        svg.setPointerCapture(e.pointerId);
    });
    svg.addEventListener('pointermove',e=>{
        if(!drag||drag.id!==e.pointerId)return;
        if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>4)drag.moved=true;
        if(!drag.moved)return;
        const a=new DOMPoint(drag.x,drag.y).matrixTransform(drag.matrix), b=point(e,drag.matrix);
        const [x,y,w,h]=drag.view;
        set([x+a.x-b.x,y+a.y-b.y,w,h]);
    });
    svg.addEventListener('pointerup',e=>{
        if(!drag||drag.id!==e.pointerId)return;
        const d=drag;drag=null;
        svg.releasePointerCapture(e.pointerId);
        if(!d.moved&&d.index!==null)toggle(Number(d.index));
    });
    svg.addEventListener('lostpointercapture',()=>drag=null);
    svg.addEventListener('keydown',e=>{
        if((e.key==='Enter'||e.key===' ')&&e.target.hasAttribute(hole)){
            e.preventDefault();
            const index=Number(e.target.getAttribute(hole));
            toggle(index);
            svg.querySelector('['+hole+'="'+index+'"]').focus();
        }
    });
}

function showClearance(card,mode,customValue){
    const value=card.querySelector('input');
    const select=card.querySelector('select');
    select.value=mode;
    select.title=t(mode==='same'?'same_spacing':'custom');
    value.disabled=mode!=='custom';
    value.value=value.disabled?display(state.settings.spacing):customValue;
    card.querySelector('.muted').textContent=state.settings.units==='inch'?'in':'mm';
}

// Use the same controls as the material tab. Keep edits local until Save.
function editStockClearance(){
    const card=$('#stock-clearance').cloneNode(true);
    card.id='stock-edit-clearance';
    const mode=card.querySelector('select'),value=card.querySelector('input');
    mode.id='stock-edit-clearance-mode';
    value.id='stock-edit-hole-clearance';
    value.removeAttribute('data-setting');
    value.classList.remove('invalid');
    const initial=state.settings.holeClearance;
    let custom=display(initial);
    showClearance(card,state.settings.clearanceMode,custom);
    mode.addEventListener('change',()=>showClearance(card,mode.value,custom));
    value.addEventListener('input',()=>{custom=value.value;});
    $('#dialog-body').append(card);
    return ()=>{
        // Avoid rounding a saved millimetre value when the dialog displays inches.
        const changed=mode.value==='custom' && value.value!==display(initial);
        return {clearanceMode:mode.value,holeClearance:changed?number(mm(value.value),0,1e7):initial};
    };
}

function holeLabel(points,index){
    const {w,h}=stockBounds(points);
    return '#'+(index+1)+' · '+display(w)+' × '+display(h)+' '+state.settings.units;
}

function markPartHoles(){
    const parts=requireParts();
    if(parts.length!==1)throw Error(t('one_part'));
    const part=parts[0],holes=part.holes||[];
    if(part.kind==='match')throw Error(t('grain_match.single_group'));
    if(!holes.length){
        modal('mark_holes_dialog_title',`<p>${escapeHTML(t('mark_holes_no_inner_contours'))}</p>`,null);
        return;
    }
    const labels=holes.map(holeLabel);
    const rows=labels.map((label,i)=>`<label class="switch-line"><input type="checkbox" name="hole" value="${i}"
        ${part.selectedHoles?.includes(i)?'checked':''}>${escapeHTML(label)}</label>`).join('');
    modal('mark_holes_dialog_title',`<strong>${escapeHTML(part.name)}</strong>
        <p class="hint">${escapeHTML(t('mark_holes_dialog_hint'))}</p>
        <div class="stock-editor hole-editor"><div class="editor-list">${rows}</div>
        <div>${contourTools('part')}<svg class="canvas stock-canvas" id="hole-canvas" aria-label="${escapeHTML(part.name)}"></svg></div></div>`,async form=>{
        const indices=form.getAll('hole').map(Number);
        const current=state.parts.find(p=>p.id===part.id);
        if(!current||current.snapshot!==part.snapshot)throw Error(t('mark_holes_select_part_first'));
        if(connected){
            const draft=structuredClone(serialState());
            draft.parts.find(p=>p.id===part.id).selectedHoles=indices;
            await backend('save',{state:draft});
        }else{
            current.selectedHoles=indices;
            render();
        }
        notify(tf('mark_holes_applied_s',indices.length));
    });
    $('#modal').classList.add('stock-modal');
    const svg=$('#hole-canvas'), checks=$$('#modal [name="hole"]');
    fitSVG(svg,[part.points]);
    svg.dataset.fit=svg.getAttribute('viewBox');
    const ys=part.points.map(p=>p[1]);
    const contours=holes.map((h,i)=>`<path data-part-hole="${i}" role="button" tabindex="0"
        aria-label="${escapeHTML(labels[i])}" d="${contourPath([h])}" vector-effect="non-scaling-stroke">
        <title>${escapeHTML(labels[i])}</title></path>`).join('');
    svg.innerHTML=`<g transform="translate(0 ${Math.min(...ys)+Math.max(...ys)}) scale(1 -1)">
        ${polygonMarkup(part.points)}${contours}</g>`;
    const paths=svg.querySelectorAll('[data-part-hole]');
    checks.forEach((box,i)=>{
        const update=()=>paths[i].setAttribute('aria-pressed',String(box.checked));
        box.addEventListener('change',update);
        update();
    });
    bindContourView(svg,'part',i=>checks[i].click());
}
