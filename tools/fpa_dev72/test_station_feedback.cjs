/* Actual Station Details with isolated synthetic rows and no external network. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {playwright,profiles,origin,html,component,mount}=require('../fpa_dev63/test_ui.cjs');
const engine=process.argv[2]||'chromium';
(async()=>{
 const browser=await playwright[engine].launch({headless:true});
 try{for(const profile of profiles.filter(p=>['phone','desktop'].includes(p.name))){
  const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},serviceWorkers:'block'});
  try{
   const external=[];
   await context.route('**/*',route=>{
    if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
    if(route.request().url()===origin+'/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand','icon.png'),contentType:'image/png'});
    external.push(route.request().url());return route.abort();
   });
   const page=await context.newPage(),root=await mount(page);
   await page.evaluate(()=>panel.showSection('find'));
   const trigger=root.locator('#find .station-card-action:visible').first();await trigger.waitFor();
   for(const [value,label] of [['not_provided','Not reported'],['reported_available','Reported available'],['reported_unavailable','Reported unavailable'],['unknown','Unknown']]){
    await page.evaluate(availability=>{
     const eligible=panel.isDisplayEligible;
     try{
      // Exercise the diagnostic rendering for an unavailable fixture without
      // changing the real search eligibility rule.
      if(availability==='reported_unavailable')panel.isDisplayEligible=()=>true;
      panel.openStationDetails({...rows[0],availability,interpretation:'provisional'},panel.shadowRoot.querySelector('#find .station-card-action'));
     }finally{panel.isDisplayEligible=eligible;}
    },value);
    const dialog=root.locator('.station-dialog');await dialog.waitFor();
    const details=dialog.locator(':scope > details').filter({hasText:'Station source details & diagnostics'});await details.locator(':scope > summary').click();
    assert.match(await details.innerText(),new RegExp('Fuel availability\\s+'+label));
    assert.match(await details.innerText(),/Source-reported price; not independently confirmed/);
    assert.match(await details.innerText(),/See Advanced diagnostics for station source details\./);
    assert.doesNotMatch(await details.innerText(),/event meaning unknown|Provisional price interpretation|Live pump price & availability are not confirmed/);
    await details.locator('.technical-diagnostics > summary').click();
    assert.match(await details.innerText(),/time zone is inferred as UTC/i);
    assert.equal(await page.evaluate(()=>panel.shadowRoot.querySelector('main').scrollWidth>panel.shadowRoot.querySelector('main').clientWidth+1),false);
    await dialog.getByRole('button',{name:'Back',exact:true}).click();await dialog.waitFor({state:'detached'});
   }
   assert.deepEqual(external,[]);
  }finally{await context.close();}
 }}finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
