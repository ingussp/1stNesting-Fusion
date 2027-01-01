const {chromium}=require('playwright');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');

(async()=>{
    const browser=await chromium.launch({channel:'chrome',headless:true});
    try{
        const page=await browser.newPage({viewport:{width:1250,height:850}});
        page.setDefaultTimeout(10000);
        const errors=[];
        page.on('pageerror',e=>errors.push(e.message));
        await page.addInitScript(()=>{
            window.calls=[];
            window.adsk={fusionSendData(action,raw){
                const {id,data}=JSON.parse(raw);
                calls.push({action,data});
                let reply={};
                if(action==='ready')reply.state={sessionId:'test',parts:[],stock:[],job:{status:'idle'},settings:{language:'en'}};
                if(action==='engine_info')reply={phase:'idle',binary:{version:'1.06',source:'GitHub',path:'C:/1stNesting/data/engines/github/clinesting.exe'}};
                if(action==='save')reply.state=data.state;
                queueMicrotask(()=>fusionJavaScriptHandler.handle('response',JSON.stringify({id,ok:true,data:reply})));
            }};
        });
        await page.goto(pathToFileURL(path.resolve(__dirname,'../1stNesting/ui/index.html')).href);
        await page.waitForFunction(()=>state.sessionId==='test');
        await page.click('[data-action=settings]');
        const open=()=>page.click('#choose-language');
        const dialog=page.locator('#language-dialog');
        const grid=page.locator('#language-grid');
        const search=page.locator('#language-search');
        const visible=()=>grid.locator('button:visible').evaluateAll(nodes=>nodes.map(b=>b.dataset.language));
        const active=()=>grid.locator('[aria-pressed=true]').getAttribute('data-language');
        const saves=()=>page.evaluate(()=>calls.filter(c=>c.action==='save').map(c=>c.data.state.settings));
        const draft=page.locator('[name=defaultRotations]');
        await draft.fill('8');
        await open();
        assert.equal(await active(),'en');
        assert.equal((await visible()).length,50);
        assert.equal(await search.evaluate(el=>document.activeElement===el),true);
        assert(await grid.evaluate(el=>el.scrollWidth<=el.clientWidth));
        await dialog.screenshot({path:path.resolve(__dirname,'../../Fusion-language-menu.png')});
        for(const [query,code] of [['  LaTvIaN ','lv'],['Latviešu','lv'],['zh-Hans','zh-Hans'],['日本語','ja']]){
            await search.fill(query);
            assert.deepEqual(await visible(),[code]);
        }
        await search.fill('zzz');
        assert.equal((await visible()).length,0);
        await page.click('#language-close');
        assert.deepEqual(await saves(),[]);
        await open();
        assert.equal(await search.inputValue(),'');
        await search.fill('lv');
        await search.press('Enter');
        await dialog.waitFor({state:'hidden'});
        assert.equal(await page.getAttribute('html','lang'),'lv');
        assert.equal(await draft.inputValue(),'8');
        assert.equal((await saves())[0].language,'lv');
        assert.equal((await saves())[0].defaultRotations,'4');
        await page.setViewportSize({width:430,height:740});
        await open();
        assert.equal(await active(),'lv');
        assert.equal(await search.getAttribute('placeholder'),'Meklēt valodas');
        assert(await grid.evaluate(el=>el.scrollWidth<=el.clientWidth && el.scrollHeight>el.clientHeight));
        await grid.locator('[data-language=ar]').click();
        await dialog.waitFor({state:'hidden'});
        assert.equal(await page.getAttribute('html','dir'),'rtl');
        await open();
        assert.equal(await active(),'ar');
        await grid.locator('[data-language=vi]').click();
        await dialog.waitFor({state:'hidden'});
        assert.equal(await page.getAttribute('html','dir'),'ltr');
        await page.click('#dialog-save');
        assert.equal((await saves()).at(-1).defaultRotations,'8');
        assert.equal((await saves()).at(-1).language,'vi');
        assert.deepEqual(errors,[]);
        console.log('Languages: 50 options, filter, close, active language, immediate save, RTL, narrow layout and unsaved form edits passed.');
    }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
