const {chromium}=require('playwright');
const path=require('node:path');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');

(async()=>{
    const browser=await chromium.launch({channel:'chrome',headless:true});
    try{
        const page=await browser.newPage({viewport:{width:1080,height:850}});
        const errors=[];
        page.on('pageerror',error=>errors.push(error.message));
        await page.goto(pathToFileURL(path.resolve(__dirname,'../1stNesting/ui/index.html')).href+'?lang=lv');
        await page.click('[data-tab=result]');
        const popup=page.locator('#completion');
        const legend=page.locator('#result-legend');
        const names=['Jumts','Kreisais sāns','Plaukts','Durvis','Grīda','Labais sāns','Augšējā aizmugurējā riba','Plaukts','Panelis'];
        const parts=names.map((name,i)=>{
            const x=i%3*100,y=Math.floor(i/3)*40;
            return {name,rotation:i%4*90,points:[[x,y],[x+90,y],[x+90,y+35],[x,y+35]]};
        });
        const sheet={points:[[0,0],[300,0],[300,120],[0,120]],parts};
        const result={timingMs:125790,sheets:[sheet,{...sheet,parts:[{...parts[0],name:'Panelis <A>'}]}],unplaced:[]};
        const update=(status,jobId='one',layout=result)=>page.evaluate(
            ({status,jobId,layout})=>NestingUI.applyState({...NestingUI.getState(),sessionId:'session',job:{jobId,status},result:layout}),
            {status,jobId,layout});
        await update('completed','old');
        assert.equal(await popup.isVisible(),false);
        await update('running','one',null);
        await update('running');
        assert.equal(await popup.isVisible(),false);
        await update('completed');
        assert.equal(await popup.isVisible(),true);
        assert.equal(await page.textContent('#completion-title'),'Izvietošana pabeigta');
        assert.equal(await page.textContent('#completion-time'),'02:05');
        await popup.screenshot({path:path.resolve(__dirname,'../../Fusion-completion.png')});
        await popup.locator('button').click();
        await update('completed');
        assert.equal(await popup.isVisible(),false);
        assert.deepEqual(await legend.locator('.legend-name').allTextContents(),names);
        await legend.screenshot({path:path.resolve(__dirname,'../../Fusion-result-legend.png')});
        for(const width of [1080,430]){
            await page.setViewportSize({width,height:800});
            const cells=await legend.locator('.legend').evaluateAll(nodes=>nodes.map(el=>el.getBoundingClientRect().toJSON()));
            assert.equal(new Set(cells.map(cell=>cell.x)).size,4);
            assert.equal(new Set(cells.slice(0,4).map(cell=>cell.y)).size,1);
            assert(cells[4].y>cells[0].y);
            assert(await legend.evaluate(el=>el.scrollWidth<=el.clientWidth));
        }
        await page.selectOption('#result-sheet','1');
        assert.deepEqual(await legend.locator('.legend-name').allTextContents(),['Panelis <A>']);
        assert.equal(await popup.isVisible(),false);
        for(const status of ['cancelled','failed']){
            await update('running',status);
            await update(status,status);
            assert.equal(await popup.isVisible(),false);
        }
        await update('running','two');
        await update('completed','two',{...result,timingMs:230,unplaced:[{source:'part'}]});
        assert.equal(await page.textContent('#completion-title'),'Izvietošana pabeigta daļēji');
        assert.equal(await page.textContent('#completion-time'),'< 00:01');
        await page.keyboard.press('Escape');
        await update('running','three');
        await update('completed','three',{...result,timingMs:3601000});
        assert.equal(await page.textContent('#completion-time'),'60:01');
        await popup.locator('button').click();
        await update('running','four');
        await update('completed','four',{...result,timingMs:null});
        assert.match(await page.textContent('#completion-time'),/^(< )?\d+:\d\d$/);
        assert.deepEqual(errors,[]);
        console.log('Completion: timing, partial, repeated, failed and cancelled jobs, four columns and sheet changes passed.');
    }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
