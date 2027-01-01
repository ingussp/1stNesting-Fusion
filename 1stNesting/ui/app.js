'use strict';
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const escapeHTML=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const defaults={units:'mm',areaUnit:'m2',language:'en',margin:5,spacing:6,holeClearance:6,clearanceMode:'same',mode:'first',fillDirection:'narrow-to-wide',timeLimit:0,roundSeconds:30,threads:Math.min(16,navigator.hardwareConcurrency||1),gpuEnabled:false,gpuDevice:-1,defaultRotations:'4',tolerance:0.01,resolution:1,step:1,cacheRejects:true,curveTolerance:0.3,batchSize:65536};
const initialLanguage=new URLSearchParams(location.search).get('lang');if(window.CATALOGS?.[initialLanguage])defaults.language=initialLanguage;
let state={schema:1,parts:[],stock:[],settings:{...defaults},result:null,job:{status:'idle'},capabilities:[],engineVersion:''};
let selected=new Set(),stockSelected=null,dialogSave=null,connected=false,requestId=0,pending=new Map(),tab='parts';
const colors=['#d67a52','#538baf','#7a9d67','#ab82ae','#d3ad4c','#4f9d95'];
function t(key,fallback){return window.CATALOGS?.[state.settings.language]?.[key]??window.CATALOGS?.en?.[key]??fallback??key;}
function tf(key,...values){let index=0;return t(key).replace(/%%|%[-+0-9.]*[sdf]/g,token=>token==='%%'?'%':String(values[index++]??''));}
function translate(root=document){
root.querySelectorAll('[data-action="export_dxf"]').forEach(button=>{
    const inches=state.settings.units==='inch';
    button.textContent=t('dxf.export')+(inches?' (in)':' (mm)');
    button.title=inches?button.textContent+' · 2D CAD':t('dxf.tooltip');
});
root.querySelectorAll('[data-t]').forEach(e=>e.textContent=t(e.dataset.t,e.textContent));for(const [data,attribute] of [['data-t-title','title'],['data-t-aria','aria-label']])root.querySelectorAll('['+data+']').forEach(e=>e.setAttribute(attribute,t(e.getAttribute(data))));document.documentElement.lang=state.settings.language;document.documentElement.dir=['ar','he','fa','ur','ps'].includes(state.settings.language)?'rtl':'ltr';}
function number(value,min=0,max=1e9,integer=false){const n=Number(String(value).trim().replace(',','.'));if(!String(value).trim()||!Number.isFinite(n)||n<min||n>max||(integer&&!Number.isInteger(n)))throw Error(t('invalid_number','Enter a valid number.')+` (${min}…${max})`);return n;}
function mm(n){return number(n)*(state.settings.units==='inch'?25.4:1);}
function display(n){return Number((Number(n)/(state.settings.units==='inch'?25.4:1)).toFixed(5)).toString();}
function notify(message,error=false){$('#notice').hidden=false;$('#notice').textContent=message;$('#notice').classList.toggle('error',error);}
function angles(text){text=String(text).trim();if(/^\d+$/.test(text)){const n=number(text,1,360,true);return Array.from({length:n},(_,i)=>360*i/n);}if(/^\(.*\)$/.test(text)){const step=number(text.slice(1,-1),.1,360);return Array.from({length:Math.ceil(360/step)},(_,i)=>i*step);}if(/^\[.*\]$/.test(text)){let a;try{a=JSON.parse(text);}catch{throw Error(t('rotation_error'));}if(!Array.isArray(a)||!a.length||a.length>360||a.some(x=>typeof x!=='number'||!Number.isFinite(x)))throw Error(t('rotation_error'));return [...new Set([0,...a.map(x=>(x%360+360)%360)])];}throw Error(t('rotation_error','Use 4, (45), or [0,180].'));}
function request(action,data={}){if(!window.adsk?.fusionSendData){return Promise.reject(Error(t('fusion_required','This action requires the Fusion add-in.')));}const id=String(++requestId);return new Promise((resolve,reject)=>{const timeout=setTimeout(()=>{pending.delete(id);reject(Error(t('timeout','Fusion did not respond.')));},action.startsWith('import_')?600000:action.startsWith('bridge_')?180000:30000);pending.set(id,{resolve,reject,timeout});window.adsk.fusionSendData(action,JSON.stringify({id,data}));});}
window.fusionJavaScriptHandler={handle(action,raw){try{const packet=JSON.parse(raw);if(action==='response'){const p=pending.get(packet.id);if(p){clearTimeout(p.timeout);pending.delete(packet.id);packet.ok?p.resolve(packet.data):p.reject(Error(packet.error));}}else if(action==='state'){applyState(packet);}else if(action==='selection'){if(packet.sessionId===state.sessionId){if(packet.ids.length&&tab==='result'&&state.result?.missing?.some(m=>packet.ids.includes(m.owner)))showTab('parts');applySelection(packet.ids,true);}}else if(action==='open_settings'){settings();}return JSON.stringify({ok:true});}catch(e){notify(e.message,true);return JSON.stringify({ok:false});}}};
function applySelection(ids,scroll=false){const owners=matchedOwners();ids=ids.map(id=>owners.get(id)?.id||id);const allowed=new Set(state.parts.map(p=>p.id));selected=new Set(ids.filter(id=>allowed.has(id)));$$('#parts-table tbody tr').forEach(row=>{const active=selected.has(row.dataset.id);row.classList.toggle('selected',active);row.setAttribute('aria-selected',String(active));row.querySelector('[data-select]').checked=active;});$$('[data-missing]').forEach(b=>b.setAttribute('aria-pressed',String(selected.has(b.dataset.missing))));drawPart();if(scroll&&selected.size&&tab==='parts')$$('#parts-table tbody tr').find(row=>selected.has(row.dataset.id))?.scrollIntoView({block:'nearest'});}
function syncSelection(){if(connected)request('select_parts',{sessionId:state.sessionId,ids:[...selected]}).catch(e=>notify(e.message,true));}
function selectRow(id,extend=false){id=matchedOwners().get(id)?.id||id;const ids=extend?new Set(selected):new Set();if(extend&&ids.has(id))ids.delete(id);else ids.add(id);applySelection([...ids]);syncSelection();}
let activeRun=null;

