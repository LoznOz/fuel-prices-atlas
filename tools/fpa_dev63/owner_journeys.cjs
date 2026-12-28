const assert=require('node:assert/strict');
const {go,active,button}=require('./ui_journeys.cjs');

async function assertIcon(control, focused=false){
 const appearance=await control.evaluate(node=>{
  const target=node.getBoundingClientRect();
  const svg=node.querySelector('svg');
  const glyph=svg?.getBoundingClientRect();
  const disc=getComputedStyle(node,'::before');
  return {
   width:target.width,height:target.height,
   x:glyph?glyph.x+glyph.width/2-target.x-target.width/2:null,
   y:glyph?glyph.y+glyph.height/2-target.y-target.height/2:null,
   disc:disc.backgroundColor, inset:disc.inset,
   border:getComputedStyle(node).borderTopWidth,
   outline:getComputedStyle(node).outlineStyle,
   focusVisible:node.matches(':focus-visible'),
  };
 });
 assert.ok(appearance.width>=44&&appearance.height>=44,JSON.stringify(appearance));
 assert.ok(appearance.x!==null&&Math.abs(appearance.x)<.5&&Math.abs(appearance.y)<.5,JSON.stringify(appearance));
 assert.equal(appearance.disc,'rgb(0, 0, 0)');assert.equal(appearance.inset,'7px');
 assert.equal(appearance.border,'0px');
 if(focused!==null)assert.equal(appearance.focusVisible,focused);
 assert.equal(appearance.outline,appearance.focusVisible?'solid':'none');
}

async function navigationAndSpacing({page,root,screenshot}){
 const exit=root.locator('header .ha-exit');
 await assertIcon(exit);
 await screenshot('exit-icon',exit);
 await go(page,root,'find');
 await assertIcon(root.locator('header .header-back'));
 await button(root.locator('#find'),'Change search').click();
 await root.locator('#find .results .compact-station').first().waitFor();
 const gap=await root.locator('#find .results').evaluate(grid=>{
  const card=grid.querySelector('.compact-station');
  return card.getBoundingClientRect().top-grid.getBoundingClientRect().top;
 });
 assert.ok(gap>=7&&gap<=12,'Compact gap before displayed results: '+gap);
 await screenshot('search-gap');
 const card=root.locator('#find .station-card-action').first();
 await card.click();
 const dialog=root.locator('.station-dialog');
 const back=button(dialog,'Back');
 await assertIcon(back);
 await screenshot('back-icon',back);
 await screenshot('station-details-pointer');
 await page.keyboard.press('Tab');
 await assertIcon(back,true);
 await screenshot('station-details-keyboard');
 await page.keyboard.press('Enter');
 await dialog.waitFor({state:'detached'});
 assert.equal(await card.evaluate(node=>node.matches(':focus')),true);
 await button(root.locator('header'),'Back').click();await active(page,root,'home');
}

async function favouriteActions({page,root,screenshot}){
 await page.evaluate(()=>{
  const call=hass.callApi.bind(hass);
  window.monitorReply='hold';
  hass.callApi=async(method,endpoint,body)=>{
   if(body?.operation==='monitors'){
    if(monitorReply==='hold')await new Promise(resolve=>{window.releaseMonitors=resolve;});
    if(monitorReply==='invalid')return {};
   }
   return call(method,endpoint,body);
  };
 });
 await go(page,root,'stats');
 const actions=root.locator('#stats .stats-favourite-actions');
 const add=button(actions,'Add favourite'),manage=button(actions,'Manage favourites');
 await page.waitForFunction(()=>!!window.releaseMonitors);
 assert.equal(await add.count(),0);assert.equal(await manage.count(),0);
 await page.evaluate(()=>{monitorReply='valid';releaseMonitors();});
 await add.waitFor();
 assert.equal(await manage.count(),0);
 await screenshot('empty');
 await page.evaluate(async()=>{monitorReply='invalid';await panel.refreshMonitors();});
 assert.equal(await add.isVisible(),false);
 assert.equal(await manage.count(),0);
 await root.locator('#stats [role=status]').getByText(/could not be read/).waitFor();
 await page.evaluate(()=>panel.renderMonitors());
 assert.equal(await add.isVisible(),false);
 await page.evaluate(async()=>{monitorReply='valid';await panel.refreshMonitors();});
 assert.equal(await root.locator('#stats [role=status]').getByText(/could not be read/).count(),0);
 await add.click();await active(page,root,'find');
 await root.locator('#find .station-card-action').first().click();
 await button(root.locator('.station-dialog'),'Add favourite').click();
 const editor=root.locator('dialog.place-editor');
 await button(editor,'Save favourite').click();
 await editor.getByText('Favourite saved.',{exact:true}).waitFor();
 await button(editor,'Cancel').click();
 await go(page,root,'stats');
 await manage.waitFor();await add.waitFor();
 await screenshot('saved');
 await manage.click();await active(page,root,'settings');
 await root.locator('#settings').getByRole('button',{name:/^Delete favourite /}).first().click();
 await button(editor,'Remove').click();await editor.waitFor({state:'detached'});
 await go(page,root,'stats');
 await add.waitFor();
 assert.equal(await manage.count(),0);
}

