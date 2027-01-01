'use strict';

// Keep the settings form mounted while the chooser is open so changing the
// language never commits or clears edits to the other engine parameters.
function bindLanguageChooser(){
    const dialog=$('#language-dialog'), grid=$('#language-grid'), search=$('#language-search');
    const languages=[...window.LANGUAGES].sort((a,b)=>a.english.localeCompare(b.english,'en'));
    const fold=text=>text.normalize('NFC').toLowerCase().trim();
    const entries=languages.map(language=>{
        const {code,english,native}=language;
        const button=document.createElement('button');
        button.type='button';
        button.dataset.language=code;
        button.setAttribute('aria-label',english+' ('+native+')');
        button.disabled=!window.CATALOGS[code];
        if(button.disabled)button.title=t('settings.unavailable');
        const name=document.createElement('span'), tag=document.createElement('small'), local=document.createElement('bdi');
        name.lang='en';
        name.textContent=english;
        tag.textContent=code;
        local.lang=code;
        local.textContent=native;
        button.append(name,tag,local);
        return {code,button,index:fold([code,english,native].join(' '))};
    });
    grid.replaceChildren(...entries.map(entry=>entry.button));

    function sync(){
        const current=languages.find(l=>l.code===state.settings.language);
        $('#language-name').textContent=current?current.native+' ('+current.code+')':state.settings.language;
        for(const entry of entries)entry.button.setAttribute('aria-pressed',String(entry.code===current?.code));
        search.placeholder=t('settings.search');
        $('#dialog-title').textContent=t('settings');
        const options=$('[name="cacheRejects"]').options;
        options[0].textContent=t('on');
        options[1].textContent=t('off');
    }

    function filter(){
        const query=fold(search.value);
        let count=0;
        for(const entry of entries){
            entry.button.hidden=!entry.index.includes(query);
            if(!entry.button.hidden)count++;
        }
        $('#language-count').textContent=count+' / '+entries.length;
        // Fill alphabetically down each column as in the FreeCAD menu.
        const columns=Math.max(1,Math.min(7,Math.floor((grid.clientWidth-32)/166)));
        const rows=Math.max(1,Math.ceil(count/columns));
        grid.style.gridTemplateColumns='repeat('+columns+',minmax(0,1fr))';
        grid.style.gridTemplateRows='repeat('+rows+',auto)';
        grid.scrollTop=0;
    }

    async function choose(code){
        if(code===state.settings.language){dialog.close();return;}
        const previous=state.settings.language;
        state.settings.language=code;
        // Keep the new language independent of the settings Save button.
        try{
            if(connected)await backend('save');
            render();
            sync();
            dialog.close();
        }catch(error){
            state.settings.language=previous;
            render();
            $('#dialog-error').textContent=tf('settings.load_failed',error.message);
            $('#dialog-error').hidden=false;
            dialog.close();
        }
    }

    sync();
    const observer=new ResizeObserver(filter);
    $('#choose-language').onclick=()=>{
        search.value='';
        dialog.showModal();
        filter();
        observer.observe(dialog);
        search.focus();
    };
    dialog.onclose=()=>observer.disconnect();
    $('#language-close').onclick=()=>dialog.close();
    search.oninput=filter;
    search.onkeydown=event=>{
        if(event.key!=='Enter'||event.isComposing)return;
        event.preventDefault();
        const matches=entries.filter(entry=>!entry.button.hidden&&!entry.button.disabled);
        const exact=matches.find(entry=>fold(entry.code)===fold(search.value));
        if(exact||matches.length===1)(exact||matches[0]).button.click();
    };
    grid.onclick=async event=>{
        const button=event.target.closest('button[data-language]');
        if(!button||dialog.hasAttribute('aria-busy'))return;
        dialog.setAttribute('aria-busy','true');
        try{await choose(button.dataset.language);}
        finally{dialog.removeAttribute('aria-busy');}
    };
}
