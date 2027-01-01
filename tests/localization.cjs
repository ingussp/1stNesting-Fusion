const {chromium}=require('playwright');
const path=require('path');
const fs=require('fs');
const vm=require('vm');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'../1stNesting/ui');
const context={window:{}};vm.runInNewContext(fs.readFileSync(path.join(root,'catalogs.js'),'utf8'),context);
const {CATALOGS:catalogs,LANGUAGES:languages}=context.window;
const js=['app.js','language_settings.js','engine_settings.js','contour_editor.js','grain_angle.js','stock_editor.js','match.js','match_geometry.js','areas.js','bridge_geometry.js','bridges.js'].map(file=>fs.readFileSync(path.join(root,file),'utf8')).join('\n'),html=fs.readFileSync(path.join(root,'index.html'),'utf8');
const keys=new Set([...html.matchAll(/data-t(?:-aria|-title)?="([^"]+)"/g)].map(m=>m[1]));
for(const regex of [/\btf?\('([^']+)'/g,/(?:field|selectField)\('[^']+','([^']+)'/g,/modal\('([^']+)'/g])for(const m of js.matchAll(regex))keys.add(m[1]);
Object.keys(catalogs.en).filter(k=>k.startsWith('bridge.')).forEach(k=>keys.add(k));
for(const language of languages)assert.match(catalogs[language.code].hardware,/CPU\/GPU/);
for(const language of languages)for(const key of keys)assert(catalogs[language.code][key],`${language.code}: missing ${key}`);
assert.equal(languages.length,50);
assert.equal(catalogs.ru.parts,'Детали');
assert.equal(catalogs.ru['bridge.parts'],'Детали');

(async()=>{
 const browser=await chromium.launch({headless:true,channel:'chrome'});
 const page=await browser.newPage({viewport:{width:1200,height:1100}});
 const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto('file:///'+path.join(root,'index.html').replaceAll('\\','/')+'?lang=de');
 assert.equal(await page.locator('html').getAttribute('lang'),'de');
 const reports=[];
 for(const language of languages){
  reports.push(await page.evaluate(code=>{
   const catalog=window.CATALOGS[code],missing=[];
   // Fail if any runtime control silently falls back to English.
   const original=window.CATALOGS;
   window.CATALOGS=new Proxy(original,{get(target,lang){const messages=target[lang];if(!messages)return messages;return new Proxy(messages,{get(source,key){if(typeof key==='string'&&!(key in source))missing.push(`${lang}.${key}`);return source[key];}});}});
   const state=NestingUI.getState();state.settings.language=code;
   const part=id=>({id,name:id,quantity:1,rotations:'4',grain:'X',customAngle:true,thickness:18,points:[[0,0],[20,0],[20,10],[0,10]],holes:[[[2,2],[4,2],[4,4],[2,4]]]});
   state.parts=[part('Part A'),part('Part B')];state.stock=[{id:'stock',name:'Stock',kind:'offcut',quantity:1,width:100,height:100,grain:'X',points:[[0,0],[100,0],[100,100],[0,100]],holes:[[[20,20],[40,20],[40,40],[20,40]]],selectedHoles:[]}];
   state.result={placed:1,unplaced:[],utilisation:2,sheets:[{points:[[0,0],[100,0],[100,100],[0,100]],parts:[{name:'Part A',points:[[0,0],[20,0],[20,10],[0,10]]}]}]};
   for(const [units,symbol] of [['inch','in'],['mm','mm']]){
    state.settings.units=units;
    NestingUI.applyState(state);
    const buttons=[...document.querySelectorAll('[data-action="export_dxf"]')];
    if(buttons.length!==2||buttons.some(b=>b.textContent!==catalog['dxf.export']+' ('+symbol+')'||
      (units==='inch'? !b.title.includes('(in)'):b.title!==catalog['dxf.tooltip'])))
      throw new Error(code+' DXF unit labels '+units);
   }
   for(const tab of ['parts','stock','nest','result']){
    document.querySelector(`[data-tab="${tab}"]`).click();
    const actions=[...document.querySelectorAll('footer button')].filter(b=>b.getClientRects().length).map(b=>b.dataset.action);
    if(actions.join(',')!=='cancel,run')throw new Error(code+' '+tab+' footer: '+actions.join(','));
   }
   const open=action=>document.querySelector(`[data-action="${action}"]`).click();
   const close=()=>document.querySelector('#modal').close();
   open('settings');
   document.querySelector('#choose-language').click();
   const chooser=document.querySelector('#language-dialog');
   if(chooser.querySelectorAll('button[data-language]:enabled').length!==50||
      chooser.querySelector('[aria-pressed=true]')?.dataset.language!==code||
      chooser.querySelector('input').placeholder!==catalog['settings.search'])missing.push('language chooser');
   chooser.close();
   close();
   for(const action of ['diagnostics','bridges']){open(action);close();}
   document.querySelector('[data-tab="stock"]').click();open('add_stock');close();
   open('edit_stock');close();
   document.querySelector('[data-tab="parts"]').click();
   document.querySelector('[data-select="Part A"]').click();
   for(const action of ['holes','angle']){open(action);close();}
   document.querySelector('[data-select="Part B"]').click();open('matching');close();
   const mismatch=[...document.querySelectorAll('[data-t],[data-t-title],[data-t-aria]')].flatMap(el=>{
    const result=[];
    for(const [data,attribute] of [['data-t',null],['data-t-title','title'],['data-t-aria','aria-label']])if(el.hasAttribute(data)){
     const key=el.getAttribute(data),actual=attribute?el.getAttribute(attribute):el.textContent;
     if(actual!==catalog[key])result.push({key,actual,expected:catalog[key]});
    }return result;
   });
   window.CATALOGS=original;
   return {code,missing,mismatch,dir:document.documentElement.dir};
  },language.code));
  const report=reports.at(-1);assert.deepEqual(report.missing,[],`${language.code}: English fallback`);assert.deepEqual(report.mismatch,[],`${language.code}: untranslated DOM`);
 }
 assert.deepEqual(errors,[]);
 fs.writeFileSync(path.join(__dirname,'LOCALIZATION_RESULTS.json'),JSON.stringify({languages:languages.length,staticKeys:keys.size,reports},null,2));
 await browser.close();console.log(`Localization: ${languages.length} languages, ${keys.size} static keys, four tabs and nine dialogs per language passed.`);
})().catch(e=>{console.error(e);process.exit(1);});
