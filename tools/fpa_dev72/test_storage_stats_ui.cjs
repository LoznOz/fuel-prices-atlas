/* Synthetic, offline and screenshot-free storage summary journey. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {playwright,profiles,origin,html,component,mount}=require('../fpa_dev63/test_ui.cjs');
const engine=process.argv[2]||'chromium';
(async()=>{
 const browser=await playwright[engine].launch({headless:true});
 try{for(const profile of profiles){
  const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},serviceWorkers:'block'});
  try{
   const external=[];await context.route('**/*',route=>{
    if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
    if(route.request().url()===origin+'/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand','icon.png'),contentType:'image/png'});
    external.push(route.request().url());return route.abort();
   });
   const page=await context.newPage(),root=await mount(page);
   await page.evaluate(()=>{
    window.storageCalls=0;const original=panel._hass.callApi.bind(panel._hass);
    panel._hass.callApi=async(method,endpoint,payload)=>{
     if(endpoint.endsWith('/request_safety')&&payload.operation==='storage_statistics'){
      storageCalls++;return {storage_statistics:{measured_at:'2026-12-18T01:02:03+00:00',providers:[
       {provider:'NSW',coverage:'partial',files:2,logical_bytes:1024,allocated_bytes:2048,other_files:1,other_logical_bytes:16,other_allocated_bytes:512,last_marker_review:{reviewed_at:'2026-12-18T01:01:03+00:00',legacy_retirement_marker:true,recurring_body_marker:false}},
       {provider:'WA',coverage:'unavailable',files:0,logical_bytes:0,allocated_bytes:null}]}};
     }
     return original(method,endpoint,payload);
    };panel.showSection('stats');
   });
   const section=root.locator('#stats details.stats-section').filter({hasText:'FPA storage'});
   await section.locator('summary').first().click();
   await section.locator('.category-help summary').click();
   assert.equal(await section.locator('.category-help-text li').count(),3);
   assert.match(await section.locator('.category-help-text').innerText(),/Recorder are excluded/);
   assert.equal(await section.locator('.category-help-text a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/DIAGNOSTICS_AND_SUPPORT.md');
   assert.equal(await page.evaluate(()=>storageCalls),0);
   await section.getByRole('button',{name:'Measure storage'}).click();
   await section.getByText(/Partial scan; observed 2 files, 1,024 logical bytes/).waitFor();
   assert.match(await section.innerText(),/WA: measurement unavailable/);
   assert.match(await section.innerText(),/legacy retirement marker present \(enables both retirement authorities\)/);
   assert.match(await section.innerText(),/WA: housekeeping marker status unknown/);
   assert.match(await section.innerText(),/Recorder are excluded/);
   assert.equal(await page.evaluate(()=>storageCalls),1);
   assert.deepEqual(external,[]);
  }finally{await context.close();}
 }}finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
