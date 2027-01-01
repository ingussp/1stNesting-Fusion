const {chromium}=require('playwright');
const path=require('path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'}),page=await browser.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.runRequests=[];window.adsk={fusionSendData(action,raw){const r=JSON.parse(raw);runRequests.push(action);queueMicrotask(()=>fusionJavaScriptHandler.handle('response',JSON.stringify({id:r.id,ok:true,data:action==='ready'?{state:{sessionId:'run-test',parts:[],stock:[],settings:{language:'en'},job:{status:'idle'}}}:{}})));}};});
 await page.goto('file:///'+path.resolve(__dirname,'../1stNesting/ui/index.html').replaceAll('\\','/'));
 await page.waitForFunction(()=>NestingUI.getState().sessionId==='run-test');
 const configure=async(parts,stock,job='idle')=>page.evaluate(({parts,stock,job})=>{const s=NestingUI.getState();s.parts=parts;s.stock=stock;s.job={status:job};NestingUI.applyState(s);},{parts,stock,job});
 const part=(id,thickness=18,quantity=1,grain='None')=>({id,name:id,kind:'body',quantity,thickness,grain,rotations:'4',points:[[0,0],[30,0],[30,20],[0,20]],holes:[]});
 const stock={id:'s',name:'Sheet',quantity:1,grain:'None',points:[[0,0],[300,0],[300,200],[0,200]],holes:[]};
 for(const [parts,sheets,expected] of [[[],[],['part','sheet']],[[],[stock],['part']],[[part('p')],[],['sheet']],[[part('p',18,0)],[stock],['part']]]){
  await configure(parts,sheets);assert.equal(await page.locator('#run').isEnabled(),true);await page.locator('#run').click();
  assert.equal(await page.locator('#modal').isVisible(),true);
  const text=await page.locator('#dialog-body').textContent();for(const word of expected)assert(text.includes(word));
  assert.equal(await page.locator('#dialog-save').isVisible(),false);await page.locator('[data-action="close_dialog"]').first().click();
 }
 assert.equal(await page.evaluate(()=>runRequests.filter(a=>a==='run').length),0);
 await configure([part('thick'),part('thin',12)],[stock]);await page.locator('#run').click();
 assert((await page.locator('#dialog-body').textContent()).includes('Different part thicknesses'));
 assert.equal(await page.evaluate(()=>runRequests.filter(a=>a==='run').length),0);await page.locator('#dialog-save').click();
 assert.equal(await page.evaluate(()=>runRequests.filter(a=>a==='run').length),1);
 await configure([part('p')],[stock],'running');assert.equal(await page.locator('#run').isEnabled(),true);await page.locator('#run').click();
 assert.equal(await page.locator('#notice').getAttribute('class'),'error');assert.equal(await page.evaluate(()=>runRequests.filter(a=>a==='run').length),1);
 await configure([part('p',18,1,'Y')],[stock]);await page.locator('[data-tab="parts"]').click();
 const rotations=page.locator('[data-field="rotations"]');assert.equal(await rotations.inputValue(),'[0,180]');assert.equal(await rotations.getAttribute('readonly'),'');
 await page.locator('[data-field="grain"]').selectOption('None');assert.equal(await rotations.inputValue(),'4');
 await configure([part('p')],[stock]);await page.locator('#run').click();assert.equal(await page.evaluate(()=>runRequests.filter(a=>a==='run').length),2);
 assert.deepEqual(errors,[]);await browser.close();console.log('Run validation: enabled button, missing/zero parts, missing sheets, thickness confirmation, busy guard and grain angles passed.');
})().catch(e=>{console.error(e);process.exit(1);});
