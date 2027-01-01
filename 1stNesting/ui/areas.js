'use strict';
function areaDisplay(area) {
    const mm=state.settings.areaUnit==='mm2';
    const digits=mm?0:3;
    const value=(area||0)/(mm?1:1e6);
    return value.toLocaleString(state.settings.language,{
        minimumFractionDigits:digits,maximumFractionDigits:digits
    })+(mm?' mm²':' m²');
}
function renderAreas(result,sheet,index) {
    const offcut=result.reusableOffcutInfo;
    const detail=offcut?offcut.percentage.toFixed(2)+'%'+(offcut.sheetIndex==null?'':' · '+t('sheet')+' '+(offcut.sheetIndex+1)):t('result_info_single_piece_offcut_unavailable');
    $('#result-area-info').innerHTML=metric(areaDisplay(result.occupiedArea),'occupied_area')+
        metric(areaDisplay(result.netArea)+' · '+Number(result.netUtilisation||0).toFixed(2)+'%','net_area')+
        metric(areaDisplay(result.sheetArea),'sheet_area')+
        `<div class="metric offcut-metric"><strong>${offcut?areaDisplay(offcut.area):'—'}</strong>
        <span>${escapeHTML(t('reusable_offcut'))}</span><small>${escapeHTML(detail)}</small></div>`;
    $('#sheet-area-info').textContent=sheet?t('sheet')+' '+(index+1)+' · '+t('occupied_area')+' '+areaDisplay(sheet.occupiedArea)+' / '+areaDisplay(sheet.materialArea)+' · '+t('net_area')+' '+areaDisplay(sheet.netArea):'';
}
function renderMissing(result) {
    const panel=$('#missing-parts');
    panel.hidden=!result.missing?.length;
    panel.replaceChildren();
    if(panel.hidden)return;
    const label=document.createElement('strong');
    label.textContent=t('unplaced_parts');
    panel.append(label);
    for(const row of result.missing){
        const button=document.createElement('button');
        button.type='button';
        button.dataset.missing=row.owner;
        button.textContent=row.name+' ×'+row.count;
        button.disabled=!state.parts.some(p=>p.id===row.owner);
        button.setAttribute('aria-pressed',String(selected.has(row.owner)));
        button.onclick=e=>{
            selectRow(row.owner,e.ctrlKey||e.metaKey);
            showTab('parts');
            applySelection([...selected],true);
        };
        panel.append(button);
    }
}
function offcutMarkup(result,index) {
    const offcut=result.reusableOffcutInfo;
    if(!offcut||offcut.sheetIndex!==index||!(offcut.area>0)) return '';
    const path=[offcut.points,...offcut.holes||[]].map(r=>'M '+r.map(p=>p.join(',')).join(' L ')+' Z').join(' ');
    return `<path class="reusable-offcut" d="${path}" fill="#00a666" fill-opacity=".25" fill-rule="evenodd" stroke="#008c55" stroke-width="2" vector-effect="non-scaling-stroke"/>`;
}
