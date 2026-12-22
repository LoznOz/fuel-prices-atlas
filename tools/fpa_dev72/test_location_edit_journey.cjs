/* Synthetic location-management controls; no provider calls or UI captures. */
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
   await page.evaluate(()=>panel.refreshMonitors());
   await page.evaluate(()=>{
    const item={id:'synthetic-favourite',name:'Synthetic favourite',identity:['NSW','NSW','station','U91','u91'],retention_days:28};
    const monitor={id:'synthetic-monitor',name:'Synthetic monitor',origin:'home',fuel:'u91',radius:35};
    const data=structuredClone(panel.monitorData);data.favourites=[item];data.monitors=[monitor];
    const api=panel.api.bind(panel);panel.api=(operation,...args)=>operation==='monitors'?Promise.resolve(structuredClone(data)):api(operation,...args);
    panel.monitorData=data;
    window.savedChanges=[];
    panel.changeMonitor=async(operation,value)=>{savedChanges.push({operation,value});return true;};
    panel.applyMonitorChange=async(operation,value)=>{savedChanges.push({operation,value});return true;};
    panel.renderMonitors();panel.showSection('locations');
   });
   await root.locator('#locations').getByRole('button',{name:'Edit Locations',exact:true}).click();
   const edit=root.locator('#settings > .settings-category').filter({hasText:'Edit Locations'});
   await edit.getByText('Favourite stations',{exact:true}).click();
   const favouriteRow=edit.locator('.favourite-setting-row');
   assert(await favouriteRow.evaluate(el=>el.scrollWidth<=el.clientWidth+1),'Favourite controls overflow their row');
   await edit.getByRole('button',{name:'Edit favourite Synthetic favourite'}).click();
   let dialog=root.getByRole('dialog');await dialog.getByLabel('Name',{exact:true}).fill('Renamed favourite');
   await dialog.getByRole('button',{name:'Save favourite'}).click();
   await dialog.getByText('Favourite saved.',{exact:true}).waitFor();
   await dialog.getByRole('button',{name:'Cancel',exact:true}).click();
   await edit.getByText('Area price monitors',{exact:true}).click();
   const monitorRow=edit.locator('.location-management-row').filter({hasText:'Synthetic monitor'});
   assert(await monitorRow.evaluate(el=>el.scrollWidth<=el.clientWidth+1),'Monitor controls overflow their row');
   await edit.getByRole('button',{name:'Edit monitor Synthetic monitor'}).click();
   dialog=root.getByRole('dialog');await dialog.getByLabel('Name',{exact:true}).fill('Renamed monitor');
   await dialog.getByRole('button',{name:'Save monitor'}).click();await dialog.waitFor({state:'detached'});
   const changes=await page.evaluate(()=>savedChanges);
   assert.equal(changes.length,2);
   assert.deepEqual(changes[0],{operation:'favourite_save',value:{id:'synthetic-favourite',name:'Renamed favourite',identity:['NSW','NSW','station','U91','u91'],retention_days:28}});
   assert.deepEqual(changes[1],{operation:'monitor_save',value:{id:'synthetic-monitor',name:'Renamed monitor',origin:'home',fuel:'u91',radius:35}});
   assert.deepEqual(external,[]);
   console.log(JSON.stringify({engine,profile:profile.name,location_edit_journey:'PASS'}));
  }finally{await context.close();}
 }}finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
