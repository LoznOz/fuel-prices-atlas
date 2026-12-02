/* Exercise the capture helper against real FPA focus and selection styles. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {playwright,profiles,mount,tag,origin}=require('../fpa_dev63/test_ui.cjs');
const {captureHtml,restingCapture,scenario}=require('./capture_state.cjs');
(async()=>{const engine=process.argv[3]||'webkit',out=process.argv[2],results=[];fs.mkdirSync(out,{recursive:true});
 const browser=await playwright[engine].launch({headless:true});
 try{for(const profile of profiles){
 const context=await browser.newContext({viewport:{width:profile.name==='desktop'?1864:profile.width,height:profile.name==='desktop'?898:profile.height},locale:'en-AU',timezoneId:'Australia/Sydney',colorScheme:'dark',deviceScaleFactor:1,serviceWorkers:'block'});
 await context.route('**/*',r=>r.request().url()===origin+'/fpa-fuelcheck-review'?r.fulfill({contentType:'text/html; charset=utf-8',body:captureHtml(tag)}):r.abort());
 const page=await context.newPage();await page.clock.setFixedTime(new Date('2026-12-01T09:07:35Z'));await mount(page,{scenario,map:false});
 const startup=await restingCapture(page);assert.equal(startup.rootFontSize,'14px');assert.deepEqual(startup.focusVisible,[]);
 assert.equal(await page.evaluate(()=>getComputedStyle(panel.brandHeading).fontSize),profile.name==='desktop'?'21px':profile.name==='ipad'?'21px':'16.1px');
 await page.keyboard.press('Tab');await page.evaluate(()=>panel.showSection('find'));
 const diagnostic=await page.evaluate(()=>({focus:panel.pages.find.matches(':focus-visible'),outline:getComputedStyle(panel.pages.find).outlineStyle,width:getComputedStyle(panel.pages.find).outlineWidth}));
 assert(diagnostic.focus);assert.equal(diagnostic.outline,'solid');assert.equal(diagnostic.width,'3px');
 await page.screenshot({path:path.join(out,engine+'-'+profile.name+'-diagnostic-keyboard.png')});
 const rest=await restingCapture(page);assert.deepEqual(rest.focusVisible,[]);assert.equal(rest.sectionStyle.outlineStyle,'none');
 const nearest=rest.groups.flatMap(g=>g.buttons).find(b=>b.label==='Nearest');assert.equal(nearest.style.backgroundColor,'rgba(0, 0, 0, 0)');
 // The shipped selection outline is still present; no visual defect is concealed.
 assert(rest.groups.some(g=>g.before.borderWidth==='2px'||g.buttons.some(b=>b.pressed==='true'&&b.style.borderWidth==='2px'&&!b.style.borderColor.includes('0, 0, 0, 0'))));
 await page.keyboard.press('Tab');await page.evaluate(()=>panel.rankButtons.nearest.focus());
 assert(await page.evaluate(()=>panel.rankButtons.nearest.matches(':focus-visible')));
 const focused=await page.evaluate(()=>getComputedStyle(panel.rankButtons.nearest).outlineStyle);assert.equal(focused,'solid');
 await restingCapture(page);results.push({profile:profile.name,startup,keyboard:diagnostic,rest});await context.close();
 }}finally{await browser.close();fs.writeFileSync(path.join(out,engine+'-capture-conditions.json'),JSON.stringify(results,null,2));console.log('PASS',engine,results.length,'profiles: resting frames, real keyboard outlines, HA root typography');}
})().catch(e=>{console.error(e);process.exitCode=1});
