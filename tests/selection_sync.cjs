const {chromium}=require('playwright');
const path=require('path');
const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'}),page=await browser.newPage({viewport:{width:1050,height:850}}),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{
  window.selectionRequests=[];
  window.adsk={fusionSendData(action,raw){const request=JSON.parse(raw);window.selectionRequests.push({action,...request.data});
   queueMicrotask(()=>{let data={};if(action==='ready')data={state:{sessionId:'selection-test',parts:['a','b','c'].map((id,i)=>({id,name:'Panel '+id,kind:'body',quantity:id==='a'?2:1,grain:'None',rotations:'4',thickness:i===1?12:18,points:[[0,0],[100,0],[100,60],[0,60]],holes:[],
    ...(id==='a'?{
     machiningContours:[[[5,5],[8,5],[8,8],[5,8]],[[20,10],[80,10],[80,40],[20,40]]],
     displayEdges:[[[10,20],[12,21],[14,20]],[[15,20],[15,30]]]
    }:{})})),stock:[],settings:{language:'en'},job:{status:'idle'}}};
    window.fusionJavaScriptHandler.handle('response',JSON.stringify({id:request.id,ok:true,data}));});
  }};
 });
 await page.goto('file:///'+path.resolve(__dirname,'../1stNesting/ui/index.html').replaceAll('\\','/'));
 await page.waitForFunction(()=>NestingUI.getState().sessionId==='selection-test');
 const checked=()=>page.locator('[data-select]:checked').evaluateAll(elements=>elements.map(e=>e.dataset.select));
 const preview=page.locator('#part-preview');
 const hint=page.locator('[data-t="preview_hint"]');
 const sent=()=>page.evaluate(()=>selectionRequests.filter(r=>r.action==='select_parts'));
 await page.locator('tr[data-id="a"] .name').click();assert.deepEqual(await checked(),['a']);assert.deepEqual((await sent()).at(-1).ids,['a']);
 assert.equal(await hint.isVisible(),false);
 const loops=preview.locator('.face-loops');
 assert.deepEqual(await loops.evaluate(el=>[[6,6],[50,20],[15,12]].map(p=>el.isPointInFill(new DOMPoint(...p)))),[true,true,false]);
 assert.equal(await preview.locator('.projected-edges').getAttribute('d'),'M10,20L12,21L14,20 M15,20L15,30');
 assert.deepEqual(await page.evaluate(()=>NestingUI.serialState().parts[0].holes),[]);
 await page.locator('tr[data-id="b"] .name').click({modifiers:['Control']});assert.deepEqual(await checked(),['a','b']);assert.deepEqual((await sent()).at(-1).ids,['a','b']);
 assert.equal(await page.locator('tr[data-id="b"]').getAttribute('aria-selected'),'true');
 await page.locator('tr[data-id="a"] .name').click({modifiers:['Control']});assert.deepEqual(await checked(),['b']);
 await page.locator('tr[data-id="c"] .name').click();assert.deepEqual(await checked(),['c']);
 assert.equal(await preview.locator('path').count(),0);
 const before=(await sent()).length;
 await page.evaluate(()=>fusionJavaScriptHandler.handle('selection',JSON.stringify({sessionId:'selection-test',ids:['a','b','missing']})));
 assert.deepEqual(await checked(),['a','b']);assert.equal((await sent()).length,before); // Native updates must never echo.
 assert.equal(await page.locator('tr.selected').count(),2);
 assert.equal(await page.locator('#part-preview polygon').count(),1);
 assert.equal(await loops.count(),1);
 await page.evaluate(()=>fusionJavaScriptHandler.handle('selection',JSON.stringify({sessionId:'stale-session',ids:['c']})));
 assert.deepEqual(await checked(),['a','b']);
 await page.locator('[data-select="a"]').uncheck();assert.deepEqual(await checked(),['b']);assert.deepEqual((await sent()).at(-1).ids,['b']);
 await page.locator('input[data-part="c"][data-field="quantity"]').fill('3');
 assert.deepEqual(await checked(),['b']); // Editing fields does not change the selection.
 await page.locator('input[data-part="c"][data-field="quantity"]').press('Tab');
 await page.locator('[data-action="select_all"]').click();assert.deepEqual(await checked(),[]);assert.deepEqual((await sent()).at(-1).ids,[]);
 await page.locator('[data-action="select_all"]').click();assert.deepEqual(await checked(),['a','b','c']);
 await page.evaluate(()=>fusionJavaScriptHandler.handle('selection',JSON.stringify({sessionId:'selection-test',ids:[]})));
 assert.deepEqual(await checked(),[]);assert.equal(await page.locator('tr.selected').count(),0);
 assert.equal(await preview.locator('*').count(),0);
 assert(await hint.isVisible());
 assert.equal(await page.evaluate(()=>selectionRequests.filter(r=>r.action==='save').length),1);
 assert.deepEqual(errors,[]);await browser.close();console.log('Selection sync: row/Ctrl/checkbox, native multi-selection, no echo, stale session, editing and clearing passed.');
})().catch(e=>{console.error(e);process.exit(1);});
