const assert=require('node:assert/strict');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const {chromium}=require('playwright');

(async()=>{
    const browser=await chromium.launch({channel:'chrome',headless:true});
    try{
        const page=await browser.newPage({viewport:{width:1030,height:840}});
        page.setDefaultTimeout(5000);
        const errors=[];
        page.on('pageerror',e=>errors.push(e.message));
        await page.addInitScript(()=>{
            window.calls=[];
            window.binary={version:'1.04',source:'bundle',path:'C:/1stNesting/clinesting/windows-x86_64/clinesting.exe'};
            window.adsk={fusionSendData(action,raw){
                const {id,data}=JSON.parse(raw);
                calls.push({action,data});
                let reply={};
                if(action==='ready')reply.state={sessionId:'engines',settings:{language:'en'},parts:[],stock:[],job:{status:'idle'}};
                if(action==='engine_info')reply={phase:'idle',binary:window.binary};
                if(action==='engine_update'){
                    window.source=data.source;
                    window.installing=!!data.token;
                    reply={phase:installing?'installing':'checking',version:'1.06'};
                }
                if(action==='engine_status'){
                    if(window.fail)reply={phase:'error',error:'Offline'};
                    else if(installing){
                        window.binary={version:'1.06',source:'GitHub',path:'C:/1stNesting/data/engines/github/clinesting.exe'};
                        reply={phase:'installed',version:'1.06'};
                    }else if(binary.source==='GitHub')reply={phase:'current',source,version:'1.06'};
                    else reply={phase:'offer',source,version:'1.06',token:'confirm-'+source};
                }
                queueMicrotask(()=>fusionJavaScriptHandler.handle('response',JSON.stringify({id,ok:true,data:reply})));
            }};
        });
        await page.goto(pathToFileURL(path.resolve(__dirname,'../1stNesting/ui/index.html')).href);
        await page.locator('[data-action="settings"]').click();
        const actions=()=>page.evaluate(()=>calls.filter(c=>c.action==='engine_update').map(c=>c.data));
        const msg=page.locator('.engine-response [role="status"]');
        const click=source=>page.locator('[data-engine-source="'+source+'"]').click();
        await page.locator('#engine-version').filter({hasText:'1.04'}).waitFor();
        assert.deepEqual(await actions(),[]);
        assert.deepEqual(await page.locator('[data-engine-source]').allTextContents(),['GitHub']);
        await click('github');
        await page.locator('[data-engine-dismiss]').click();
        assert.deepEqual(await actions(),[{source:'github',sessionId:'engines'}]);
        await click('github');
        await msg.filter({hasText:'1.06'}).waitFor();
        assert.match(await msg.innerText(),/GitHub/);
        await page.locator('[data-engine-confirm]').click();
        await page.locator('#engine-version').filter({hasText:'1.06 · GitHub'}).waitFor();
        assert.match(await page.locator('#engine-path').innerText(),/engines\/github/);
        assert.deepEqual((await actions()).at(-1),{sessionId:'engines',source:'github',token:'confirm-github'});
        await click('github');
        await msg.filter({hasText:'up to date'}).waitFor();
        await page.evaluate(()=>window.fail=true);
        await click('github');
        await msg.filter({hasText:'Offline'}).waitFor();
        assert.equal(await page.locator('[data-engine-confirm]').isVisible(),false);
        assert.equal(await page.evaluate(()=>calls.some(c=>c.action==='save')),false);
        assert.deepEqual(errors,[]);
        console.log('Engine settings passed: local discovery, consent, update, recheck, offline.');
    }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
