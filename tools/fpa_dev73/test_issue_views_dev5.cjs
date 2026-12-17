/* Representative rendered Issues views, using isolated synthetic HA. */
const fs=require('node:fs'),path=require('node:path');
const {playwright,mount,origin,component,tag}=require('../fpa_dev63/test_ui.cjs');
const {captureHtml}=require('../visual_review/capture_state.cjs');
const out=process.argv[2];fs.mkdirSync(out,{recursive:true});
(async()=>{const browser=await playwright.webkit.launch({headless:true});try{
 for(const [name,width,height] of [['phone',390,844],['tablet',768,1024],['desktop',1440,900]]){
  const ctx=await browser.newContext({viewport:{width,height},serviceWorkers:'block',locale:'en-AU'});
  await ctx.route('**/*',r=>{const u=new URL(r.request().url());
   if(u.origin===origin&&u.pathname==='/fpa-fuelcheck-review')return r.fulfill({contentType:'text/html',body:captureHtml(tag,'dark')});
   if(u.origin===origin&&u.pathname.endsWith('.png'))return r.fulfill({path:path.join(component,'brand/icon@2x.png')});
   return r.abort();});
  const page=await ctx.newPage();await mount(page);
  await page.evaluate(async()=>{window.issueFixture={issues:[{id:'QLD:retry_limit_reached',provider:'QLD',title:'Automatic recovery stopped',severity:'error',manual_recovery_available:true,cause:'Automatic attempts have stopped.',impact:'Saved prices expired.',remedy:'Review the recovery options.',target:'update_management'}],preferences:{notifications:true,reminder_minutes:0}};await panel.openIssues();});
  await page.screenshot({path:path.join(out,'issues-'+name+'.png'),fullPage:true});await ctx.close();
 }
 console.log('Rendered three synthetic Issues views');
}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
