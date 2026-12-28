/* Proposed-setting estimate remains local, ordered and owner-scoped. */
const assert=require('node:assert/strict'),path=require('node:path');
const {playwright,origin,html,component,mount}=require('../fpa_dev63/test_ui.cjs');
const engine=process.argv[2]||'chromium';
(async()=>{
 const browser=await playwright[engine].launch({headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
  try{
   const external=[];await ctx.route('**/*',route=>{
    if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
    if(route.request().url()===origin+'/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand','icon.png'),contentType:'image/png'});
    external.push(route.request().url());return route.abort();
   });
   const page=await ctx.newPage(),root=await mount(page);
   await page.evaluate(()=>{
    const old=hass.callApi.bind(hass);window.estimates=[];
    panel.catalog.provider_entries=[{provider:'NSW',entry_id:'nsw'}];
    hass.callApi=async(method,endpoint,body)=>{
     if(endpoint==='config/config_entries/options/flow')return {type:'menu',flow_id:'fake',menu_options:['routine_updates']};
     if(endpoint==='config/config_entries/options/flow/fake'&&body?.next_step_id==='routine_updates')return window.advancedFixture?
      {type:'form',flow_id:'fake',step_id:'routine_updates',description_placeholders:{estimate:'Initial estimate',default_price_minutes:'120',default_catalogue_hours:'24',default_rolling_limit:'2000'},data_schema:[{name:'enabled',type:'boolean',default:true},{name:'price_minutes',type:'integer',default:60},{name:'advanced',default:{catalogue_hours:72,rolling_limit:1000,resume_after_review:true}}]}:
      {type:'form',flow_id:'fake',step_id:'routine_updates',description_placeholders:{estimate:'Initial estimate'},data_schema:[{name:'enabled',type:'boolean',default:false},{name:'price_minutes',type:'integer',default:120}]};
     if(endpoint==='fuel_prices_atlas/request_safety'&&body?.operation==='estimate')return new Promise(resolve=>estimates.push({body,resolve}));
     if(method==='DELETE'&&endpoint.startsWith('config/config_entries/options/flow'))return {};
     return old(method,endpoint,body);
    };
   });
   await page.evaluate(()=>panel.openProviderOptions('NSW'));
   const providerColour=await root.locator('.provider-dialog-source').evaluate(node=>getComputedStyle(node).color);
   await page.evaluate(()=>panel.applyAppearance({price:'#45d077'}));
   assert.equal(await root.locator('.provider-dialog-source').evaluate(node=>getComputedStyle(node).color),providerColour);
   const dialog=root.getByRole('dialog');await dialog.getByRole('button',{name:'Routine updates'}).click();
   const input=dialog.getByLabel('Price update interval (minutes)');await input.fill('90');
   await page.waitForFunction(()=>estimates.length===1);
   await input.fill('60');await page.waitForFunction(()=>estimates.length===2);
   await page.evaluate(()=>estimates[1].resolve({estimate:'Latest proposed estimate'}));
   await dialog.getByText('Latest proposed estimate',{exact:true}).waitFor({state:'attached'});
   await page.evaluate(()=>estimates[0].resolve({estimate:'Stale estimate'}));
   assert.equal(await dialog.getByText('Stale estimate',{exact:true}).count(),0);
   assert.deepEqual(await page.evaluate(()=>estimates.map(e=>e.body.settings.price_minutes)),[90,60]);
   await input.fill('45');await page.waitForFunction(()=>estimates.length===3);
   await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
   await page.evaluate(()=>estimates[2].resolve({estimate:'After close'}));
   assert.equal(await root.getByRole('dialog').count(),0);assert.deepEqual(external,[]);
   await page.evaluate(()=>{window.advancedFixture=true;customElements.define('ha-form',class extends HTMLElement{});});
   await page.evaluate(()=>panel.openProviderOptions('NSW'));
   const reset=root.getByRole('dialog');await reset.getByRole('button',{name:'Routine updates'}).click();
   await reset.getByRole('button',{name:'Help for routine updates'}).click();
   assert.equal(await reset.locator('.provider-dialog-help li').count(),5);
   assert.match(await reset.locator('.provider-dialog-help').innerText(),/Restore defaults prepares an unsaved draft/);
   assert.match(await reset.innerText(),/Restore defaults prepares a draft to review and save/);
   assert.match(await reset.locator('.provider-dialog-help a').getAttribute('href'),/docs\/user\/PROVIDERS\.md$/);
   await reset.getByRole('button',{name:'Restore defaults'}).click();
   const draft=await reset.locator('ha-form').evaluate(node=>node.data);
   assert.deepEqual(draft,{enabled:true,price_minutes:120,advanced:{catalogue_hours:24,rolling_limit:2000,resume_after_review:false}});
   await reset.getByRole('button',{name:'Cancel',exact:true}).click();
   assert.deepEqual(external,[]);
  }finally{await ctx.close();}
 }finally{await browser.close();}
 console.log(`PASS local estimate ordering ${engine}`);
})().catch(e=>{console.error(e);process.exitCode=1});
