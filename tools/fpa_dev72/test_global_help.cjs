/* Isolated synthetic Help checks. No personal profile, provider call or capture. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {playwright,profiles,origin,html,component,mount}=require('../fpa_dev63/test_ui.cjs');
const engine=process.argv[2]||'chromium';
(async()=>{
 const browser=await playwright[engine].launch({headless:true});
 try{
  for(const profile of profiles){
   const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},serviceWorkers:'block'});
   try{
    const external=[];
    await context.route('**/*',route=>{
     if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
     if(route.request().url()===origin+'/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand','icon.png'),contentType:'image/png'});
     external.push(route.request().url());return route.abort();
    });
    const page=await context.newPage(),root=await mount(page);
    for(const [id,doc] of Object.entries({home:'FIND_FUEL.md',find:'FIND_FUEL.md',locations:'CONFIGURATION.md',settings:'CONFIGURATION.md',stats:'ENTITIES.md',sources:'PROVIDERS.md'})){
     await page.evaluate(section=>panel.showSection(section),id);
     const view=root.locator(id==='home'?'#overview':id==='sources'?'#settings':'#'+id);
     const button=view.locator('.context-help > summary[aria-controls="fpa-'+id+'-help"]');
     await button.click();
     const help=view.locator('#fpa-'+id+'-help');await help.waitFor({state:'visible'});
     assert((await help.innerText()).trim().length>30,`${id}: missing contextual explanation`);
     const link=help.getByRole('link',{name:'Fuel Prices Atlas — Help and documentation'});
     assert.equal(await link.getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/'+doc);
     const box=await help.boundingBox();assert(box&&box.width<=profile.width+1,`${id}: Help exceeds viewport`);
     assert(await help.evaluate(el=>el.scrollWidth<=el.clientWidth+1),`${id}: Help content overflows horizontally`);
     await button.click();await help.waitFor({state:'hidden'});
    }
    assert.deepEqual(external,[]);
    console.log(JSON.stringify({engine,profile:profile.name,global_help:'PASS'}));
   }finally{await context.close();}
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
