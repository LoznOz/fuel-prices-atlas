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
    await page.evaluate(()=>{window.syntheticFallback=panel.homeAssistantExit(panel.shadowRoot);});
    const fallback=root.locator('a.ha-exit').last();
    assert.equal(await fallback.evaluate(el=>getComputedStyle(el).position),'relative','Fallback exit must contain its navigation-icon background');
    assert(await fallback.evaluate(el=>{
     const box=el.getBoundingClientRect(),background=getComputedStyle(el,'::before');
     return parseFloat(background.width)<=box.width&&parseFloat(background.height)<=box.height;
    }),'Fallback navigation background exceeds its control');
    const navigation=await root.locator('.nav-icon:visible').evaluateAll(nodes=>nodes.map(node=>getComputedStyle(node).position));
    assert(navigation.length>=2&&navigation.every(position=>position==='relative'),'Visible navigation backgrounds must stay within their own controls');
    await page.evaluate(()=>syntheticFallback.remove());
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
    await page.evaluate(()=>panel.openIssues());
    const issues=root.locator('dialog.issue-dialog');await issues.waitFor({state:'visible'});
    const back=issues.locator('.location-dialog-actions > .nav-icon');
    assert.equal(await back.evaluate(el=>getComputedStyle(el).position),'relative','Issues back icon must contain its background');
    assert(await back.evaluate(el=>{
     const box=el.getBoundingClientRect(),background=getComputedStyle(el,'::before');
     return parseFloat(background.width)<=box.width&&parseFloat(background.height)<=box.height;
    }),'Issues navigation background exceeds its control');
    assert.match(await issues.locator('.category-help-text a').getAttribute('href'),/DIAGNOSTICS_AND_SUPPORT\.md$/);
    await issues.getByRole('button',{name:'Back',exact:true}).click();await issues.waitFor({state:'detached'});
    await page.evaluate(()=>{panel.showSection('settings');panel.closeSettingsCategory();});
    const support=root.locator('#settings > .settings-category').filter({hasText:'Diagnostics & support'});
    await support.locator(':scope > summary').click();
    await support.locator('.notification-preferences > summary').click();
    const checkbox=support.getByRole('checkbox',{name:'Native HA notifications'});
    const dimensions=await checkbox.boundingBox();
    assert(dimensions&&dimensions.width<=24&&dimensions.height<=24,'Notification checkbox is oversized');
    assert.deepEqual(external,[]);
    console.log(JSON.stringify({engine,profile:profile.name,global_help:'PASS'}));
   }finally{await context.close();}
  }
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
