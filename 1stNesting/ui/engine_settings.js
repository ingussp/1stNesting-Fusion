'use strict';

function engineCard(){
    return `<div id="engine-card" class="card">
        <h2>CLI-nesting <span id="engine-version"></span></h2>
        <div class="hint" id="engine-path" dir="ltr"></div>
        <div class="toolbar">
            <span data-t="engine.check_updates"></span>
            <button type="button" data-engine-source="github">GitHub</button>
        </div>
        <div class="engine-response" hidden>
            <span role="status" aria-live="polite"></span>
            <div class="toolbar" hidden>
                <button type="button" class="accent" data-engine-confirm data-t="common.yes"></button>
                <button type="button" data-engine-dismiss data-t="common.no"></button>
            </div>
        </div>
    </div>`;
}

function bindEngineCard(){
    const card=$('#engine-card'),message=card.querySelector('[role="status"]');
    const response=message.parentElement, choices=response.querySelector('.toolbar');
    const button=card.querySelector('[data-engine-source]');
    const active=()=>card.isConnected && $('#modal').open;
    const send=(action,data={})=>request(action,{sessionId:state.sessionId,...data});
    function show(info){
        const source={bundle:'1stNesting',manual:'clinesting.exe',pip:'pip',GitHub:'GitHub'}[info?.source];
        card.querySelector('#engine-version').textContent=info?[info.version,source].filter(Boolean).join(' · '):'—';
        card.querySelector('#engine-path').textContent=info?.path||'';
    }
    function status(text,error=false){
        response.hidden=!text;
        message.textContent=text;
        message.classList.toggle('engine-error',error);
    }
    async function update(action,data){
        button.disabled=true;
        choices.hidden=true;
        status('');
        try{
            let result=await send(action,data);
            while(active() && ['checking','installing'].includes(result.phase)){
                status(result.phase==='checking'?t('engine.checking'):tf('engine.downloading',result.version));
                await new Promise(resolve=>setTimeout(resolve,350));
                if(!active())return;
                result=await send('engine_status');
            }
            if(!active())return;
            if(result.phase==='error')throw Error(result.error);
            if(result.phase==='offer'){
                const {version,token}=result;
                status(tf('engine.download_offer',version,'GitHub'));
                choices.hidden=false;
                card.querySelector('[data-engine-confirm]').onclick=()=>update('engine_update',{source:'github',token});
                return;
            }
            if(result.phase==='installed')status(tf('engine.installed',result.version));
            if(result.phase==='current')status(tf('engine.current','GitHub '+result.version));
            const info=result.phase==='idle'?result:await send('engine_info');
            if(!active() || info.phase!=='idle')return;
            state.engineInfo=info.binary;
            state.engineVersion=info.binary?.version||'';
            show(info.binary);
            if(!info.binary)status(tf('nesting_cli_executable_was_not_found_expected_location_s',info.manualPath),true);
        }catch(error){
            if(active())status(tf('engine.error',error.message),true);
        }finally{
            button.disabled=false;
        }
    }
    show(state.engineInfo);
    button.onclick=()=>update('engine_update',{source:'github'});
    card.querySelector('[data-engine-dismiss]').onclick=()=>{choices.hidden=true;status('');};
    if(connected)update('engine_info');
    else button.disabled=true;
}
