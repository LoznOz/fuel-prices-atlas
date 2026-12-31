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
   const publication=await page.evaluate(()=>{
    const original=panel.presentation;panel.presentation=()=>({locale:'en-AU',time_zone:'Australia/Brisbane',hour12:false});
    try{return panel.fuelWatchPublicationNotice(new Date('2026-12-16T06:30:00Z'));}finally{panel.presentation=original;}
   });
   assert.match(publication,/16:30:00 in your time zone \(.*14:30:00 Perth time\)/);
   const twelveHour=await page.evaluate(()=>{
    const original=panel.presentation;panel.presentation=()=>({locale:'en-AU',time_zone:'Australia/Brisbane',hour12:true});
    try{return panel.fuelWatchPublicationNotice(new Date('2026-12-16T06:30:00Z'));}finally{panel.presentation=original;}
   });
   assert.match(twelveHour,/4:30:00\s*pm in your time zone \(.*2:30:00\s*pm Perth time\)/i);
   await page.evaluate(()=>{
    window.storageCalls=0;const original=panel._hass.callApi.bind(panel._hass);
    panel._hass.callApi=async(method,endpoint,payload)=>{
     if(endpoint.endsWith('/request_safety')&&payload.operation==='storage_statistics'){
      storageCalls++;return {storage_statistics:{measured_at:'2026-12-18T01:02:03+00:00',inventory:{measured_at:'2026-12-18T01:02:03+00:00',coverage:storageCalls===2?'complete':'partial',issues:storageCalls===1?['shared hard-linked files excluded']:storageCalls===3?['storage unavailable']:[],files:storageCalls===3?null:3,logical_bytes:storageCalls===3?null:2031062741,allocated_bytes:storageCalls===3?null:2076811264,categories:storageCalls===3?[]:[{category:'Routine provider data — source bodies',files:2,logical_bytes:1024,allocated_bytes:2048}]},providers:[
       {provider:'NSW',coverage:'partial',files:2,logical_bytes:1024,allocated_bytes:2048,other_files:1,other_logical_bytes:16,other_allocated_bytes:512,last_marker_review:{reviewed_at:'2026-12-18T01:01:03+00:00',legacy_retirement_marker:true,recurring_body_marker:false}},
       {provider:'WA',coverage:'unavailable',files:0,logical_bytes:0,allocated_bytes:null}]}};
     }
     return original(method,endpoint,payload);
    };panel.showSection('stats');
   });
   const section=root.locator('#stats details.stats-section').filter({hasText:'FPA storage'});
   assert.equal(await root.locator('.usage-help a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/PROVIDERS.md');
   assert.equal(await root.locator('.device-help a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/FIND_FUEL.md');
   const missingHelpLinks=await page.evaluate(()=>{
    const root=panel.shadowRoot;
    return [...root.querySelectorAll('details')].filter(box=>box.querySelector(':scope > summary')?.textContent.trim()==='Help').flatMap(box=>{
     const summary=box.querySelector(':scope > summary'),target=summary.getAttribute('aria-controls');
     const content=target?root.getElementById(target):box;
     return content?.querySelector('a[href^="https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/"]')?[]:
      [box.closest('[aria-label]')?.getAttribute('aria-label')||box.className||'unlabelled'];
    });
   });
   assert.deepEqual(missingHelpLinks,[],'Every initially rendered Help surface should link to its user guide');
   await section.locator('summary').first().click();
   await section.locator('.category-help summary').click();
   assert.equal(await section.locator('.category-help-text li').count(),3);
   assert.match(await section.locator('.category-help-text').innerText(),/Recorder are excluded/);
   assert.equal(await section.locator('.category-help-text a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/DIAGNOSTICS_AND_SUPPORT.md');
   assert.equal(await page.evaluate(()=>storageCalls),0);
   await section.getByRole('button',{name:'Measure storage'}).click();
   await section.getByText(/Partial measurement: the observed amounts are incomplete/).waitFor();
   assert.match(await section.innerText(),/2\.08 GB/);
   assert.match(await section.innerText(),/2\.05 kB/);
   assert.doesNotMatch(await section.innerText(),/2,076,811,264 bytes/);
   assert.match(await section.innerText(),/shared hard-linked files excluded/);
   assert.match(await section.innerText(),/Partial: 3/);
   assert.match(await section.innerText(),/current status not checked/);
   assert.match(await section.innerText(),/Not reviewed/);
   assert.match(await section.innerText(),/Recorder and backups/);
   assert.match(await section.innerText(),/overlap the table above/);
   assert.match(await section.innerText(),/unavailable/);
   assert.equal(await page.evaluate(()=>storageCalls),1);
   await section.getByRole('button',{name:'Measure storage'}).click();
   await section.getByText('Total measured',{exact:true}).waitFor();
   assert.doesNotMatch(await section.innerText(),/Partial measurement: the observed amounts are incomplete/);
   assert.equal(await page.evaluate(()=>storageCalls),2);
   await section.getByRole('button',{name:'Measure storage'}).click();
   await section.getByText('Partial amount observed',{exact:true}).waitFor();
   assert.match(await section.innerText(),/Incomplete because: storage unavailable/);
   assert.match(await section.innerText(),/Measurement attempted/);
   assert.equal(await page.evaluate(()=>storageCalls),3);
   assert.deepEqual(external,[]);
  }finally{await context.close();}
 }}finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
