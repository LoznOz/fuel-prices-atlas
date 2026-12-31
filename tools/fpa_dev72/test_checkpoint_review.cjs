/* Synthetic-only checkpoint review; no production stores or provider calls. */
const assert=require('node:assert/strict'),path=require('node:path');
const {playwright,origin,html,component,mount}=require('../fpa_dev63/test_ui.cjs');
const engine=process.argv[2]||'chromium';
(async()=>{
 const browser=await playwright[engine].launch({headless:true});
 try{for(const viewport of [{width:390,height:844},{width:768,height:1024},{width:1440,height:900}]){
  const ctx=await browser.newContext({viewport,serviceWorkers:'block'});
  try{
   const external=[];await ctx.route('**/*',route=>{
    if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
    if(route.request().url()===origin+'/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand','icon.png'),contentType:'image/png'});
    external.push(route.request().url());return route.abort();
   });
   const page=await ctx.newPage(),root=await mount(page);
   await page.evaluate(()=>{
    const old=hass.callApi.bind(hass);window.storageActions=[];
    hass.callApi=async(method,endpoint,body)=>{
     if(endpoint==='fuel_prices_atlas/request_safety'){
      storageActions.push(body);
      if(body.operation==='storage_inventory')return {providers:[{provider:'NSW'},{provider:'QLD'}]};
      if(body.operation==='storage_preview'){
       const result={storage_preview:{provider:body.provider,state:window.previewState||'legacy',pending:0,hold:false,eligible_to_review:!window.previewLegacy,review_token:'a'.repeat(64),routine_housekeeping_authorised:!!window.previewLegacy,legacy_retirement_marker:!!window.previewLegacy,recurring_body_marker:false}};
       if(window.holdPreview)return new Promise(resolve=>{window.releasePreview=()=>resolve(result);});
       return result;
      }
      if(body.operation==='storage_activate')return new Promise(resolve=>{window.releaseActivation=()=>resolve({storage_preview:{provider:body.provider,state:'active',routine_housekeeping_authorised:true,legacy_retirement_marker:false,recurring_body_marker:true}});});
     }
     return old(method,endpoint,body);
    };
    panel.showSection('settings');panel.supportSettings.open=true;
   });
   const review=root.locator('.checkpoint-review');await review.locator(':scope > summary').click();
   assert.equal(await review.locator('.category-help-text a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/DIAGNOSTICS_AND_SUPPORT.md');
   await review.getByRole('button',{name:'Load providers'}).click();
   await review.getByLabel('Provider',{exact:true}).selectOption('NSW');
   await review.getByRole('button',{name:'Review checkpoint'}).click();
   const activate=review.getByRole('button',{name:'Activate checkpoint'});
   assert(await activate.isDisabled());
   assert.equal(await page.evaluate(()=>storageActions.filter(x=>x.operation==='storage_activate').length),0);
   await review.getByRole('checkbox').check();assert(await activate.isEnabled());
   await activate.click();
   await review.getByText('Activating checkpoint…',{exact:true}).waitFor();
   assert(await activate.isDisabled()&&await review.getByRole('checkbox').isDisabled());
   await page.evaluate(()=>window.releaseActivation());
   await review.getByText('Checkpoint is active; routine housekeeping is authorised. Accumulated legacy retirement remains separately controlled.',{exact:true}).waitFor();
   assert.deepEqual(await page.evaluate(()=>storageActions.filter(x=>x.operation==='storage_activate')),
    [{operation:'storage_activate',provider:'NSW',review_token:'a'.repeat(64)}]);
   assert.equal(await review.getByRole('checkbox').count(),0);
   await review.getByRole('button',{name:'Review checkpoint'}).click();
   await review.getByRole('checkbox').check();
   const oldUser=await page.evaluate(()=>panel.userId);
   await page.evaluate(()=>{panel.userId='different-synthetic-user';});
   await review.getByRole('button',{name:'Activate checkpoint'}).click();
   assert.equal(await page.evaluate(()=>storageActions.filter(x=>x.operation==='storage_activate').length),1);
   await page.evaluate(user=>{panel.userId=user;},oldUser);
   await review.getByRole('button',{name:'Review checkpoint'}).click();
   await review.getByRole('checkbox').check();
   await review.getByLabel('Provider',{exact:true}).selectOption('QLD');
   assert.equal(await review.getByRole('button',{name:'Activate checkpoint'}).count(),0);
   await page.evaluate(()=>{window.holdPreview=true;});
   await review.getByRole('button',{name:'Review checkpoint'}).click();
   await page.waitForFunction(()=>typeof window.releasePreview==='function');
   await review.locator(':scope > summary').click();
   await page.evaluate(()=>window.releasePreview());
   await review.locator(':scope > summary').click();
   assert.equal(await review.getByRole('button',{name:'Activate checkpoint'}).count(),0);
   assert.equal(await page.evaluate(()=>storageActions.filter(x=>x.operation==='storage_activate').length),1);
   await page.evaluate(()=>{window.releasePreview=null;});
   await review.getByRole('button',{name:'Review checkpoint'}).click();
   await page.waitForFunction(()=>typeof window.releasePreview==='function');
   await page.evaluate(()=>{panel.userId='different-synthetic-user';window.releasePreview();});
   await page.waitForTimeout(50);
   assert.equal(await review.getByRole('button',{name:'Activate checkpoint'}).count(),0);
   await page.evaluate(user=>{panel.userId=user;window.holdPreview=false;window.previewState='active';},oldUser);
   await review.getByRole('button',{name:'Review checkpoint'}).click();
   const resume=review.getByRole('button',{name:'Enable routine housekeeping'});
   assert(await resume.isDisabled());await review.getByRole('checkbox').check();await resume.click();
   await page.evaluate(()=>window.releaseActivation());
   await review.getByText('Checkpoint is active; routine housekeeping is authorised. Accumulated legacy retirement remains separately controlled.',{exact:true}).waitFor();
   assert.equal(await page.evaluate(()=>storageActions.filter(x=>x.operation==='storage_activate').length),2);
   await page.evaluate(()=>{window.previewLegacy=true;window.previewState='legacy';});
   await review.getByRole('button',{name:'Review checkpoint'}).click();
   await review.getByText(/Legacy retirement marker present: automatic legacy deletion is held/).waitFor();
   await review.getByText(/Checkpoint activation is held while this legacy marker is present/).waitFor();
   assert.equal(await review.getByRole('button',{name:'Activate checkpoint'}).count(),0);
   assert.deepEqual(external,[]);
  }finally{await ctx.close();}
 }}finally{await browser.close();}
 console.log(`PASS synthetic checkpoint review ${engine} 3 viewports`);
})().catch(error=>{console.error(error);process.exitCode=1;});