async function sourceHelpAndConfirmation({page,root,policy,screenshot}){
 await page.evaluate(policy=>{
  const call=hass.callApi.bind(hass);
  const terms='https://www.wa.gov.au/organisation/department-of-local-government-industry-regulation-and-safety/lgirs-terms-and-conditions-of-use';
  const notice='Copyright 2025 FuelWatch. All Rights Reserved.';
  const wa={cache_state:'acquired_cache',automatic_updates_configured:false,personal_use_status:'confirmation_required',coverage_status:'metropolitan_only'};
  const qld={cache_state:'missing',automatic_updates_configured:false};
  const form=(step_id, data_schema=[], description_placeholders={}, errors={})=>({type:'form',flow_id:'synthetic',step_id,data_schema,description_placeholders,errors});
  const checkbox=[{name:'acknowledge',type:'boolean',default:false}];
  panel.catalog.provider_labels={...panel.catalog.provider_labels,WA:'WA FuelWatch',QLD:'Queensland'};
  panel.catalog.provider_entries=[{provider:'WA',entry_id:'wa'},{provider:'QLD',entry_id:'qld'}];
  panel.catalog.source_licences=[{source:'FuelWatch, Government of Western Australia',licence_url:'https://www.fuelwatch.wa.gov.au/',notices:[{id:'fixture',text:notice}]}];
  window.providerFlow={provider:null,stage:null,confirmed:0,enabled:false};
  window.providerDeletes=[];
  hass.callApi=async(method,endpoint,body)=>{
   if(body?.operation==='status')return {domains:{WA:wa,QLD:qld}};
   if(!endpoint.startsWith('config/config_entries/options/flow'))return call(method,endpoint,body);
   if(method==='DELETE'){providerDeletes.push(endpoint);return {};}
   if(endpoint.endsWith('/flow')){
    if(window.holdProvider)await new Promise(resolve=>{window.releaseProvider=resolve;});
    providerFlow.provider=body.handler;providerFlow.stage='menu';
    return {type:'menu',flow_id:'synthetic',menu_options:['routine_updates','provider_details']};
   }
   const draft=form('wa_dormant',[{name:'enabled',type:'boolean',default:providerFlow.stage==='review'}]);
   if(body.next_step_id==='routine_updates'){providerFlow.stage='draft';return draft;}
   if(providerFlow.stage==='review'&&body.acknowledge){providerFlow.confirmed++;return draft;}
   const waCopy={
    personal_use:'You may only use WA FuelWatch for personal, non-commercial purposes in your own Home Assistant installation.',
    attribution:'You agree to acknowledge data sourced from FuelWatch, Government of Western Australia and to keep the source link with the data - as FPA does.',
    terms_url:terms,
   };
   const qldCopy={provider:policy.source,conditions:policy.acknowledgement.text,licence_url:policy.licence_url};
   if(body.enabled || providerFlow.stage==='review'&&'acknowledge' in body){
    waCopy.review_prompt='Confirm the conditions to return to your draft.';
    qldCopy.review_prompt=waCopy.review_prompt;
   }
   const errors='acknowledge' in body?{base:'provider_use_confirmation_required'}:{};
   providerFlow.stage='review';
   return providerFlow.provider==='wa'?form('wa_use',checkbox,waCopy,errors):form('provider_use',checkbox,qldCopy,errors);
  };
 },policy);
 await go(page,root,'settings');
 await root.locator('#settings>.settings-category>summary').getByText(/^Manage sources$/i).click();
 const sources=root.locator('#data-sources');
 const sections=root.locator('.manage-sources > .settings-category > summary');
 assert.deepEqual((await sections.allTextContents()).slice(0,4),
  ['Attributions','Fuel price extremes sensors','API request limits','API credentials & provider setup']);
 const typography=await sections.evaluateAll(nodes=>nodes.slice(0,4).map(node=>{
  const s=getComputedStyle(node), row=getComputedStyle(node.parentElement);
  return [s.fontWeight,s.fontSize,row.borderBottomStyle];
 }));
 assert.ok(typography.every(x=>JSON.stringify(x)===JSON.stringify(typography[0])));
 const help=sources.locator('.context-help>summary');
 const helpText=sources.locator('.order-help');
 await help.waitFor();
 assert.equal(await sources.getByText('What this means',{exact:true}).count(),0);
 assert.equal(await helpText.isVisible(),false);
 const heading=await sources.getByRole('heading',{name:'Fuel price sources',exact:true}).boundingBox();
 const helpBox=await help.boundingBox();
 assert.ok(helpBox.x>heading.x+heading.width&&helpBox.height>=44);
 await help.click();await helpText.waitFor();
 await helpText.getByText(/Provider permissions, request limits and waiting periods still apply/).waitFor();
 const wa=sources.locator('[data-source-code=WA]');
 const manage=button(wa,/^(Manage updates|Update management)$/);
 const advanced=wa.getByText('Advanced',{exact:true});
 await advanced.click();
 const matching=await page.evaluate(()=>{
  const card=panel.shadowRoot.querySelector('[data-source-code=WA]');
  const styles=[...card.querySelectorAll('.source-controls>button,.source-advanced>summary')].map(n=>{
   const s=getComputedStyle(n);return [n.getBoundingClientRect().height,s.borderRadius,s.borderTopWidth,s.fontSize];
  });
  return {styles,overflow:card.scrollWidth>card.clientWidth+1};
 });
 assert.deepEqual(matching.styles[0],matching.styles[1]);assert.equal(matching.overflow,false);
 await advanced.focus();
 await page.evaluate(()=>panel.refreshSourceStatus());
 assert.equal(await advanced.evaluate(node=>node.matches(':focus')&&node.parentElement.open),true);
 assert.equal(await helpText.isVisible(),true);
 await screenshot('sources-help');
 await help.click();await helpText.waitFor({state:'hidden'});
 await advanced.click();
 await screenshot('sources-controls');
 const attributions=root.locator('#settings .source-attribution');
 await attributions.locator(':scope>summary').click();
 await attributions.getByText('Copyright 2025 FuelWatch. All Rights Reserved.',{exact:true}).waitFor();
 await page.evaluate(()=>{window.holdProvider=true;});
 await manage.click();
 await page.waitForFunction(()=>!!window.releaseProvider);
 await button(root.getByRole('dialog'),'Cancel').click();
 await page.evaluate(()=>{window.holdProvider=false;releaseProvider();});
 await page.waitForFunction(()=>providerDeletes.length===1);
 assert.equal(await root.getByRole('dialog').count(),0);
 await manage.click();
 const dialog=root.getByRole('dialog');
 const headerBack=dialog.locator('.provider-dialog-heading').getByRole('button',{name:'Back',exact:true});
 await headerBack.waitFor();
 await assertIcon(headerBack,null);
 assert.equal(await dialog.locator('.ha-exit:visible').count(),0);
 await screenshot('modal-back-icon',headerBack);
 if(await dialog.getByRole('heading',{name:'Update management'}).count()){
  const help=dialog.locator('.standard-help');
  await help.click();
  await dialog.locator('.provider-dialog-help li').getByText(/to configure automatic acquisition/).waitFor();
  assert.equal(await dialog.locator('.provider-dialog-help li').count(),3);
  assert.equal(await dialog.locator('.provider-dialog-help a').getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/PROVIDERS.md');
  await screenshot('update-management-help');
  await help.click();
  const connection=button(dialog,'Connection & source use');
  assert.ok((await connection.boundingBox()).height>=44);
  await connection.click({position:{x:(await connection.boundingBox()).width-14,y:18}});
  await dialog.getByText('Please confirm your acceptance of WA FuelWatch conditions of use:',{exact:true}).waitFor();
  await button(dialog,'Back').click();
  await connection.waitFor();
 }
 await button(dialog,'Routine updates').click();
 await dialog.getByRole('checkbox',{name:/^(enabled|Enable routine updates)$/i,exact:true}).check();
 await button(dialog,'Continue').click();
 await dialog.getByText('Please confirm your acceptance of WA FuelWatch conditions of use:',{exact:true}).waitFor();
 assert.equal(await dialog.locator('ol > li').count(),2);
 assert.deepEqual(await dialog.locator('ol > li').allTextContents(),[
  'You may only use WA FuelWatch for personal, non-commercial purposes in your own Home Assistant installation.',
  'You agree to acknowledge data sourced from FuelWatch, Government of Western Australia and to keep the source link with the data - as FPA does.',
 ]);
 assert.match(await dialog.getByRole('link',{name:'FuelWatch conditions',exact:true}).getAttribute('href'),/wa\.gov\.au.*terms-and-conditions-of-use$/);
 assert.equal(await dialog.getByText(/^Tick the acknowledgement/).isVisible(),false);
 await dialog.locator('.standard-help').click();
 await dialog.getByText(/Read the linked supplier conditions before agreeing/).waitFor();
 await dialog.locator('.standard-help').click();
 await screenshot('wa-confirmation');
 await headerBack.click();
 assert.equal(await dialog.getByRole('checkbox',{name:/^(enabled|Enable routine updates)$/i,exact:true}).isChecked(),true);
 assert.deepEqual(await page.evaluate(()=>[providerFlow.confirmed,providerFlow.enabled]),[0,false]);
 await button(dialog,'Continue').click();
 await dialog.getByText(/^Please confirm your acceptance/).waitFor();
 await button(dialog,'Confirm').click();
 await dialog.getByRole('status').getByText(/Select I agree to comply/).waitFor();
 assert.equal(await page.evaluate(()=>providerFlow.confirmed),0);
 await dialog.getByRole('checkbox',{name:'I agree to comply with supplier terms and conditions',exact:true}).check();
 await button(dialog,'Confirm').click();
 await dialog.getByRole('checkbox',{name:/^(enabled|Enable routine updates)$/i,exact:true}).waitFor();
 assert.equal(await dialog.getByRole('status').getByText(/Select I agree to comply/).count(),0);
 assert.deepEqual(await page.evaluate(()=>[providerFlow.confirmed,providerFlow.enabled]),[1,false]);
 await button(dialog,'Cancel').click();await dialog.waitFor({state:'detached'});
 await button(sources.locator('[data-source-code=QLD]'),/^(Manage updates|Update management)$/).click();
 await button(dialog,'Connection & source use').click();
 await dialog.getByText('Please confirm your acceptance of '+policy.source+' conditions of use:',{exact:true}).waitFor();
 assert.equal(await dialog.locator('ol > li').innerText(),policy.acknowledgement.text);
 assert.equal(await dialog.getByRole('link',{name:'Provider conditions',exact:true}).getAttribute('href'),policy.licence_url);
}

async function testLocationsAndNationalStats({page,root,screenshot}){
 await page.evaluate(()=>{
  panel.catalog.test_locations=[{id:'border',label:'Albury–Wodonga border',latitude:-36.098,longitude:146.905}];
  const call=hass.callApi.bind(hass);
  hass.callApi=async(method,endpoint,body)=>{
   if(body?.operation==='catalog'){
    const catalog=await call(method,endpoint,body);
    return {...catalog,test_locations:panel.catalog.test_locations};
   }
   if(body?.operation==='monitors')return {...await call(method,endpoint,body),preview_only_providers:['WA']};
   if(body?.operation==='statistics_preview'){
    const stats=await call(method,endpoint,body);
    const row={...Object.values(stats.temporal_groups)[0].lowest,provider:'WA',station_name:'Test WA national extreme',price_exact:'1.001'};
    return {...stats,jurisdictions:['NSW','WA'],partial_sources:['WA'],scope:'Configured coverage',temporal_groups:{
     ...stats.temporal_groups,daily_locked:{count:1,lowest:row,highest:row},
    }};
   }
   return call(method,endpoint,body);
  };
 });
 await go(page,root,'locations');
 const locations=root.locator('#locations .test-locations');
 await button(locations,'Albury–Wodonga border').waitFor();
 await button(root.locator('#locations'),'Edit Locations').click();
 const manager=root.locator('#settings .location-management .test-locations');
 await manager.locator(':scope > summary').click();
 await button(manager,'Add test location').click();
 const dialog=root.getByRole('dialog');
 await dialog.getByLabel('Name',{exact:true}).fill('Offline border test');
 await button(dialog,'Move synthetic map pin').click();
 await button(dialog,'Save').click();
 assert.deepEqual(await page.evaluate(()=>{
  const key=panel.testLocationsKey(),saved=localStorage.getItem(key),user=panel.userId;
  panel.userId='different-synthetic-user';
  const isolated=panel.readTestLocations().every(point=>point.label!=='Offline border test');
  panel.userId=user;
  localStorage.setItem(key,'{');
  const corruptFallsBack=panel.readTestLocations().length===1;
  localStorage.setItem(key,saved);
  return [isolated,corruptFallsBack,panel.readTestLocations().length];
 }),[true,true,2]);
 await button(manager,'Edit test location Offline border test').click();
 await dialog.getByLabel('Name',{exact:true}).fill('Renamed border test');
 await button(dialog,'Save').click();
 await go(page,root,'locations');
 await button(locations,'Renamed border test').click();
 await active(page,root,'find');
 await page.waitForFunction(()=>!panel.busy&&panel.applied?.origin?.latitude===-36.12);
 assert.equal(await page.evaluate(()=>panel.defaultSearchHome().id),'home');
 await button(root.locator('#find'),'Change search').click();
 const selector=root.locator('#find').getByLabel('Test locations',{exact:true});
 const preferences=await page.evaluate(()=>[panel.fuel.value,panel.radius.value,panel.rank]);
 await screenshot('test-locations');
 await selector.selectOption({label:'Albury–Wodonga border'});
 await page.waitForFunction(()=>!panel.busy&&panel.applied?.origin?.latitude===-36.098);
 assert.deepEqual(await page.evaluate(()=>[panel.fuel.value,panel.radius.value,panel.rank]),preferences);
 assert.equal(await page.evaluate(()=>panel.defaultSearchHome().id),'home');
 await go(page,root,'locations');
 await button(root.locator('#locations'),'Edit Locations').click();
 if(!await manager.evaluate(node=>node.open))await manager.locator(':scope > summary').click();
 await button(manager,'Delete test location Renamed border test').click();
 await button(dialog,'Delete').click();
 await button(manager,'Restore defaults').click();
 await button(dialog,'Restore defaults').click();
 assert.equal(await button(manager,'Renamed border test').count(),0);
 await button(manager,'Albury–Wodonga border').waitFor();
 await go(page,root,'stats');
 await root.getByText('Fuel price extremes',{exact:true}).click();
 await root.getByText('Test WA national extreme',{exact:true}).waitFor();
 assert.match(await root.locator('.extrema-results').innerText(),/AU.*NSW, WA/);
 await screenshot('national-extrema');
}

async function distanceAppearance({page,root}){
 const colours=()=>page.evaluate(()=>{
  const style=selector=>getComputedStyle(panel.shadowRoot.querySelector(selector)).color;
  return [style('#overview .station-distance'),style('#overview .search-radius-colour'),style('#overview .card-price')];
 });
 const [distance,radius,price]=await colours();
 assert.equal(distance,'rgb(255, 179, 107)');
 assert.equal(distance,radius);
 await go(page,root,'settings');
 await root.locator('#settings .settings-category>summary').getByText('Appearance & display',{exact:true}).click();
 const picker=root.locator('#settings').getByLabel('Distance',{exact:true});
 await picker.fill('#8fd5ff');
 await button(root.locator('#settings'),'Save appearance').click();
 await root.getByText('Appearance saved.',{exact:true}).waitFor();
 await go(page,root,'home');
 await root.locator('#overview .station-distance').first().waitFor();
 assert.deepEqual(await colours(),['rgb(143, 213, 255)','rgb(143, 213, 255)',price]);
 await page.evaluate(()=>{panel.clear();panel.initialize();});
 await page.waitForFunction(()=>panel.ready&&panel.data&&!panel.busy);
 await root.locator('#overview .station-distance').first().waitFor();
 assert.deepEqual(await colours(),['rgb(143, 213, 255)','rgb(143, 213, 255)',price]);
 await root.locator('#overview .station-card-action').first().click();
 assert.equal(await root.locator('.station-dialog .distance-colour').evaluate(n=>getComputedStyle(n).color),'rgb(143, 213, 255)');
}

module.exports={ownerJourneys:[
 ['owner-navigation',navigationAndSpacing],['owner-favourites',favouriteActions],
 ['owner-sources',sourceHelpAndConfirmation],
],dev70Journeys:[['test-locations-statistics',testLocationsAndNationalStats],['distance-appearance',distanceAppearance]]};
