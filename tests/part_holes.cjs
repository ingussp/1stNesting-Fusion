const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
const fs=require('node:fs');
const {pathToFileURL}=require('node:url');

(async()=>{
 const circle=(cx,r,n)=>Array.from({length:n},(_,i)=>[cx+r*Math.cos(i*2*Math.PI/n),75+r*Math.sin(i*2*Math.PI/n)]);
 const sample=process.argv[2];
 const part=sample?JSON.parse(fs.readFileSync(sample,'utf8')).parts[0]:{
    id:'ring',name:'Aplis',quantity:1,rotations:'4',grain:'None',kind:'body',
    points:circle(75,75,192),holes:[circle(6.25,2.5,36),circle(75,62.5,176)],selectedHoles:[],
    machiningContours:[circle(6.25,2.5,36),circle(75,62.5,176)]
 };
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try {
    const page=await browser.newPage({viewport:{width:1030,height:840}});
    const errors=[];
    page.on('pageerror',e=>errors.push(e.message));
    await page.addInitScript(p=>{
        window.saved=[];
        window.adsk={fusionSendData(action,raw){
            const {id,data}=JSON.parse(raw);
            let reply={};
            if(action==='ready')reply.state={sessionId:'holes',parts:[p,{...p,id:'blind',name:'Pocket',holes:[]}],
                stock:[],settings:{language:'en'},job:{status:'idle'}};
            if(action==='save'){saved.push(data.state);reply.state=data.state;}
            queueMicrotask(()=>fusionJavaScriptHandler.handle('response',JSON.stringify({id,ok:true,data:reply})));
        }};
    },part);
    await page.goto(pathToFileURL(path.resolve(__dirname,'../1stNesting/ui/index.html')).href);
    const open=()=>page.locator('[data-action="holes"]').click();
    const pathAt=i=>page.locator('[data-part-hole="'+i+'"]');
    const box=i=>page.locator('[name="hole"][value="'+i+'"]');
    const svg=page.locator('#hole-canvas');
    const save=()=>page.locator('#dialog-save').click();
    const tab=name=>page.locator('[data-tab="'+name+'"]').click();
    await tab('nest');
    const spacing=page.locator('[data-setting="spacing"]');
    await spacing.fill('8,5');
    await spacing.press('Tab');
    await tab('stock');
    assert.equal(await page.inputValue('#hole-clearance'),'8.5');
    assert(await page.isDisabled('#hole-clearance'));
    await tab('parts');
    await page.locator('#parts-table .name').first().click();
    await open();
    assert.equal(await page.locator('[data-part-hole]').count(),2);
    assert.equal(await page.locator('[name="hole"]:checked').count(),0);
    assert.equal(await page.locator('#modal .clearance-card').count(),0);
    const initial=await svg.getAttribute('viewBox');
    await pathAt(1).click();
    assert(await box(1).isChecked());
    assert.equal(await pathAt(1).getAttribute('aria-pressed'),'true');
    assert(!await box(0).isChecked());
    if(sample)await page.locator('#modal').screenshot({path:'tests/scratch/aplis-holes.png'});
    await page.locator('[data-part-view="in"]').click();
    assert.notEqual(await svg.getAttribute('viewBox'),initial);
    await page.locator('[data-part-view="fit"]').click();
    assert.equal(await svg.getAttribute('viewBox'),initial);
    const b=await pathAt(1).boundingBox(),x=b.x+b.width/2,y=b.y+b.height/2;
    await page.mouse.move(x,y);await page.mouse.down();await page.mouse.move(x+18,y+14,{steps:4});await page.mouse.up();
    assert(await box(1).isChecked());
    assert.notEqual(await svg.getAttribute('viewBox'),initial);
    await save();
    const saved=await page.evaluate(()=>window.saved.at(-1));
    assert.deepEqual(saved.parts[0].selectedHoles,[1]);
    assert.equal(saved.settings.clearanceMode,'same');
    assert.equal(saved.settings.spacing,8.5);
    assert.equal(await page.inputValue('#hole-clearance'),'8.5');
    assert.deepEqual(saved.parts[0].holes,part.holes);
    assert.equal(await page.locator('#part-preview .marked-hole').count(),1);
    if(sample)fs.writeFileSync('tests/scratch/aplis-marked.json',JSON.stringify(saved));
    await open();
    assert(await box(1).isChecked());
    await pathAt(0).press('Enter');
    assert(await box(0).isChecked());
    await box(1).uncheck();
    assert.equal(await pathAt(1).getAttribute('aria-pressed'),'false');
    await page.locator('.dialog-footer [data-action="close_dialog"]').click();
    assert.deepEqual(await page.evaluate(()=>NestingUI.getState().parts[0].selectedHoles),[1]);
    assert.equal(await page.inputValue('#hole-clearance'),'8.5');
    await tab('nest');
    await page.selectOption('#units','inch');
    await tab('stock');
    await page.selectOption('#clearance-mode','custom');
    await page.locator('#hole-clearance').fill('0.25');
    await page.locator('#hole-clearance').press('Tab');
    await tab('parts');
    await page.setViewportSize({width:460,height:740});
    await open();
    assert(await box(1).isChecked());
    assert(!await box(0).isChecked());
    assert.equal(await page.locator('#modal .clearance-card').count(),0);
    assert(await page.locator('#dialog-body').evaluate(el=>el.scrollWidth<=el.clientWidth));
    await pathAt(1).click();
    await save();
    assert.equal(await page.inputValue('#hole-clearance'),'0.25');
    assert.equal(await page.evaluate(()=>window.saved.at(-1).settings.holeClearance),6.35);
    assert.deepEqual(await page.evaluate(()=>window.saved.at(-1).parts[0].selectedHoles),[]);
    assert.equal(await page.locator('#part-preview .marked-hole').count(),0);
    await page.locator('tr[data-id="blind"] .name').click();
    await open();
    assert.equal(await page.locator('[data-part-hole]').count(),0);
    assert.equal(await page.locator('#dialog-save').isVisible(),false);
    assert.deepEqual(errors,[]);
    console.log('Part holes: selection, zoom, pan, independent stock clearance, mm/in, cancel and narrow layout passed.');
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exit(1);});
