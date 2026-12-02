const fs=require('node:fs'),path=require('node:path');
const {playwright,mount,origin,html}=require('../fpa_dev63/test_ui.cjs');
const out=process.argv[2],engine=process.argv[3]||'webkit';
(async()=>{
fs.mkdirSync(out,{recursive:true});const browser=await playwright[engine].launch({headless:true});const results=[];
try{for(const clock of ['paused','real']){
 const context=await browser.newContext({viewport:{width:1864,height:898},colorScheme:'dark',locale:'en-AU',timezoneId:'Australia/Sydney',serviceWorkers:'block'});
 await context.route('**/*',r=>r.request().url()===origin+'/fpa-fuelcheck-review'?r.fulfill({contentType:'text/html; charset=utf-8',body:html}):r.abort());
 const page=await context.newPage();page.on('pageerror',e=>console.log(e.message));
 if(clock==='paused')await page.clock.install({time:new Date('2026-12-01T09:07:35Z')});
 const root=await mount(page,{map:false});
 for(const mode of ['startup','script-find','pointer-home','pointer-find']){
  if(mode==='script-find')await page.evaluate(()=>panel.showSection('find'));
  if(mode==='pointer-home'){await page.mouse.click(1800,850);await page.evaluate(()=>panel.backSection());}
  if(mode==='pointer-find')await root.getByRole('link',{name:'Find fuel',exact:true}).click();
  if(clock==='paused')await page.clock.runFor(250);else await page.waitForTimeout(350);
  const state=await page.evaluate(()=>{
   const group=panel.section==='home'?panel.overviewButtons.nearest.parentElement:panel.rankButtons.nearest.parentElement;
   const b=group.querySelector('[aria-pressed=true]'),section=panel.section==='home'?panel.overview:panel.pages[panel.section];
   const style=(n,pseudo)=>{const s=getComputedStyle(n,pseudo);return Object.fromEntries(['borderColor','borderWidth','outlineColor','outlineWidth','outlineStyle','backgroundColor','zIndex','transform','width','height','opacity'].map(k=>[k,s[k]]));};
   return {section:panel.section,group:group.className,segment:[group.style.getPropertyValue('--segment-left'),group.style.getPropertyValue('--segment-width')],button:{...style(b),focus:b.matches(':focus'),focusVisible:b.matches(':focus-visible'),hover:b.matches(':hover')},before:style(group,'::before'),sectionStyle:{...style(section),focusVisible:section.matches(':focus-visible')},active:panel.shadowRoot.activeElement?.outerHTML.slice(0,120)};
  });results.push({clock,mode,...state});
  await page.screenshot({path:path.join(out,`${engine}-${clock}-${mode}.png`)});
 }
 await context.close();
}}finally{await browser.close();fs.writeFileSync(path.join(out,engine+'-probe.json'),JSON.stringify(results,null,2));console.log(JSON.stringify(results));}
})().catch(e=>{console.error(e);process.exitCode=1});
