'use strict';
let bridgeWidth=1;
let openingBridges=false;
async function openBridges(){
    if(openingBridges) return;
    openingBridges=true;
    try{await showBridgeEditor();}
    catch(error){
        if(!$('#modal').open) modal('bridge.title','<div class="warning" role="alert">'+escapeHTML(error.message)+'</div>',null);
        else throw error;
    }finally{openingBridges=false;}
}
async function showBridgeEditor(){
    const useResult=tab==='result'&&!!state.result;
    const packet=connected?await request('bridge_open',{sessionId:state.sessionId,useResult}):{layout:state.result};
    if(!packet.layout) throw Error(t('bridge.no_result'));
    const layout=packet.layout;
    const {parts,make,snap}=BridgeGeometry.layout(layout);
    const showDimension=(n,digits=6)=>String(Number((n/(state.settings.units==='inch'?25.4:1)).toFixed(digits)));
    const format=v=>showDimension(v)+' '+state.settings.units;
    const label=key=>escapeHTML(t(`bridge.${key}`));
    const option=(s,i)=>`<option value="${i}">${label('sheet')} ${i+1}</option>`;
    const command=(name,key,value=label(key))=>`<button id="bridge-${name}" type="button" aria-label="${label(key)}" title="${label(key)}">${value}</button>`;
    const bridges=(layout.bridges||[]).map(b=>({...make(b.first,b.second,b.width_mm),id:b.id}));
    const hadBridges=bridges.length>0;
    let nextId=bridges.reduce((n,b)=>Math.max(n,b.id+1),1);
    let sheet=useResult?Number($('#result-sheet').value)||0:0;
    if(!layout.sheets[sheet]) sheet=0;
    const chosen=new Set();
    let first=null, drag=null, anchor=null, saving=false;
    const initialWidth=layout.width_mm||bridgeWidth;
    const value=showDimension(initialWidth,state.settings.units==='inch'?7:4);
    async function save(){
        if(!connected) throw Error(t('fusion_required'));
        const width=readWidth();
        if(saving||(!hadBridges&&!bridges.length)) return;
        saving=true;
        const buttons=$$('#modal button, #modal input, #modal select');
        const prior=buttons.map(b=>b.disabled);
        buttons.forEach(b=>b.disabled=true);
        const guard=e=>e.preventDefault();
        $('#modal').addEventListener('cancel',guard);
        try {
            await request('bridge_create',{sessionId:state.sessionId,token:packet.token,width_mm:width,
                bridges:bridges.map(({id,first,second,width_mm})=>({id,first,second,width_mm}))});
            packet.token=null;
            bridgeWidth=width;
        } finally {
            saving=false;
            $('#modal').removeEventListener('cancel',guard);
            buttons.forEach((b,i)=>b.disabled=prior[i]);
        }
    }
    modal('bridge.title',`
      <p class="hint" id="bridge-hint">${label('hint')}</p>
      <div class="toolbar bridge-tools">
        <select id="bridge-sheet" aria-label="${label('sheet')}">${layout.sheets.map(option).join('')}</select>
        <label>${label('width')} <input id="bridge-width" inputmode="decimal" value="${value}"> ${state.settings.units}</label>
        ${command('cancel','cancel_point')}
        <span class="spacer"></span>
        ${command('out','zoom_out','−')}${command('in','zoom_in','+')}${command('fit','fit')}
      </div>
      <div class="bridge-work">
        <svg id="bridge-canvas" tabindex="0" aria-describedby="bridge-hint"></svg>
        <div class="bridge-side">
          <div class="toolbar"><strong>${label('list')} <span id="bridge-total"></span></strong>
             <span class="spacer"></span>${command('delete','delete')}</div>
          <div class="bridge-list" tabindex="0">
            <table aria-label="${label('list')}" id="bridge-table">
              <thead><tr>${['number','parts','width','length'].map(k=>'<th>'+label(k)+'</th>').join('')}</tr></thead>
              <tbody></tbody>
            </table>
          </div>
        </div>
      </div>
      <div role="status" id="bridge-status"></div>`,save,'common.ok');
    $('#modal').classList.add('bridge-modal');
    $('#modal').addEventListener('close',()=>{
        if(connected&&packet.token) request('bridge_cancel',{sessionId:state.sessionId,token:packet.token}).catch(()=>{});
    },{once:true});
    const svg=$('#bridge-canvas'), width=$('#bridge-width'), list=$('.bridge-list');
    const sheetSelect=$('#bridge-sheet');
    const path=(r,closed=true)=>'M'+r.map(([x,y])=>Number(x)+','+Number(y)).join('L')+(closed?'Z':'');
    const surface=p=>[p.points,...p.holes||[]].map(r=>path(r)).join(' ');
    function status(message,error=false){
        $('#bridge-status').textContent=message;
        $('#bridge-status').classList.toggle('invalid',error);
    }
    function readWidth(){
        if(width.value===value) return initialWidth;
        const n=Number(width.value.trim().replace(',','.'))*(state.settings.units==='inch'?25.4:1);
        if(!Number.isFinite(n)||n<.001||n>1000000) throw Error(t('bridge.width_invalid'));
        return n;
    }
    function controls(){
        $('#bridge-delete').disabled=!chosen.size;
        $('#bridge-cancel').disabled=!first;
        let invalid=false;
        try{readWidth();}catch{invalid=true;}
        width.classList.toggle('invalid',invalid);
        $('#dialog-save').disabled=invalid||(!hadBridges&&!bridges.length);
    }
    function clear(){
        first=null;
        $('#bridge-hover').replaceChildren();
        $('#bridge-marker').replaceChildren();
        status(t('bridge.choose_first'));
        controls();
    }
    function view(box){
        svg.setAttribute('viewBox',box.join(' '));
        if(first) marker();
    }
    function fit(){
        const [[x,,xx],[y,,yy]]=MatchGeometry.bounds(layout.sheets[sheet].points);
        const pad=Math.max(xx-x,yy-y)*.04;
        view([x-pad,-yy-pad,xx-x+2*pad,yy-y+2*pad]);
    }
    function zoom(factor,centre){
        const {x,y,width:w,height:h}=svg.viewBox.baseVal;
        const [cx,cy]=centre||[x+w/2,y+h/2];
        if(w*factor>.001&&w*factor<1e8) view([cx+(x-cx)*factor,cy+(y-cy)*factor,w*factor,h*factor]);
        $('#bridge-hover').replaceChildren();
    }
    function scene(){
        sheetSelect.value=String(sheet);
        svg.innerHTML=`<g transform="scale(1 -1)" fill-rule="evenodd">
            <path class="bridge-stock" d="${surface(layout.sheets[sheet])}"/>
            ${parts.map((p,i)=>p.sheet!==sheet?'':`<g style="--colour:${colors[i%colors.length]}" data-bridge-part="${i}">
              <title>${escapeHTML(p.name)}</title><path class="bridge-part" d="${surface(p)}"/>
              <path class="bridge-detail" d="${(p.displayEdges||[]).map(r=>path(r,false)).join(' ')}"/></g>`).join('')}
            <g id="bridge-strips"></g><g id="bridge-hover"></g><g id="bridge-marker"></g></g>`;
        clear();
        fit();
    }
    function redraw(){
        const selected=b=>chosen.has(b.id)?'selected':'';
        $('#bridge-strips').innerHTML=bridges.filter(b=>b.sheet===sheet).map(b=>
            `<path data-strip="${b.id}" class="bridge-strip ${selected(b)}" d="${path(b.outer)}"><title>${escapeHTML(tf('bridge.item',b.id))}</title></path>`).join('');
        $('#bridge-total').textContent=bridges.length;
        $('#bridge-table tbody').innerHTML=bridges.map(b=>`<tr data-bridge="${b.id}" aria-selected="${chosen.has(b.id)}" class="${selected(b)}">
            <td>${b.id}</td><td>${escapeHTML(parts[b.first.part].name)} → ${escapeHTML(parts[b.second.part].name)}
            <small>${label('sheet')} ${b.sheet+1}</small></td>
            <td>${format(b.width_mm)}</td><td>${format(b.length_mm)}</td></tr>`).join('');
        controls();
    }
    function point(e,m=svg.getScreenCTM().inverse()){
        const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(m);
        return [p.x,p.y];
    }
    function hit(e){
        const [x,y]=point(e);
        return snap(sheet,[x,-y],9/svg.getScreenCTM().a);
    }
    function marker(){
        $('#bridge-marker').innerHTML=`<circle cx="${first.point[0]}" cy="${first.point[1]}" r="${4/svg.getScreenCTM().a}"/>`;
    }
    function choose(e){
        try {
            const end=hit(e);
            if(!end) throw Error(t('bridge.edge_required'));
            if(!first){
                first=end; marker(); controls(); status(t('bridge.choose_second'));
            }else{
                const b=make(first,end,readWidth(),bridges);
                bridges.push({...b,id:nextId++});
                clear(); redraw(); status(t('bridge.added'));
                list.scrollTop=list.scrollHeight;
            }
        } catch(error){status(error.message,true);}
    }
    function hover(e){
        const el=$('#bridge-hover');
        el.replaceChildren();
        if(!first) return;
        const end=hit(e);
        if(!end) return;
        try{
            const b=make(first,end,readWidth(),bridges);
            el.innerHTML=`<path class="bridge-strip candidate" d="${path(b.outer)}"/>`;
        } catch{
            el.innerHTML=`<path class="bridge-rejected" d="${path([first.point,end.point],false)}"/>`;
        }
    }
    svg.oncontextmenu=e=>{e.preventDefault();if(!saving)clear();};
    svg.onpointerdown=e=>{
        if(saving||e.button>1) return;
        e.preventDefault();
        const {x,y,width,height}=svg.viewBox.baseVal;
        const matrix=svg.getScreenCTM().inverse();
        drag={id:e.pointerId,button:e.button,from:point(e,matrix),px:e.clientX,py:e.clientY,matrix,box:[x,y,width,height]};
        svg.setPointerCapture(e.pointerId);
    };
    svg.onpointermove=e=>{
        if(saving) return;
        if(!drag) return hover(e);
        if(Math.hypot(e.clientX-drag.px,e.clientY-drag.py)>4) drag.moved=true;
        if(!drag.moved) return;
        $('#bridge-hover').replaceChildren();
        const p=point(e,drag.matrix), [x,y,w,h]=drag.box;
        view([x-p[0]+drag.from[0],y-p[1]+drag.from[1],w,h]);
    };
    svg.onpointerup=e=>{
        if(drag?.id!==e.pointerId) return;
        if(!drag.moved&&!drag.button&&!saving) choose(e);
        drag=null;
    };
    svg.onpointercancel=svg.onlostpointercapture=()=>{drag=null;};
    svg.onpointerleave=()=>$('#bridge-hover').replaceChildren();
    svg.onwheel=e=>{e.preventDefault(); zoom(e.deltaY<0?.8:1.25,point(e));};
    sheetSelect.onchange=()=>{sheet=Number(sheetSelect.value);chosen.clear();scene();redraw();};
    width.onkeydown=e=>{
        if(e.key!=='ArrowUp'&&e.key!=='ArrowDown') return;
        e.preventDefault();
        const step=state.settings.units==='inch'?.254:.1;
        let old;
        try{old=readWidth();}catch{old=initialWidth;}
        width.value=showDimension(Math.min(1e6,Math.max(.001,old+(e.key==='ArrowUp'?step:-step))),7);
        width.oninput();
    };
    width.oninput=()=>{
        controls();
        $('#bridge-hover').replaceChildren();
        if(width.classList.contains('invalid')) status(t('bridge.width_invalid'),true);
        else status(t(first?'bridge.choose_second':'bridge.choose_first'));
    };
    $('#bridge-cancel').onclick=clear;
    $('#bridge-in').onclick=()=>zoom(.8);
    $('#bridge-out').onclick=()=>zoom(1.25);
    $('#bridge-fit').onclick=fit;
    list.onclick=e=>{
        const row=e.target.closest('tr[data-bridge]');
        if(!row||saving) return;
        const id=Number(row.dataset.bridge), index=bridges.findIndex(b=>b.id===id);
        if(!e.ctrlKey&&!e.metaKey) chosen.clear();
        if(e.shiftKey&&anchor!==null){
            bridges.slice(Math.min(index,anchor),Math.max(index,anchor)+1).forEach(b=>chosen.add(b.id));
        }else{
            if(chosen.has(id)) chosen.delete(id); else chosen.add(id);
            anchor=index;
        }
        if(sheet!==bridges[index].sheet){sheet=bridges[index].sheet;scene();}
        clear();redraw();list.focus({preventScroll:true});
    };
    function remove(){
        if(saving||!chosen.size) return;
        for(let i=bridges.length-1;i>=0;i--) if(chosen.has(bridges[i].id)) bridges.splice(i,1);
        chosen.clear();anchor=null;clear();redraw();
    }
    list.onkeydown=e=>{if(e.key==='Delete'){e.preventDefault();remove();}};
    $('#bridge-delete').onclick=remove;
    scene();redraw();
}