function completionTime(ms){
    if(ms<1000)return '< 00:01';
    const seconds=Math.floor(ms/1000);
    return [Math.floor(seconds/60),seconds%60].map(n=>String(n).padStart(2,'0')).join(':');
}

function updateCompletion(){
    const {sessionId,job,result}=state;
    const dialog=$('#completion');
    // A continuous search can publish many intermediate layouts for one job.
    if(job.status==='running'){
        if(!activeRun||activeRun.id!==job.jobId||activeRun.session!==sessionId){
            activeRun={id:job.jobId,session:sessionId,start:performance.now()};
        }
        if(dialog.open)dialog.close();
        return;
    }
    const run=activeRun;
    activeRun=null;
    if(job.status!=='completed'||!result||!run||run.id!==job.jobId||run.session!==sessionId)return;
    const elapsed=Number.isFinite(result.timingMs)&&result.timingMs>=0
        ?result.timingMs:performance.now()-run.start;
    const partial=Boolean(result.unplaced?.length||result.unplacedCount);
    dialog.classList.toggle('partial',partial);
    $('#completion-title').textContent=partial?t('nesting_completed_partially'):t('nesting_completed');
    $('#completion-time').textContent=completionTime(elapsed);
    dialog.showModal();
}

function applyState(data){
    state={...state,...data,settings:{...defaults,...data.settings}};
    selected=new Set([...selected].filter(id=>state.parts.some(p=>p.id===id)));
    if(!state.stock.some(s=>s.id===stockSelected))stockSelected=state.stock[0]?.id??null;
    render();
    updateCompletion();
}
async function backend(action,data={}){try{const result=await request(action,{state:serialState(),sessionId:state.sessionId,...data});if(result?.state)applyState(result.state);if(result?.message)notify(result.message);return result;}catch(e){notify(e.message,true);throw e;}}
function serialState(){return {schema:1,parts:state.parts,stock:state.stock,settings:state.settings};}
function persist(){updateQuantities();if(connected)backend('save').catch(()=>{});}
function showTab(name){tab=name;$$('[data-page]').forEach(e=>e.hidden=e.dataset.page!==name);$$('[data-tab]').forEach(e=>e.classList.toggle('active',e.dataset.tab===name));}
function metric(value,key){return `<div class="metric"><strong>${escapeHTML(value)}</strong><span>${escapeHTML(t(key))}</span></div>`;}
function thickness(){const clusters=[];for(const p of state.parts){if(!(p.thickness>0))continue;let c=clusters.find(c=>Math.abs(c.depth-p.thickness)<=Math.max(.001,1e-6*Math.max(c.depth,p.thickness)));if(!c){c={depth:p.thickness,ids:new Set()};clusters.push(c);}c.ids.add(p.sourceId||p.id);}clusters.sort((a,b)=>b.ids.size-a.ids.size);const reference=clusters[0]?.depth;return {reference,mismatch:state.parts.filter(p=>p.thickness>0&&Math.abs(p.thickness-reference)>Math.max(.001,1e-6*Math.max(reference,p.thickness))).map(p=>p.id)};}
function render(){const check=thickness();$('#parts-table tbody').innerHTML=state.parts.map((p,i)=>`<tr data-id="${escapeHTML(p.id)}" aria-selected="${selected.has(p.id)}" class="${selected.has(p.id)?'selected ':''}${check.mismatch.includes(p.id)?'mismatch':''}"><td><input type="checkbox" data-select="${escapeHTML(p.id)}" aria-label="${escapeHTML(p.name)}" ${selected.has(p.id)?'checked':''}></td><td>${i+1}</td><td><span class="name">${escapeHTML(p.name)}</span><span class="sub">${escapeHTML(t(p.kind==='body'?'body':p.kind==='offcut'?'offcut':'profile'))} · ${p.points?.length||0} ${escapeHTML(t('vertices'))}</span></td><td><input data-part="${escapeHTML(p.id)}" data-field="quantity" aria-label="${escapeHTML(t('qty'))}" value="${p.quantity}" inputmode="numeric"></td><td><input data-part="${escapeHTML(p.id)}" data-field="rotations" aria-label="${escapeHTML(t('rotations'))}" value="${escapeHTML(p.grain!=='None'?'[0,180]':p.rotations)}" ${p.grain!=='None'?'readonly':''}></td><td><select data-part="${escapeHTML(p.id)}" data-field="grain" aria-label="${escapeHTML(t('grain_direction'))}">${['None','X','Y'].map(g=>`<option value="${g}" ${p.grain===g?'selected':''}>${g==='None'?'—':g}</option>`).join('')}</select></td><td><input type="checkbox" data-part="${escapeHTML(p.id)}" data-field="customAngle" aria-label="${escapeHTML(t('custom_angle'))}" ${p.customAngle?'checked':''}> <span class="hint">${Number(p.angle||0)}°</span></td><td>${p.thickness==null?'—':escapeHTML(display(p.thickness)+' '+state.settings.units)}</td></tr>`).join('');
refreshMatchedRows();
const bottom=$('#parts-bottom-actions');bottom.hidden=state.parts.length<=5;bottom.innerHTML=state.parts.length>5?`<button data-action="select_all" data-t="select_all">${escapeHTML(t('select_all'))}</button><button data-action="remove_parts" data-t="remove_selected">${escapeHTML(t('remove_selected'))}</button>`:'';
$('#parts-empty').hidden=state.parts.length>0;$('#part-count').textContent=state.parts.filter(p=>p.kind!=='match').length;$('#stock-count').textContent=state.stock.reduce((s,p)=>s+p.quantity,0);$('#thickness-warning').hidden=!check.mismatch.length;$('#thickness-warning').textContent=check.mismatch.length?`${t('thickness_warning')} ${display(check.reference)} ${state.settings.units}. ${state.parts.filter(p=>check.mismatch.includes(p.id)).map(p=>`${p.name}: ${display(p.thickness)}`).join('; ')}`:'';
$('#stock-table tbody').innerHTML=state.stock.map(s=>`<tr data-stock="${escapeHTML(s.id)}" class="${stockSelected===s.id?'selected':''}"><td><input type="radio" name="stock" data-stock-select="${escapeHTML(s.id)}" ${stockSelected===s.id?'checked':''} aria-label="${escapeHTML(s.name)}"></td><td>${escapeHTML(s.name)}</td><td>${s.width?display(s.width)+' × '+display(s.height)+' '+state.settings.units:t('contour')}</td><td>${s.quantity}</td><td>${s.grain==='None'?'—':s.grain}</td><td><button data-move="${escapeHTML(s.id)}" aria-label="${escapeHTML(t('move_up'))}">↑</button></td></tr>`).join('');$('#stock-empty').hidden=state.stock.length>0;
const device=$('#gpu-device');
if(state.settings.gpuDevice>=0&&![...device.options].some(o=>o.value===String(state.settings.gpuDevice)))device.add(new Option('GPU '+state.settings.gpuDevice,String(state.settings.gpuDevice)));
$$('[data-setting]').forEach(e=>{const value=state.settings[e.dataset.setting];e.value=e.hasAttribute('data-dimension')?display(value):String(value);});$('#units').value=state.settings.units;
showClearance($('#stock-clearance'),state.settings.clearanceMode,display(state.settings.holeClearance));
$$('[data-setting="timeLimit"],[data-setting="roundSeconds"]').forEach(e=>e.disabled=state.settings.mode==='first');$('#gpu-device').disabled=!state.settings.gpuEnabled;
$('#job-parts').textContent=partCount();
$('#job-stock').textContent=$('#stock-count').textContent;
const busy=['running','cancelling'].includes(state.job.status);document.body.classList.toggle('busy',busy);$('#run').disabled=false;$('#cancel').disabled=!busy||state.job.status==='cancelling';$('#progress').hidden=!busy;$('#job-status').textContent=t(state.job.status==='idle'?'ready':state.job.status);$('#connection').textContent=connected?t('connected'):t('browser_preview');drawPart();renderStockPreview();renderResult();translate();}
function polygonMarkup(points,fill='#e7c0aa',stroke='#b45f39'){return `<polygon points="${(points||[]).map(p=>p.join(',')).join(' ')}" fill="${fill}" fill-opacity=".65" stroke="${stroke}" stroke-width="1.3" vector-effect="non-scaling-stroke"/>`;}
function fitSVG(el,rings){const points=rings.flat();if(!points.length){el.innerHTML='';return;}const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);const minx=Math.min(...xs),miny=Math.min(...ys),w=Math.max(...xs)-minx,h=Math.max(...ys)-miny,pad=Math.max(w,h)*.08||1;el.setAttribute('viewBox',`${minx-pad} ${miny-pad} ${w+2*pad} ${h+2*pad}`);}
function contourPath(lines,closed=true){
    return lines.map(line=>'M'+line.map(([x,y])=>Number(x)+','+Number(y)).join('L')+(closed?'Z':'')).join(' ');
}
function partPreviewMarkup(part,fill,stroke){
    let markup=polygonMarkup(part.points,fill,stroke);
    for(const hole of part.holes||[])markup+=polygonMarkup(hole,'#fafbfc','#87959d');
    // Face loops are closed. Projected BRep edges can be separate open arcs or grooves.
    // These are visual details only, never additional nesting regions.
    if(part.machiningContours?.length){
        markup+=`<path class="face-loops" d="${contourPath(part.machiningContours)}" fill="#fafbfc" fill-rule="evenodd" stroke="#516878" stroke-width="1.2" vector-effect="non-scaling-stroke"/>`;
    }
    if(part.displayEdges?.length){
        markup+=`<path class="projected-edges" d="${contourPath(part.displayEdges,false)}" fill="none" stroke="#435969" stroke-width="1" stroke-opacity=".8" vector-effect="non-scaling-stroke"/>`;
    }
    for(const i of part.selectedHoles||[]){
        markup+=`<path class="marked-hole" d="${contourPath([part.holes[i]])}" fill="#c2eedb" stroke="#008457" stroke-width="1.5" vector-effect="non-scaling-stroke"/>`;
    }
    return markup;
}
function drawPart(){
    const part=state.parts.find(p=>selected.has(p.id)), el=$('#part-preview');
    $('[data-t="preview_hint"]').hidden=!!part;
    if(!part){el.innerHTML='';return;}
    fitSVG(el,[part.points]);
    const ys=part.points.map(p=>p[1]);
    let content;
    if(part.kind==='match'){
        const sources=new Map(state.parts.map(p=>[p.id,p]));
        content=part.members.map((m,i)=>{
            const color=colors[i%colors.length];
            return `<g transform="translate(${Number(m.x)} ${Number(m.y)}) rotate(${Number(m.angle)})">${partPreviewMarkup(sources.get(m.id),color,color)}</g>`;
        }).join('');
    }else content=partPreviewMarkup(part);
    el.innerHTML=`<g transform="translate(0 ${Math.min(...ys)+Math.max(...ys)}) scale(1 -1)">${content}</g>`;
}
function resultPartMarkup(part,color){
    if(!part.holes?.length)return polygonMarkup(part.points,color,color);
    return `<path d="${contourPath([part.points,...part.holes])}" fill-rule="evenodd" fill="${color}" fill-opacity=".65" stroke="${color}" stroke-width="1.3" vector-effect="non-scaling-stroke"/>`;
}
function renderResult(){const r=state.result;$('#result-empty').hidden=!!r;$('#result-content').hidden=!r;if(!r)return;const previous=$('#result-sheet').value;$('#result-sheet').innerHTML=r.sheets.map((s,i)=>`<option value="${i}">${t('sheet')} ${i+1}</option>`).join('');if(previous&&Number(previous)<r.sheets.length)$('#result-sheet').value=previous;const sheet=r.sheets[Number($('#result-sheet').value)||0];const placed=r.sheets.reduce((n,s)=>n+(s.parts?.length||0),0);$('#result-metrics').innerHTML=metric(placed+' / '+(placed+(r.unplaced?.length||0)),'placed')+metric(r.unplaced?.length||0,'unplaced')+metric(r.usedSheets??r.sheets.length,'sheets')+metric(`${Number(r.utilisation||0).toFixed(1)}%`,'utilisation')+metric(Number(r.waste||0).toFixed(2)+'%','waste');
renderAreas(r,sheet,Number($('#result-sheet').value)||0);
renderMissing(r);
$('#result-sheet').hidden=!sheet;
$('#result-preview').toggleAttribute('hidden',!sheet);
if(!sheet){$('#result-preview').replaceChildren();$('#result-legend').replaceChildren();return;}
const rings=[sheet.points,...(sheet.parts||[]).map(p=>p.points)].filter(Boolean);fitSVG($('#result-preview'),rings);const ys=rings.flat().map(p=>p[1]);$('#result-preview').innerHTML=`<g transform="translate(0 ${Math.min(...ys)+Math.max(...ys)}) scale(1 -1)">${polygonMarkup(sheet.points,'#f5f3e9','#8a938f')}${(sheet.holes||[]).map(h=>polygonMarkup(h,'#fff','#888')).join('')}${(sheet.parts||[]).map((p,i)=>resultPartMarkup(p,colors[i%colors.length])).join('')}${offcutMarkup(r,Number($('#result-sheet').value)||0)}</g>`;$('#result-legend').innerHTML=(sheet.parts||[]).map((p,i)=>`<div class="legend"><span class="swatch" style="background:${colors[i%colors.length]}"></span><span class="legend-name">${escapeHTML(p.name||p.source)}</span><span class="hint" dir="ltr">${escapeHTML(p.angle??p.rotation??0)}°</span></div>`).join('');}
function field(name,label,value,extra=''){return `<label><span data-t="${escapeHTML(label)}">${escapeHTML(t(label))}</span><input name="${name}" value="${escapeHTML(value)}" ${extra}></label>`;}
function selectField(name,label,items,value){return `<label><span data-t="${escapeHTML(label)}">${escapeHTML(t(label))}</span><select name="${name}">${items.map(([v,l])=>`<option value="${escapeHTML(v)}" ${String(v)===String(value)?'selected':''}>${escapeHTML(l)}</option>`).join('')}</select></label>`;}
async function discoverGPUs(){
    const dialog=$('#modal'), sessionId=state.sessionId;
    modal('show_gpus','<progress style="width:100%" aria-label="GPU"></progress>',null);
    let token,closed=false;
    const cancel=()=>{
        closed=true;
        if(token)request('gpu_cancel',{sessionId,token}).catch(()=>{});
    };
    dialog.addEventListener('close',cancel,{once:true});
    try{
        let status=await request('gpus',{sessionId});
        token=status.token;
        while(status.phase==='running'){
            if(closed||!dialog.open||sessionId!==state.sessionId){cancel();return;}
            await new Promise(resolve=>setTimeout(resolve,200));
            if(closed)return;
            status=await request('gpu_status',{sessionId,token});
        }
        if(closed||!dialog.open||sessionId!==state.sessionId||status.phase==='cancelled')return;
        if(status.phase!=='completed')throw Error(t('show_gpus')+' · '+t(status.phase));
        const device=$('#gpu-device');
        device.replaceChildren(new Option(t('automatic'),'-1'));
        for(const [id,title] of status.devices)device.add(new Option(title,String(id)));
        if(!status.devices.some(([id])=>id===state.settings.gpuDevice)&&state.settings.gpuDevice!==-1){
            state.settings.gpuDevice=-1;
            persist();
        }
        device.value=String(state.settings.gpuDevice);
        const info=$('#gpu-info');
        info.removeAttribute('data-t');
        info.textContent=status.devices.map(d=>d[1]).join(' · ')||t('no_gpu');
    }catch(error){
        if(!closed){cancel();dialog.close();throw error;}
    }finally{
        dialog.removeEventListener('close',cancel);
        if(dialog.open&&dialog.querySelector('#dialog-body progress')&&!closed)dialog.close();
    }
}
function modal(title,html,onSave,saveLabel='save'){$('#modal').classList.remove('stock-modal','match-modal','bridge-modal','angle-modal');$('#dialog-save').disabled=false;dialogSave=onSave;$('#dialog-title').textContent=t(title);$('#dialog-body').innerHTML=html;$('#dialog-error').hidden=true;$('#dialog-save').hidden=!onSave;$('#dialog-save').textContent=t(saveLabel);$('#dialog-save').dataset.t=saveLabel;$('#modal').showModal();translate($('#modal'));}
function requireParts(min=1){const parts=state.parts.filter(p=>selected.has(p.id));if(parts.length<min)throw Error(t('select_parts')+` (${min}+)`);return parts;}
function settings(){
    const current=state.settings;
    modal('settings',`<div class="form-grid settings-fields">
        ${field('defaultRotations','default_rotations',current.defaultRotations)}
        ${field('tolerance','contour_tolerance',current.tolerance)}
        ${field('resolution','bitmap_resolution',current.resolution)}
        ${field('step','search_step',current.step)}
        ${field('curveTolerance','contact_simplification',current.curveTolerance)}
        ${field('batchSize','batch_size',current.batchSize)}
        ${selectField('cacheRejects','cache_rejects',[[true,t('on')],[false,t('off')]],current.cacheRejects)}
        ${selectField('areaUnit','sheet_area',[['m2','m²'],['mm2','mm²']],current.areaUnit)}
        <div class="language-field">
            <span id="language-label" data-t="settings.language"></span>
            <button type="button" id="choose-language" aria-haspopup="dialog" aria-controls="language-dialog"
                    aria-labelledby="language-label language-name"><bdi id="language-name"></bdi></button>
        </div>
    </div>${engineCard()}`,f=>{
        const patch={
            defaultRotations:f.get('defaultRotations'),
            tolerance:number(f.get('tolerance'),.000001,1000),
            resolution:number(f.get('resolution'),.000001,1e6),
            step:number(f.get('step'),1,100000,true),
            curveTolerance:number(f.get('curveTolerance'),0,1e6),
            batchSize:number(f.get('batchSize'),256,262144,true),
            areaUnit:f.get('areaUnit'),
            cacheRejects:f.get('cacheRejects')==='true'
        };
        angles(patch.defaultRotations);
        Object.assign(state.settings,patch);
        persist();
        render();
    });
    bindEngineCard();
    bindLanguageChooser();
}
const actions={
settings,add_stock:()=>editStock(),edit_stock:()=>editStock(true),close_dialog:()=>$('#modal').close(),
select_all:()=>{applySelection(selected.size?[]:activeRows().map(p=>p.id));syncSelection();},clear_selection:()=>{applySelection([]);syncSelection();},
remove_parts:()=>{const owners=matchedOwners();state.parts=state.parts.filter(p=>!selected.has(owners.get(p.id)?.id||p.id));selected.clear();persist();render();},remove_stock:()=>{if(!stockSelected)throw Error(t('select_stock'));state.stock=state.stock.filter(s=>s.id!==stockSelected);stockSelected=null;persist();render();},
add_selected:()=>backend('add_selected'),import_dxf:()=>backend('import_dxf'),import_svg:()=>backend('import_svg'),import_stock:async()=>{const before=new Set(state.stock.map(s=>s.id));await backend('import_stock');const added=state.stock.find(s=>!before.has(s.id));if(added){stockSelected=added.id;render();showTab('stock');}},
rotate:()=>{const p=requireParts();return backend('rotate',{ids:p.map(p=>p.id),axis:$('#rotate-axis').value,angle:Number($('#rotate-angle').value)});},
grain:()=>{requireParts().forEach(p=>p.grain=$('#bulk-grain').value);persist();render();},
angle:editGrainAngle,
holes:markPartHoles,
matching:openMatch,
bridges:openBridges,
run:async()=>{const missing=[];if(!state.parts.some(p=>p.quantity>0))missing.push(t('no_parts'));if(!state.stock.length)missing.push(t('no_stock'));if(missing.length){modal('error',"<div class=\"warning\" role=\"alert\">"+missing.map(message=>'<p>'+escapeHTML(message)+'</p>').join('')+'</div>',null);return;}if(['running','cancelling'].includes(state.job.status)){notify(t('a_nesting_process_is_already_running'),true);return;}const mismatch=thickness();if(mismatch.mismatch.length){modal('thickness',`<div class="warning">${escapeHTML($('#thickness-warning').textContent)}</div><p>${escapeHTML(tf('thickness_continue',display(mismatch.reference)+' '+state.settings.units))}</p>`,async()=>{await backend('run');showTab('result');},'run_nesting');return;}await backend('run');showTab('result');},
cancel:()=>backend('cancel'),gpus:discoverGPUs,
show_result:()=>backend('show_result'),export_svg:()=>backend('export_svg'),export_dxf:()=>backend('export_dxf'),
diagnostics:()=>modal('diagnostics',`<pre>${escapeHTML(JSON.stringify({connected,sourceCommit:'15a6db78b8b4dde7c0b91b452f86771e070d5c6b',engine:state.engineInfo||state.engineVersion,capabilities:state.capabilities,parts:state.parts.length,stock:state.stock.length,job:state.job},null,2))}</pre><button type="button" data-action="save_diagnostics">${t('save_diagnostics')}</button>`,null),save_diagnostics:()=>backend('diagnostics')
};
document.addEventListener('click',async e=>{const button=e.target.closest('button');const partRow=e.target.closest('#parts-table tr[data-id]');if(partRow&&!e.target.closest('input,select,button,a')){selectRow(partRow.dataset.id,e.ctrlKey||e.metaKey);return;}const row=e.target.closest('[data-stock]');if(row&&!button&&e.target.tagName!=='INPUT'){selectStock(row.dataset.stock);return;}if(button?.dataset.tab){showTab(button.dataset.tab);return;}if(button?.dataset.move){const i=state.stock.findIndex(s=>s.id===button.dataset.move);if(i>0)[state.stock[i-1],state.stock[i]]=[state.stock[i],state.stock[i-1]];persist();render();return;}if(button?.dataset.action){try{await actions[button.dataset.action]?.();}catch(error){notify(error.message,true);}}});
document.addEventListener('dblclick',e=>{if(e.target.closest('[data-stock]')&&!e.target.closest('button')){stockSelected=e.target.closest('[data-stock]').dataset.stock;editStock(true);}});
document.addEventListener('change',e=>{const el=e.target;try{if(el.dataset.select){el.checked?selected.add(el.dataset.select):selected.delete(el.dataset.select);applySelection([...selected]);syncSelection();return;}if(el.dataset.stockSelect){selectStock(el.dataset.stockSelect);return;}if(el.dataset.part){const p=state.parts.find(p=>p.id===el.dataset.part),key=el.dataset.field;let value=el.type==='checkbox'?el.checked:el.value;if(key==='quantity')value=number(value,0,100000,true);if(key==='rotations')angles(value);p[key]=value;persist();render();return;}if(el.id==='units'){state.settings.units=el.value;persist();render();return;}if(el.id==='clearance-mode'){state.settings.clearanceMode=el.value;persist();render();return;}if(el.id==='result-sheet'){renderResult();return;}if(el.dataset.setting){const key=el.dataset.setting;let value=el.value;if(['mode','fillDirection'].includes(key)){}else if(key==='gpuEnabled')value=value==='true';else value=el.hasAttribute('data-dimension')?number(mm(value),0,1e7):number(value,key==='gpuDevice'?-1:0);state.settings[key]=value;el.classList.remove('invalid');persist();render();}}catch(error){el.classList.add('invalid');notify(error.message,true);}});
$('#modal-form').addEventListener('submit',async e=>{e.preventDefault();if(!dialogSave||$('#dialog-save').disabled)return;
const button=$('#dialog-save');
button.disabled=true;
try{await dialogSave(new FormData(e.target));$('#modal').close();}
catch(error){$('#dialog-error').textContent=error.message;$('#dialog-error').hidden=false;}
finally{button.disabled=false;}});
$('#threads').innerHTML=Array.from({length:Math.min(16,navigator.hardwareConcurrency||1)},(_,i)=>`<option>${i+1}</option>`).join('');
render();
async function connect(){if(!window.adsk?.fusionSendData){$('#connection').textContent=t('browser_preview');return;}try{const response=await request('ready');connected=true;applyState(response.state);notify(response.message||t('loaded'));if(new URLSearchParams(location.search).has('settings'))settings();}catch(e){notify(e.message,true);}}
connect();setInterval(()=>{if(connected&&['running','cancelling'].includes(state.job.status)&&!pending.size)backend('poll').catch(()=>{});},700);
window.NestingUI={getState:()=>structuredClone(state),applyState,angles,number,serialState};
let connectAttempts=0;const bootTimer=setInterval(()=>{if(connected||++connectAttempts>20){clearInterval(bootTimer);return;}if(window.adsk?.fusionSendData&&!pending.size)connect();},500);
