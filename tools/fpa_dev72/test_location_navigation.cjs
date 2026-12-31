/* Offline synthetic navigation regression; never connects to a provider. */
const assert=require('node:assert/strict');
const path=require('node:path');
const {playwright,profiles,origin,html,component,mount}=require('../fpa_dev63/test_ui.cjs');
const engine=process.argv[2]||'chromium';
(async()=>{
 const browser=await playwright[engine].launch({headless:true});
 try{for(const profile of profiles){
  const ctx=await browser.newContext({viewport:{width:profile.width,height:profile.height},serviceWorkers:'block'});
  try{
   const external=[];await ctx.route('**/*',route=>{
    if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
    if(route.request().url()===origin+'/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand','icon.png'),contentType:'image/png'});
    external.push(route.request().url());return route.abort();
   });
   const page=await ctx.newPage(),root=await mount(page);
   const settingsHelp=await page.evaluate(()=>Object.fromEntries(
    [...panel.pages.settings.querySelectorAll('details.settings-category')].map(category=>{
     const title=category.querySelector(':scope > summary')?.textContent;
     const note=category.querySelector(':scope > .category-help-text');
     return [title,{text:note?.textContent||'',link:note?.lastElementChild?.querySelector('a')?.href||'',
      paragraphs:note?.querySelectorAll(':scope > p').length||0,bullets:note?.querySelectorAll(':scope > ul > li').length||0}];
    }).filter(([title])=>title)));
   for(const title of ['Edit Locations','Saved places','Favourite stations','Area price monitors',
      'Navigation preferences','Appearance & display','Attributions','Fuel price extremes sensors',
      'API request limits','API credentials & provider setup','Backup & restore','Diagnostics & support']){
    assert(settingsHelp[title]?.text.trim(),`Missing contextual Help for ${title}`);
    assert.match(settingsHelp[title].link,/^https:\/\/github\.com\/LoznOz\/fuel-prices-atlas\/blob\/main\/docs\/user\/[^/]+\.md$/);
   }
   assert.equal(settingsHelp['Edit Locations'].bullets,2);
   assert.equal(settingsHelp['Area price monitors'].bullets,2);
   for(const title of ['Saved places','Favourite stations','Appearance & display','Attributions',
      'Fuel price extremes sensors','API request limits','API credentials & provider setup'])
    assert(settingsHelp[title].paragraphs>=3,`Help paragraphs missing for ${title}`);
   await page.evaluate(()=>panel.showSection('locations'));
   await page.evaluate(()=>{
    panel.locationFavourites={favourites:[],values:{favourites:{}},max_favourites:20,
     monitors:[{id:'synthetic-monitor',name:'Synthetic area',origin:'home'}]};
    panel.buildLocations();
   });
   assert(await root.locator('#locations .location-monitors').getByText('Synthetic area',{exact:true}).isVisible());
   assert.match(await root.locator('#locations .test-locations > h3').innerText(),/^Test locations \(\d+\)$/);
   const helpLink=root.locator('#locations .order-help a');
   assert.equal(await helpLink.getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/CONFIGURATION.md');
   assert.equal(await helpLink.getAttribute('rel'),'noopener noreferrer');
   await root.locator('#locations').getByRole('button',{name:'Edit Locations',exact:true}).click();
   const edit=root.locator('#settings>.settings-category').filter({hasText:'Edit Locations'});
   assert.equal(await edit.locator(':scope > .category-help-toolbar .category-help').count(),1);
   await edit.locator(':scope > .category-help-toolbar .category-help summary').click();
   assert.match(await edit.locator(':scope > .category-help-text').innerText(),/save, discard or continue editing/);
   await edit.getByText('Area price monitors',{exact:true}).click();
   assert(await edit.getByText('Track Cheapest and Nearest for a fixed location, fuel and radius.').isVisible());
   await edit.getByRole('button',{name:'Add area price monitor'}).click();
   const draft=root.getByRole('dialog');await draft.getByLabel('Name',{exact:true}).fill('Unsaved synthetic monitor');
   await draft.getByRole('button',{name:'Cancel',exact:true}).click();
   assert(await draft.getByRole('group',{name:'Unsaved changes'}).isVisible());
   await draft.getByRole('button',{name:'Continue editing'}).click();
   assert.equal(await draft.getByLabel('Name',{exact:true}).inputValue(),'Unsaved synthetic monitor');
   await draft.getByRole('button',{name:'Cancel',exact:true}).click();
   await draft.getByRole('button',{name:'Discard changes'}).click();
   assert.equal(await root.getByRole('dialog').count(),0);
   await page.evaluate(()=>{window.monitorSaves=0;panel.applyMonitorChange=(operation,value)=>{monitorSaves++;window.monitorValue=value;return new Promise(resolve=>{window.finishMonitor=resolve;});};});
   await edit.getByRole('button',{name:'Add area price monitor'}).click();
   const saving=root.getByRole('dialog');await saving.getByLabel('Name',{exact:true}).fill('Synthetic monitor');
   await saving.locator('.category-help summary').click();
   assert.match(await saving.locator('.category-help-text').innerText(),/radius greater than zero and no more than 500 km/);
   await saving.getByLabel('Radius (km)').fill('501');
   await saving.getByRole('button',{name:'Save monitor'}).click();
   assert(await saving.getByRole('status').getByText('Enter a radius greater than zero and no more than 500 km.').isVisible());
   assert.equal(await page.evaluate(()=>monitorSaves),0);
   await saving.getByLabel('Radius (km)').fill('0.05');
   await saving.getByRole('button',{name:'Save monitor'}).click();
   assert(await saving.getByRole('button',{name:'Save monitor'}).isDisabled());
   assert.equal(await page.evaluate(()=>monitorValue.radius),0.05);
   await saving.getByRole('button',{name:'Cancel',exact:true}).click();
   assert.equal(await root.getByRole('dialog').count(),1);
   assert.equal(await page.evaluate(()=>monitorSaves),1);
   await page.evaluate(()=>finishMonitor(true));await saving.waitFor({state:'detached'});
   await page.evaluate(()=>{panel.applyMonitorChange=async()=>false;});
   await edit.getByRole('button',{name:'Add area price monitor'}).click();
   const failed=root.getByRole('dialog');await failed.getByLabel('Name',{exact:true}).fill('Still unsaved');
   await failed.getByRole('button',{name:'Save monitor'}).click();
   await failed.getByRole('button',{name:'Cancel',exact:true}).click();
   assert(await failed.getByRole('group',{name:'Unsaved changes'}).isVisible());
   await failed.getByRole('button',{name:'Discard changes'}).click();
   await page.evaluate(()=>{window.deletions=[];panel.applyMonitorChange=async(operation,value)=>{deletions.push({operation,value});return true;};panel.confirmMonitorDelete('favourite_delete',{id:'synthetic-favourite',name:'Station without category name'});});
   const removeFavourite=root.getByRole('dialog');await removeFavourite.locator('.category-help summary').click();
   assert.match(await removeFavourite.locator('.category-help-text').innerText(),/saved Favourite retains/);
   assert.match(await removeFavourite.innerText(),/active FPA observations/);
   await removeFavourite.getByRole('button',{name:'Cancel',exact:true}).click();
   assert.deepEqual(await page.evaluate(()=>deletions),[]);
   await page.evaluate(()=>{panel.applyMonitorChange=(operation,value)=>{deletions.push({operation,value});return new Promise(resolve=>{window.finishRemoval=resolve;});};panel.confirmMonitorDelete('favourite_delete',{id:'synthetic-favourite',name:'Station without category name'});});
   const confirmFavourite=root.getByRole('dialog');await confirmFavourite.getByRole('button',{name:'Remove',exact:true}).click();
   assert(await confirmFavourite.getByRole('button',{name:'Remove',exact:true}).isDisabled());
   assert(await confirmFavourite.getByRole('status').getByText('Removing…').isVisible());
   await confirmFavourite.getByRole('button',{name:'Cancel',exact:true}).click();
   assert.equal(await root.getByRole('dialog').count(),1);
   await page.keyboard.press('Escape');assert.equal(await root.getByRole('dialog').count(),1);
   await page.evaluate(()=>finishRemoval(true));
   await confirmFavourite.waitFor({state:'detached'});
   assert.deepEqual(await page.evaluate(()=>deletions),[{operation:'favourite_delete',value:{id:'synthetic-favourite'}}]);
   await page.evaluate(()=>{panel.applyMonitorChange=async(operation,value)=>{deletions.push({operation,value});return true;};panel.confirmMonitorDelete('monitor_delete',{id:'synthetic-monitor',name:'Favourite area'});});
   const removeMonitor=root.getByRole('dialog');await removeMonitor.locator('.category-help summary').click();
   assert.match(await removeMonitor.locator('.category-help-text').innerText(),/An area monitor uses/);
   assert.match(await removeMonitor.innerText(),/Cheapest and Nearest sensors/);
   await removeMonitor.getByRole('button',{name:'Remove',exact:true}).click();
   await removeMonitor.waitFor({state:'detached'});
   assert.deepEqual(await page.evaluate(()=>deletions),[{operation:'favourite_delete',value:{id:'synthetic-favourite'}},{operation:'monitor_delete',value:{id:'synthetic-monitor'}}]);
   await page.evaluate(()=>{panel.applyMonitorChange=async()=>false;panel.confirmMonitorDelete('monitor_delete',{id:'retained-monitor',name:'Retained'});});
   const failedRemoval=root.getByRole('dialog');await failedRemoval.getByRole('button',{name:'Remove',exact:true}).click();
   assert(await failedRemoval.getByRole('status').getByText(/Removal could not be confirmed/).isVisible());
   assert(await failedRemoval.getByRole('button',{name:'Remove',exact:true}).isDisabled());
   await failedRemoval.getByRole('button',{name:'Cancel',exact:true}).click();
   assert.equal(await root.locator('.manage-sources').getByText('Area price monitors',{exact:true}).count(),0);
   await edit.locator('.favourite-settings>summary').click();
   assert(await edit.locator('.favourite-settings').evaluate(n=>n.open));
   await page.evaluate(()=>panel.editFavourite({id:'synthetic',name:'Original',identity:['NSW','NSW','station','U91','u91'],retention_days:28}));
   const favourite=root.getByRole('dialog');await favourite.getByLabel('Name',{exact:true}).fill('Changed');
   await favourite.getByRole('button',{name:'Back',exact:true}).click();
   assert(await favourite.getByRole('group',{name:'Unsaved changes'}).isVisible());
   await favourite.getByRole('button',{name:'Discard changes'}).click();
   assert.equal(await root.getByRole('dialog').count(),0);
   await page.evaluate(()=>{panel.changeMonitor=async()=>true;panel.editFavourite({id:'synthetic',name:'Original',identity:['NSW','NSW','station','U91','u91'],retention_days:28});});
   const savedFavourite=root.getByRole('dialog');await savedFavourite.getByLabel('Name',{exact:true}).fill('Saved name');
   await savedFavourite.getByRole('button',{name:'Save favourite'}).click();
   await savedFavourite.getByText('Favourite saved.',{exact:true}).waitFor();
   assert(await savedFavourite.getByLabel('Name',{exact:true}).isDisabled());
   await savedFavourite.getByRole('button',{name:'Cancel',exact:true}).click();
   assert.equal(await root.getByRole('dialog').count(),0);
   await edit.locator('.favourite-settings>summary').click();
   assert.equal(await edit.locator('.favourite-settings').evaluate(n=>n.open),false);
   await edit.getByText('Saved places',{exact:true}).click();
   assert.equal(await edit.locator('.settings-category').filter({hasText:'Saved places'}).locator(':scope > .category-help-toolbar .category-help').count(),1);
   assert(await edit.getByRole('button',{name:'Add place',exact:true}).isVisible());
   await page.evaluate(()=>{
    const point=panel.catalog.presets.find(item=>item.kind==='saved');
    if(point){point.label='SyntheticLongLocationNameWithoutSpaces'.repeat(2);panel.renderSavedPlacesManager();}
   });
   assert.equal(await edit.locator('.saved-place-item').first().evaluate(node=>node.scrollWidth>node.clientWidth+1),false);
   await page.evaluate(()=>{
    const previous=hass.callApi.bind(hass);
    hass.callApi=async(method,endpoint,payload)=>{
     if(endpoint==='config/config_entries/subentries/flow')return {type:'menu',flow_id:'synthetic-place',menu_options:['home']};
     if(endpoint==='config/config_entries/subentries/flow/synthetic-place'&&payload?.next_step_id==='home')return {type:'create_entry'};
     return previous(method,endpoint,payload);
    };
   });
   await edit.getByRole('button',{name:'Add place',exact:true}).click();
   await root.getByRole('dialog').getByRole('button',{name:'Copy Home Assistant Home'}).click();
   await edit.getByRole('status').getByText('Place saved.',{exact:true}).waitFor();
   await page.evaluate(()=>{
    window.savedCallWS=panel._hass.callWS;panel._hass.callWS=async()=>{throw Error('synthetic unknown result');};
    const dialog=panel.el('dialog','');const editor=panel.placeEditor={dialog,user:panel.userId,server:panel.server,
     point:{label:'Synthetic place'},action:'delete',owner:'synthetic-owner',subentry:'synthetic-entry',cancelled:false,busy:false};
    editor.body=panel.el('div','',dialog);editor.message=panel.el('p','',dialog);editor.message.setAttribute('role','status');
    panel.button('Cancel',dialog,()=>panel.closePlaceEditor());panel.renderPlaceMutation(editor);dialog.showModal();
   });
   const unknownPlace=root.getByRole('dialog');await unknownPlace.getByRole('button',{name:'Delete place',exact:true}).click();
   assert(await unknownPlace.getByRole('status').getByText(/could not be confirmed/).isVisible());
   assert(await unknownPlace.getByRole('button',{name:'Delete place',exact:true}).isDisabled());
   await unknownPlace.getByRole('button',{name:'Cancel',exact:true}).click();
   await page.evaluate(()=>{panel._hass.callWS=window.savedCallWS;});
   await page.evaluate(()=>{
    window.savedCallApi=panel._hass.callApi;window.syntheticPlacePosts=0;
    panel._hass.callApi=async(method)=>{if(method==='POST'){syntheticPlacePosts++;throw Error('synthetic unknown result');}return {};};
    const dialog=panel.el('dialog','');const editor=panel.placeEditor={dialog,user:panel.userId,server:panel.server,
     action:'add',endpoint:'synthetic-flow',flow:{flow_id:'synthetic-flow-id',type:'form'},cancelled:false,busy:false,dirty:()=>true};
    editor.body=panel.el('div','',dialog);editor.message=panel.el('p','',dialog);editor.message.setAttribute('role','status');
    panel.button('Continue',editor.body,()=>panel.submitPlaceStep(editor,{}));
    panel.button('Cancel',dialog,()=>panel.closePlaceEditor());dialog.showModal();
   });
   const unknownFlow=root.getByRole('dialog');await unknownFlow.getByRole('button',{name:'Continue',exact:true}).click();
   assert(await unknownFlow.getByRole('status').getByText(/could not be confirmed/).isVisible());
   assert(await unknownFlow.getByRole('button',{name:'Continue',exact:true}).isDisabled());
   assert.equal(await page.evaluate(()=>syntheticPlacePosts),1);
   await unknownFlow.getByRole('button',{name:'Cancel',exact:true}).click();
   assert(await unknownFlow.getByRole('group',{name:'Unconfirmed changes'}).isVisible());
   assert.equal(await unknownFlow.getByRole('button',{name:'Save changes',exact:true}).count(),0);
   await unknownFlow.getByRole('button',{name:'Continue editing',exact:true}).click();
   assert.equal(await unknownFlow.getByRole('group',{name:'Unconfirmed changes'}).count(),0);
   await unknownFlow.getByRole('button',{name:'Cancel',exact:true}).click();
   await unknownFlow.getByRole('button',{name:'Close and review',exact:true}).click();
   await page.evaluate(()=>{
    const dialog=panel.el('dialog','');const editor=panel.placeEditor={dialog,user:panel.userId,server:panel.server,
     action:'provider',endpoint:'synthetic-flow',flow:{flow_id:'synthetic-provider-id',type:'form'},cancelled:false,busy:false};
    editor.back=panel.button('Back',dialog,()=>panel.restartProviderOptions(editor));
    editor.body=panel.el('div','',dialog);editor.message=panel.el('p','',dialog);editor.message.setAttribute('role','status');
    panel.button('Continue',editor.body,()=>panel.submitPlaceStep(editor,{}));
    panel.button('Cancel',dialog,()=>panel.closePlaceEditor());dialog.showModal();
   });
   const unknownProvider=root.getByRole('dialog');await unknownProvider.getByRole('button',{name:'Continue',exact:true}).click();
   assert(await unknownProvider.getByRole('status').getByText(/could not verify the change/).isVisible());
   assert(await unknownProvider.getByRole('button',{name:'Continue',exact:true}).isDisabled());
   assert(await unknownProvider.getByRole('button',{name:'Back',exact:true}).isDisabled());
   assert.equal(await page.evaluate(()=>syntheticPlacePosts),2);
   await unknownProvider.getByRole('button',{name:'Cancel',exact:true}).click();
   await page.evaluate(()=>{panel._hass.callApi=window.savedCallApi;});
   await edit.locator('.test-locations>summary').click();
   assert.equal(await edit.locator('.test-locations .category-help').count(),1);
   assert(await edit.getByRole('button',{name:'Add test location',exact:true}).isVisible());
   await edit.getByRole('button',{name:'Add test location',exact:true}).click();
   const testDraft=root.getByRole('dialog');await testDraft.getByLabel('Name',{exact:true}).fill('Unsaved test location');
   await testDraft.getByRole('button',{name:'Cancel',exact:true}).click();
   assert(await testDraft.getByRole('group',{name:'Unsaved changes'}).isVisible());
   await testDraft.getByRole('button',{name:'Discard changes'}).click();
   assert.equal(await root.getByRole('dialog').count(),0);
   await page.evaluate(()=>panel.showSection('locations'));
   assert.equal(await root.locator('#locations').getByRole('button',{name:'Add place',exact:true}).count(),0);
   assert.equal(await root.locator('#locations').getByRole('button',{name:'Add test location',exact:true}).count(),0);
   assert.equal(await root.locator('#locations .test-locations').getByRole('button',{name:/^(Edit|Delete) test location/}).count(),0);
   await root.locator('#locations').getByRole('button',{name:'Manage area price monitors'}).click();
   assert.equal(await edit.locator('.settings-category').filter({hasText:'Track Cheapest and Nearest'}).evaluate(n=>n.open),true);
   await page.evaluate(()=>{panel.closeSettingsCategory();});
   await root.locator('summary[aria-controls="fpa-settings-help"]').click();
   assert.equal(await root.locator('#fpa-settings-help li').count(),4);
   assert.match(await root.locator('#fpa-settings-help').innerText(),/Administrators can also use Backup & restore/);
   assert.equal(await root.locator('#fpa-settings-help a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/CONFIGURATION.md');
   await root.locator('.manage-sources > summary').click();
   const extremes=root.locator('.manage-sources > .settings-category').filter({hasText:'Fuel price extremes sensors'});
   await extremes.locator(':scope > summary').click();
   await extremes.locator(':scope > .category-help-toolbar .category-help summary').click();
   assert.match(await extremes.locator(':scope > .category-help-text').innerText(),/Two combined HA sensors/);
   await page.evaluate(()=>panel.showSection('stats'));
   await root.locator('summary[aria-controls="fpa-stats-help"]').click();
   assert.equal(await root.locator('#fpa-stats-help li').count(),5);
   assert.match(await root.locator('#fpa-stats-help').innerText(),/FPA storage measures selected local files/);
   assert.equal(await root.locator('#fpa-stats-help a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/ENTITIES.md');
   assert.deepEqual(external,[]);
  }finally{await ctx.close();}
 }}finally{await browser.close();}
 console.log(`PASS Locations navigation ${engine} ${profiles.length} viewports`);
})().catch(e=>{console.error(e);process.exitCode=1});
