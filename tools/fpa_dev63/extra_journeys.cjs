const assert=require('node:assert/strict');
const {go,active,button}=require('./ui_journeys.cjs');

async function structural(page,root){
 assert.equal(await root.locator('a.ha-exit').count(),1,'Exactly one global Exit node');
 const current=(Number(/\.dev(\d+)/.exec(require('./test_ui.cjs').version)?.[1])>=76 || /^v?0\.2\.0b6/.test(require('./test_ui.cjs').version));
 const selected=await page.evaluate(()=>panel.section);
 const top=await root.locator('header').boundingBox(),exit=await root.locator('header .ha-exit').boundingBox();
 if(current&&selected!=='home'){assert.equal(exit,null,'Exit is available only on Home');}
 else{
 assert.ok(top&&exit&&exit.x+exit.width<=top.x+top.width+2&&exit.y>=top.y-2&&exit.y+exit.height<=top.y+top.height+2);
 assert.ok(exit.x>top.x+top.width/2,'Exit is on the right of branding');}
 const bad=await root.locator('button:visible,input:visible,select:visible,a:visible').evaluateAll(nodes=>nodes.filter(n=>{const r=n.getBoundingClientRect();return r.width>0&&(r.right>innerWidth+2||r.left< -2);}).map(n=>n.textContent||n.getAttribute('aria-label')));
 assert.deepEqual(bad,[],'No controls clipped horizontally');
 assert.equal(await root.locator('.header-back:visible').count(),selected==='home'?0:1);
}

async function places({page,root,screenshot}){
 await page.evaluate(()=>{
  const call=hass.callApi.bind(hass);window.placeSaves=[];window.flowDraft=null;
  hass.callWS=async()=>[{subentry_type:'saved_location',unique_id:'1',subentry_id:'fixture-place'}];
  hass.callApi=async(method,endpoint,payload)=>{
   if(endpoint.startsWith('config/config_entries/subentries/flow')){
    if(method==='DELETE')return {};
    if(endpoint.endsWith('/flow')){window.flowDraft={edit:!!payload.subentry_id};return {type:'menu',flow_id:'fixture-flow',menu_options:['map','manual','home']};}
    if(payload.next_step_id==='map')return {type:'form',flow_id:'fixture-flow',data_schema:[{name:'name',required:true,default:flowDraft.edit?'Weekend cabin':''},{name:'point',required:true,default:flowDraft.edit?{latitude:-34,longitude:151}:undefined}],errors:{}};
    if(payload.name&&payload.point){placeSaves.push(structuredClone(payload));return {type:'create_entry'};}
    throw Error('Unexpected native flow payload');
   }
   return call(method,endpoint,payload);
  };
 });
 await go(page,root,'locations');await structural(page,root);
 const locations=root.locator('#locations');await button(locations,'Edit Locations').click();
 const manager=root.locator('#settings .location-management');
 await manager.getByText('Saved places',{exact:true}).click();await button(manager,'Add place').click();
 let dialog=root.locator('dialog[open]');await button(dialog,'Choose on map').click();
 await dialog.locator('ha-locations-editor').waitFor();
 assert.equal(await dialog.getByText('Enter coordinates',{exact:true}).count(),0);
 assert.ok((await dialog.locator('ha-locations-editor').boundingBox()).height>=190);
 await button(dialog,'Save place').click();
 await dialog.getByText('Place NOT saved — please enter a place name before saving.',{exact:true}).waitFor();
 assert.equal(await page.evaluate(()=>placeSaves.length),0);
 await dialog.locator('input[name=name]').fill('Independent saved place');
 await button(dialog,'Move synthetic map pin').click();
 assert.equal(await page.evaluate(()=>panel.origin.value),'home','Map draft cannot change the active search');
 await screenshot('saved-place-add');
 await button(dialog,'Save place').click();await dialog.waitFor({state:'detached'});
 assert.deepEqual(await page.evaluate(()=>placeSaves),[{name:'Independent saved place',point:{latitude:-36.12,longitude:146.78}}]);
 await button(manager,'Edit place Weekend cabin').click();dialog=root.locator('dialog[open]');await button(dialog,'Choose on map').click();
 assert.equal(await dialog.locator('input[name=name]').inputValue(),'Weekend cabin');
 await button(dialog,'Move synthetic map pin').click();await screenshot('saved-place-edit');
 await button(dialog,'Cancel').click();
 if((Number(/\.dev(\d+)/.exec(require('./test_ui.cjs').version)?.[1])>=76 || /^v?0\.2\.0b6/.test(require('./test_ui.cjs').version)))await button(dialog,'Discard changes').click();
 await dialog.waitFor({state:'detached'});
 assert.equal(await page.evaluate(()=>placeSaves.length),1);assert.equal(await page.evaluate(()=>panel.origin.value),'home');
 await go(page,root,'locations');await structural(page,root);
 await page.evaluate(async()=>{
  const f=(id,code,fuel)=>({id,name:code,identity:['NSW','NSW',code,fuel,fuel],retention_days:90});
  monitors.favourites=[f('a','Mobil Ballina','premium_diesel'),f('b','Metro Ballina','premium_diesel'),f('c','Mobil Ballina','u91')];
  monitors.values.favourites={a:{current:null,location:{latitude:-28.86,longitude:153.56,station_name:'Mobil Ballina'}},b:{current:null,location:{latitude:-28.85,longitude:153.55,station_name:'Metro Ballina'}},c:{current:null,location:{latitude:-28.86,longitude:153.56,station_name:'Mobil Ballina'}}};monitors.revision++;await panel.refreshMonitors();
 });
 const choices=locations.locator('.location-alternatives');assert.equal(await choices.getByRole('button').count(),2);
 assert.equal(await choices.getByRole('heading').innerText(),'Favourite stations (2)');
 assert.doesNotMatch(await choices.innerText(),/search locations from|3 of 5/);
 await screenshot('locations-favourites');await button(choices,'Mobil Ballina').click();await active(page,root,'find');
 assert.equal(await page.evaluate(()=>panel.favouriteOriginLabel),'Mobil Ballina');
 assert.deepEqual(await page.evaluate(()=>monitors.favourites.map(f=>f.identity[4])),['premium_diesel','premium_diesel','u91']);
}

