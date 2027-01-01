const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try {
  const page=await browser.newPage({viewport:{width:830,height:760}});
  const errors=[];
  page.on('pageerror',err=>errors.push(err.message));
  await page.addInitScript(()=>{
   window.calls=[];
   window.adsk={fusionSendData(action,raw){
    const req=JSON.parse(raw);
    calls.push({action,data:req.data});
    let data={};
    const points=[[0,0],[20,0],[20,20],[0,20]];
    const part={id:'a',kind:'body',points,name:'A & B',holes:[],quantity:2,rotations:'4',grain:'None'};
    if(action==='ready')data={state:{sessionId:'test',parts:[part],stock:[],job:{status:'idle'},
      settings:{language:'en',gpuEnabled:true,gpuDevice:2},
      result:{missing:[{owner:'a',name:part.name,count:2}],sheets:[],unplaced:[{},{}],usedSheets:0}}};
    if(action==='gpus')data={phase:'running',token:'abc'};
    if(action==='gpu_status')data=!calls.some(c=>c.action==='gpu_cancel')?{phase:'running',token:'abc'}:{phase:'completed',token:'abc',devices:[[2,'GPU & test']]};
    queueMicrotask(()=>fusionJavaScriptHandler.handle('response',JSON.stringify({id:req.id,ok:true,data})));
   }};
  });
  await page.goto('file:///'+path.resolve(__dirname,'../1stNesting/ui/index.html').replaceAll('\\','/'));
  await page.waitForFunction(()=>state.sessionId==='test');
  assert.equal(await page.evaluate(()=>areaDisplay(2500000)),'2.500 m²');
  assert.equal(await page.evaluate(()=>areaDisplay(1234500)),'1.235 m²');
  await page.click('[data-action=settings]');
  const unit=page.locator('[name=areaUnit]');
  assert.equal(await unit.inputValue(),'m2');
  await unit.selectOption('mm2');
  await page.click('#dialog-save');
  assert.equal(await page.evaluate(()=>calls.filter(c=>c.action==='save').at(-1).data.state.settings.areaUnit),'mm2');
  assert.equal(await page.evaluate(()=>areaDisplay(1234.5)),'1,235 mm²');
  const direction=page.locator('[data-setting=fillDirection]');
  await page.evaluate(()=>showTab(document.querySelector('[data-setting=fillDirection]').closest('[data-page]').dataset.page));
  assert.equal(await direction.inputValue(),'narrow-to-wide');
  await direction.selectOption('wide-to-narrow');
  assert.equal(await page.evaluate(()=>calls.filter(c=>c.action==='save').at(-1).data.state.settings.fillDirection),'wide-to-narrow');
  assert.equal(await page.locator('#gpu-device').inputValue(),'2');
  await page.click('[data-action=gpus]');
  await page.locator('#dialog-body progress').waitFor();
  await page.keyboard.press('Escape');
  await page.waitForFunction(()=>calls.some(c=>c.action==='gpu_cancel'&&c.data.token==='abc'));
  await page.click('[data-action=gpus]');
  await page.waitForFunction(()=>document.querySelector('#gpu-info').textContent==='GPU & test');
  assert.equal(await page.locator('#gpu-device').inputValue(),'2');
  await page.click('[data-tab=result]');
  assert.equal(await page.locator('#result-preview').isVisible(),false);
  assert.equal(await page.locator('[data-missing]').textContent(),'A & B ×2');
  await page.click('[data-missing]');
  assert.ok(await page.locator('[data-select=a]').isChecked());
  assert.deepEqual(await page.evaluate(()=>calls.filter(c=>c.action==='select_parts').at(-1).data.ids),['a']);
  await page.click('[data-tab=result]');
  await page.evaluate(()=>fusionJavaScriptHandler.handle('selection',JSON.stringify({sessionId:'test',ids:['a']})));
  assert.equal(await page.evaluate(()=>tab),'parts');
  assert.deepEqual(errors,[]);
  console.log('Integration UI passed: direction, GPU polling/cancel, saved device, empty and partial results, linked selection.');
 }finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
