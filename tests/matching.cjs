const {chromium}=require('playwright');
const path=require('node:path');
const assert=require('node:assert/strict');
const {pathToFileURL}=require('node:url');
(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 try {
    const page=await browser.newPage({viewport:{width:980,height:790}});
    const errors=[];
    page.setDefaultTimeout(4000);
    page.on('pageerror',e=>errors.push(e.message));
    await page.goto(pathToFileURL(path.resolve(__dirname,'../1stNesting/ui/index.html')).href);
    const click=selector=>page.locator(selector).first().click();
    const action=name=>click('[data-action="'+name+'"]');
    const parts=()=>page.evaluate(()=>NestingUI.getState().parts);
    const open=()=>action('matching');
    const save=()=>click('#dialog-save');
    const canvas=page.locator('#group-canvas');
    const set=async(selector,n)=>{
        const input=page.locator(selector);
        await input.fill(String(n));
        await input.press('Tab');
    };
    await page.evaluate(()=>{
        const s=NestingUI.getState();
        s.settings.language='lv';
        s.parts=['a','b','c','d'].map((id,i)=>({
          name:'Panel <'+id+'>',id,quantity:i===1?2:1,rotations:'4',grain:'None',
          points:[[0,0],[120,0],[120,80],[0,80]],holes:[[[10,10],[14,10],[14,15],[10,15]]],
          selectedHoles:[0],displayEdges:[[[40,10],[42,10],[42,14]]]
        }));
        NestingUI.applyState(s);
    });
    await click('[data-select="a"]');
    await open();
    assert(!await canvas.isVisible());
    await click('[data-select="b"]');
    await open();
    assert(!await canvas.isVisible());
    await set('[data-part="b"][data-field="quantity"]',1);
    await open();
    assert.equal(await canvas.locator('.outline').count(),2);
    assert.match(await canvas.locator('.machining').first().getAttribute('d'),/40,10/);
    const initial=await canvas.getAttribute('viewBox');
    await click('#match-in');
    assert.notEqual(await canvas.getAttribute('viewBox'),initial);
    await click('#match-fit');
    assert.equal(await canvas.getAttribute('viewBox'),initial);
    const box=await canvas.boundingBox();
    await page.mouse.move(box.x+50,box.y+50);
    await page.mouse.down({button:'middle'});
    await page.mouse.move(box.x+85,box.y+50);
    await page.mouse.up({button:'middle'});
    assert.notEqual(await canvas.getAttribute('viewBox'),initial);
    await click('#match-fit');
    const piece=i=>canvas.locator('[data-piece="'+i+'"]');
    const a=await piece(0).boundingBox(), b=await piece(1).boundingBox();
    await page.mouse.move(b.x+b.width/2,b.y+b.height/2);
    await page.mouse.down();
    await page.mouse.move(a.x+a.width/2,a.y+a.height/2,{steps:10});
    await page.mouse.up();
    assert((await piece(1).getAttribute('transform')).includes('translate(0 86)'));
    const before=await piece(1).getAttribute('transform');
    await click('#match-rotate');
    assert.equal(await piece(1).getAttribute('transform'),before);
    assert(await page.locator('#match-message.invalid').isVisible());
    await save();
    const group=(await parts()).at(-1);
    assert.equal(group.kind,'match');
    assert.equal(group.holes.length,2);
    assert.equal(await page.locator('tr.match-member [data-select]:disabled').count(),2);
    await set('tr.match-row [data-field="quantity"]',2);
    assert.deepEqual((await parts()).map(p=>p.quantity),[2,2,1,1,2]);
    await set('tr.match-row [data-field="quantity"]',1);
    await page.selectOption('tr.match-row [data-field="grain"]','Y');
    assert.equal(await page.inputValue('tr.match-row [data-field="rotations"]'),'[0,180]');
    await click('tr.match-member .name');
    await open();
    assert(await canvas.isVisible());
    assert((await piece(0).getAttribute('transform')).includes('rotate(-90)'));
    await action('close_dialog');
    assert.deepEqual((await parts()).at(-1).members,group.members);
    await click('[data-select="c"]');
    await open();
    await click('[data-member="2"]');
    await click('#match-rotate');
    await save();
    const extended=(await parts()).at(-1);
    assert.equal(extended.members.length,3);
    assert.equal(extended.members[2].angle,0); // clockwise in the Y-aligned view
    const details=page.locator('#part-preview .projected-edges');
    assert.equal(await details.count(),3);
    const positions=await details.evaluateAll(paths=>paths.map(p=>{
        const start=p.getPointAtLength(0).matrixTransform(p.parentNode.transform.baseVal.consolidate().matrix);
        return [start.x,start.y];
    }));
    for(const [i,m] of extended.members.entries()){
        const a=m.angle*Math.PI/180;
        assert(Math.abs(positions[i][0]-(m.x+40*Math.cos(a)-10*Math.sin(a)))<1e-4);
        assert(Math.abs(positions[i][1]-(m.y+40*Math.sin(a)+10*Math.cos(a)))<1e-4);
    }
    assert.equal(extended.id,group.id);
    assert.equal(extended.grain,'Y');
    await open();
    await click('#match-remove');
    assert.equal((await parts()).length,4);
    assert.equal(await page.locator('[data-select]:disabled').count(),0);
    for(const id of ['a','b','c','d']){
        await click('[data-select="'+id+'"]');
        if(id==='b'||id==='d'){await open();await save();await action('select_all');}
    }
    await action('select_all');
    assert.equal(await page.locator('[data-select]:checked').count(),2);
    await open();
    assert(!await canvas.isVisible());
    await action('remove_parts');
    assert.equal((await parts()).length,0);
    assert.deepEqual(errors,[]);
    const checks=await page.evaluate(()=>{
        const {move,clear,envelope,map}=MatchGeometry;
        const square=[[0,0],[20,0],[20,20],[0,20]];
        const at=(x,y,angle=0)=>map(square,{x,y,angle});
        const r=at(30,0);
        const area=p=>Math.abs(p.reduce((a,[x,y],i)=>{const [u,v]=p[(i+1)%p.length];return a+x*v-y*u;},0))/2;
        const failures=[];
        function check(name,value){if(!value) failures.push(name);}
        for(const a of [square,square.slice().reverse()]) for(const b of [r,r.slice().reverse()]){
            check('tunnel',move(a,[b],[80,0],2)[0]===8);
            check('slide',move(a,[b],[20,6],2)[1]===6);
            check('touching',move(at(10,0),[b],[0,12],0)[1]===12);
        }
        check('zero gap',clear(square,at(20,0),0)&&!clear(square,at(19,0),0));
        check('contained',!clear(square,[[2,2],[4,2],[3,4]],0));
        check('concave',area(envelope([square,at(25,10)]))===850);
        check('corner',area(envelope([square,at(20,20)]))>=800);
        for(let angle=1;angle<90;angle+=3) {
            for(const rings of [[square,at(40,5,angle)],[square,r].map(p=>map(p,{angle,x:0,y:0}))]){
                try{check('skew '+angle,area(envelope(rings))>=799.99);}
                catch(e){failures.push('union '+angle);}
            }
        }
        return failures;
    });
    assert.deepEqual(checks,[]);
    console.log('Matching editor, spacing, group lifecycle, rigid rotations and envelopes passed.');
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