async function safetySettings({page,root,screenshot}){
 await page.evaluate(()=>{
  const call=hass.callApi.bind(hass);window.safetySaves=[];window.personal={version:1,limit:64,warning_percent:80,critical_percent:95};
  hass.callApi=async(method,endpoint,payload)=>{
   if(/^(fuel_prices_au|fuel_prices_atlas)\/request_safety$/.test(endpoint)){
    if(payload.operation==='save'){safetySaves.push(payload.settings);personal=payload.settings;}
    return {providers:[{provider:'VIC',settings:personal,effective_limit:personal.limit,used:52,remaining:Math.max(0,personal.limit-52),fpa_ceiling:64,original_ceiling:64,level:'warning'}]};
   }
   return call(method,endpoint,payload);
  };
 });
 await go(page,root,'settings');await root.locator('#settings>.settings-category>summary').getByText('Manage sources',{exact:true}).click();
 const limits=root.locator('.request-safety');await limits.locator(':scope>summary').click();
 await limits.getByRole('spinbutton',{name:'Personal request limit',exact:true}).waitFor();
 await structural(page,root);await limits.scrollIntoViewIfNeeded();await screenshot('request-limits');
 await limits.getByRole('spinbutton',{name:'Personal request limit',exact:true}).fill('65');await button(limits,'Save request limits').click();
 assert.equal(await page.evaluate(()=>safetySaves.length),0);
 await limits.getByRole('spinbutton',{name:'Personal request limit',exact:true}).fill('60');await button(limits,'Save request limits').click();
 await page.waitForFunction(()=>safetySaves.length===1);
 assert.equal(await page.evaluate(()=>personal.limit),60);
}

