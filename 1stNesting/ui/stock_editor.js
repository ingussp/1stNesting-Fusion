'use strict';
// Stock editing changes a draft; only Save replaces the material record.
let stockDraft=null;
function stockBounds(points){const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);return {x:Math.min(...xs),y:Math.min(...ys),w:Math.max(...xs)-Math.min(...xs),h:Math.max(...ys)-Math.min(...ys)};}
function stockContains(p,ring){let inside=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const a=ring[i],b=ring[j];if((a[1]>p[1])!==(b[1]>p[1])&&p[0]<(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1])+a[0])inside=!inside;}return inside;}
function stockPath(points){return points.map((p,i)=>`${i?'L':'M'}${p[0]},${-p[1]}`).join(' ')+'Z';}
function stockEdges(points){return points.map((a,i)=>{const b=points[(i+1)%points.length];return {a,b,length:Math.hypot(b[0]-a[0],b[1]-a[1])};}).filter(e=>e.length>1e-6).sort((a,b)=>b.length-a.length).slice(0,4);}
function stockGeometry(item){if(item.points?.length)return item.points;return [[0,0],[item.width,0],[item.width,item.height],[0,item.height]];}
// Every redraw starts from the original sheet, including after X/Y switches.
// Use the same axis swap and outer origin as oriented_stock in domain/model.py.
function stockView(item){
    const original=stockGeometry(item),box=stockBounds(original),vertical=item.grain==='Y';
    const mm6=v=>Number(v.toFixed(6));
    const orient=ring=>ring.map(([x,y])=>vertical
        ?[mm6(y-box.y),mm6(box.x+box.w-x)]
        :[mm6(x-box.x),mm6(y-box.y)]);
    const points=orient(original);
    if(vertical && points.length===4){
        const first=points.findIndex(([x,y])=>x===0 && y===0);
        if(first>0)points.push(...points.splice(0,first));
    }
    return {points,holes:(item.holes||[]).map(orient)};
}
function stockSVG(svg,item,interactive=false,fit=true,view=stockView(item)){
 const {points,holes}=view;if(!points?.length||!points.every(p=>p.every(Number.isFinite))){svg.innerHTML='';return;}
 const box=stockBounds(points),size=Math.max(box.w,box.h),font=size*.045,pad=size*.12;
 if(fit){svg.setAttribute('viewBox',`${box.x-pad} ${-box.y-box.h-pad} ${box.w+pad*2} ${box.h+pad*2}`);if(interactive)svg.dataset.fit=svg.getAttribute('viewBox');}
 const selectedHoles=item.selectedHoles??holes.map((_,i)=>i),prefix=svg.id;
 const material=stockPath(points)+selectedHoles.map(i=>stockPath(holes[i])).join('');
 let markup=`<defs><pattern id="${prefix}-blocked" width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="scale(${size/650})"><rect width="12" height="12" fill="#fff1ed"/><path d="M-3,3 L3,-3 M0,12 L12,0 M9,15 L15,9" stroke="#dd907e" stroke-width="1"/></pattern></defs><path class="stock-outline" d="${material}" fill="#ece1c8" fill-rule="evenodd" stroke="#786746" stroke-width="1.6" vector-effect="non-scaling-stroke"/>`;
 holes.forEach((hole,i)=>{const marked=selectedHoles.includes(i),label=holeLabel(hole,i);markup+=`<path d="${stockPath(hole)}" fill="${marked?`url(#${prefix}-blocked)`:'#fff'}" fill-opacity="${marked?1:.35}" stroke="${marked?'#bb4227':'#71808a'}" stroke-dasharray="${marked?'none':'5 4'}" stroke-width="${marked?2:1.3}" vector-effect="non-scaling-stroke" ${interactive?`data-stock-hole="${i}" role="button" tabindex="0" aria-pressed="${marked}" aria-label="${escapeHTML(label)}"`:''}><title>${escapeHTML(label)}</title></path>`;});
 // Four actual edges, not the bounding rectangle of an irregular offcut.
 stockEdges(points).forEach(({a,b,length})=>{const mx=(a[0]+b[0])/2,my=(a[1]+b[1])/2,dx=b[0]-a[0],dy=b[1]-a[1];let nx=-dy/length,ny=dx/length;
  if(!stockContains([mx+nx*size*.005,my+ny*size*.005],points)){nx=-nx;ny=-ny;}
  const offset=Math.min(font*1.1,Math.min(box.w,box.h)*.05),x=mx+nx*offset,y=-(my+ny*offset);let angle=-Math.atan2(dy,dx)*180/Math.PI;if(angle>90)angle-=180;if(angle<-90)angle+=180;
  const label=`${display(length)} ${state.settings.units}`;markup+=`<text class="stock-dimension" data-length="${length}" x="${x}" y="${y}" transform="rotate(${angle} ${x} ${y})" text-anchor="middle" dominant-baseline="middle" font-size="${font}" fill="#3c4650" stroke="#fff" stroke-width="${font*.15}" paint-order="stroke" stroke-linejoin="round">${escapeHTML(label)}</text>`;
 });
 if(item.grain==='X'||item.grain==='Y'){
  const half=Math.min(box.w,box.h)*.145,valid=p=>stockContains(p,points)&&!holes.some((h,i)=>selectedHoles.includes(i)&&stockContains(p,h));let center=null,best=Infinity;
  for(let ix=1;ix<10;ix++)for(let iy=1;iy<10;iy++){const p=[box.x+box.w*ix/10,box.y+box.h*iy/10];if(!Array.from({length:9},(_,i)=>{const d=(i/4-1)*half;return valid([p[0]+d,p[1]]);}).every(Boolean))continue;const score=Math.hypot(ix-5,iy-5);if(score<best){center=p;best=score;}}
  if(!center)center=[box.x+box.w/2,box.y+box.h/2];const [cx,cy]=center,head=size*.022;
  markup+=`<g class="stock-grain" pointer-events="none" data-direction="${item.grain}" fill="#151515">
  <g transform="translate(${cx} ${-cy})">${grainArrow(half*2,half*1.3)}</g>
  <text x="${cx}" y="${-cy-head*2}" text-anchor="middle" dominant-baseline="middle" font-size="${font}" stroke="#fff" stroke-width="${font*.12}" paint-order="stroke">${item.grain}</text><title>${escapeHTML(t('texture'))}: ${item.grain}</title></g>`;
 }
 svg.innerHTML=markup;
}
function renderStockPreview(){const item=state.stock.find(s=>s.id===stockSelected),card=$('#stock-preview-card');card.hidden=!item;if(!item)return;$('#stock-preview-name').textContent=item.name;stockSVG($('#stock-preview'),item);}
function selectStock(id){stockSelected=id;$$('[data-stock]').forEach(row=>row.classList.toggle('selected',row.dataset.stock===id));$$('[data-stock-select]').forEach(input=>input.checked=input.dataset.stockSelect===id);renderStockPreview();}
function stockRefresh(fit=false){
    if(!stockDraft)return;
    const view=stockView(stockDraft);
    stockSVG($('#stock-canvas'),stockDraft,true,fit,view);
    $$('#modal [name="stock-hole"]').forEach(el=>{
        const i=Number(el.value);
        el.checked=stockDraft.selectedHoles.includes(i);
        el.nextElementSibling.textContent=holeLabel(view.holes[i],i);
    });
}
function stockToggleHole(index){
    if(!stockDraft)return;
    const selected=stockDraft.selectedHoles;
    stockDraft.selectedHoles=selected.includes(index)?selected.filter(i=>i!==index):[...selected,index];
    stockRefresh();
}
function editStock(edit=false){
    const old=edit?state.stock.find(s=>s.id===stockSelected):null;
    if(edit&&!old)throw Error(t('select_stock'));
    const offcut=old?.kind==='offcut'||!!old?.holes?.length;
    const {width,height,quantity}=state.lastSheet||{width:2440,height:1220,quantity:1};
    stockDraft=old?structuredClone(old):{id:crypto.randomUUID(),name:t('sheet'),kind:'sheet',
        width,height,quantity,grain:'None',holes:[],selectedHoles:[]};
    stockDraft.points=stockGeometry(stockDraft);
    stockDraft.holes||=[];
    stockDraft.selectedHoles??=stockDraft.holes.map((_,i)=>i);
    const box=stockBounds(stockDraft.points);
    stockDraft.width=box.w;
    stockDraft.height=box.h;
    const dimensionAttrs='inputmode="decimal" '+(offcut?'readonly':'');
    const rows=stockDraft.holes.map((_,i)=>`<label class="switch-line">
        <input type="checkbox" name="stock-hole" value="${i}"><span></span></label>`).join('');
    modal(edit?'edit':'add_rectangular_sheet',`<div class="form-grid">
        ${field('name','material',stockDraft.name)}
        ${field('width','sheet_width',display(box.w),dimensionAttrs)}
        ${field('height','sheet_height',display(box.h),dimensionAttrs)}
        ${field('quantity','qty',stockDraft.quantity,'inputmode="numeric"')}
        ${selectField('grain','texture',[['None','—'],['X','X'],['Y','Y']],stockDraft.grain)}
        </div><p class="hint">${escapeHTML(t('units'))}: ${state.settings.units}</p>
        <div class="stock-editor ${rows?'':'rectangular'}">
        ${rows?`<div class="editor-list"><h2>${escapeHTML(t('mark_holes'))}</h2>
             <p class="hint">${escapeHTML(t('stock_hole_hint'))}</p>${rows}</div>`:''}
        <div>${contourTools('stock')}<svg id="stock-canvas" class="canvas stock-canvas"
             role="group" aria-label="${escapeHTML(t('sheet_or_offcut'))}"></svg></div></div>`,async f=>{
        const count=number(f.get('quantity'),1,100000,true),grain=f.get('grain'),name=String(f.get('name')).trim();
        if(!name)throw Error(t('name_required'));
        const item={...stockDraft,name,quantity:count,grain};
        if(!offcut)Object.assign(item,dimensions(f.get('width'),f.get('height')));
        const draft=structuredClone(serialState());
        if(edit)Object.assign(draft.settings,readClearance());
        const duplicate=!edit&&draft.stock.find(s=>s.kind!=='offcut'&&!s.holes?.length&&
            s.width===item.width&&s.height===item.height&&s.grain===grain);
        if(duplicate)duplicate.quantity=number(duplicate.quantity+count,1,100000,true);
        else if(edit)draft.stock[draft.stock.findIndex(s=>s.id===old.id)]=item;
        else draft.stock.push(item);
        // Remember the entered quantity, even when adding to an existing row.
        const extra=edit?{}:{lastSheet:{width:item.width,height:item.height,quantity:count}};
        if(connected)await backend('save',{state:draft,...extra});
        else applyState({...draft,...extra});
        selectStock(duplicate?duplicate.id:item.id);
    });
    function dimensions(rawWidth,rawHeight){
        // Reopening an inch display must not round the original millimetres.
        const w=rawWidth===display(box.w)?box.w:mm(rawWidth);
        const h=rawHeight===display(box.h)?box.h:mm(rawHeight);
        if(w<=0||h<=0)throw Error(t('positive_dimensions'));
        return {width:w,height:h,points:[[0,0],[w,0],[w,h],[0,h]]};
    }
    $('#modal').classList.add('stock-modal');
    const readClearance=edit?editStockClearance():null;
    const controls=$$('#dialog-body input,#dialog-body select');
    for(const control of controls)control.addEventListener('input',()=>{$('#dialog-error').hidden=true;});
    const form=$('#modal-form').elements;
    form.grain.addEventListener('change',()=>{
        stockDraft.grain=form.grain.value;
        stockRefresh(true);
    });
    if(!offcut)for(const el of [form.width,form.height]){
        el.addEventListener('input',()=>{
            let rect;
            try{rect=dimensions(form.width.value,form.height.value);}
            catch{return;} // Incomplete entry. Save validates it again.
            Object.assign(stockDraft,rect);
            stockRefresh(true);
        });
    }
    for(const el of $$('#modal [name="stock-hole"]')){
        el.addEventListener('change',()=>stockToggleHole(Number(el.value)));
    }
    stockRefresh(true);
    bindContourView($('#stock-canvas'),'stock',stockToggleHole);
}
document.getElementById('modal').addEventListener('close',()=>{stockDraft=null;});