async function visualStates({page,root,profile,screenshot}){
 await structural(page,root);
 const colours=await root.locator('.card-price').first().evaluate(n=>({actual:getComputedStyle(n).color,token:getComputedStyle(n).getPropertyValue('--station-price-colour').trim()}));
 assert.equal(colours.actual,'rgb(255, 225, 107)',JSON.stringify(colours));
 await go(page,root,'find');await root.locator('#find').getByRole('button',{name:/^Change search$/i}).click();
 assert.equal(await page.evaluate(()=>panel.shadowRoot.activeElement===panel.origin),false);
 assert.equal(await root.locator('#find option').filter({hasText:'Public test'}).count(),0);
 assert.deepEqual(await page.evaluate(()=>[getComputedStyle(panel.fuel).color,getComputedStyle(panel.radius).color]),await root.locator('#find .search-order-row').evaluate((_,dummy)=>[getComputedStyle(panel.shadowRoot.querySelector('#find .search-fuel-colour:not(select)')).color,getComputedStyle(panel.shadowRoot.querySelector('#find .search-radius-colour:not(input)')).color]));
 await screenshot('search-editor');
 await go(page,root,'settings');await root.locator('#settings>.settings-category>summary').getByText('Navigation preferences',{exact:true}).click();
 assert.equal(await root.getByRole('button',{name:'Back',exact:true}).count(),1);
 assert.equal(await root.locator('.navigation-category .category-toolbar summary').textContent(),'Help');
 await structural(page,root);await screenshot('navigation-preferences');
 await button(root.locator('header'),'Back').click();
 await root.locator('#settings>.settings-category>summary').getByText('Appearance & display',{exact:true}).click();
 for(const label of ['Station name','Fuel price','Distance','Station border'])assert.equal(await root.getByLabel(label,{exact:true}).count(),1);
 assert.equal(await root.getByLabel('ACT station border',{exact:true}).isVisible(),false);
 assert.equal(Math.round((await root.locator('.home-highlight-setting input').boundingBox()).height),18);
 await structural(page,root);await screenshot('appearance-controls');
 // Browser zone deliberately differs from the HA configuration for the whole suite.
 const stamp=await page.evaluate(()=>panel.presentation().instant('2026-11-18T15:08:00Z'));
 assert.match(stamp,/19 Nov 2026/);assert.match(stamp,/2:08:00\s*am/i);
 await page.evaluate(()=>{hass.locale.time_format='24';});
 // The HA user's 24-hour preference applies to the same instant, with seconds.
 assert.match(await page.evaluate(()=>panel.presentation().instant('2026-11-18T15:08:00Z')),/0?2:08:00/);
 await page.evaluate(()=>{hass.locale.time_zone='local';});
 assert.match(await page.evaluate(()=>panel.presentation().instant('2026-11-18T15:08:00Z')),/0?7:08:00/);
 await page.evaluate(()=>{hass.locale.time_zone='server';});
 assert.match(await page.evaluate(()=>panel.presentation().instant('2026-11-18T15:08:00Z')),/0?2:08:00/);
 await page.evaluate(()=>{hass.locale.time_format='12';});
 await go(page,root,'home');
 await page.evaluate(()=>{
  panel.style.setProperty('--primary-background-color','#fafafa');
  panel.style.setProperty('--card-background-color','#ffffff');
  panel.style.setProperty('--primary-text-color','#202020');
  panel.style.setProperty('--secondary-text-color','#555555');
  panel.style.background='#fafafa';document.body.style.background='#fafafa';
  panel.applyAppearance(panel.appearance||{});panel.applySectionColours();
 });
 assert.equal(await root.locator('.card-price').first().evaluate(n=>getComputedStyle(n).color),'rgb(121, 87, 0)');
 await structural(page,root);await screenshot('light-overview');
 await page.evaluate(()=>document.documentElement.style.fontSize='20px');
 await structural(page,root);await screenshot('scaled-overview');
}

module.exports={extra:[['saved-place-origin',places],['request-safety',safetySettings],['visual-states',visualStates]]};
