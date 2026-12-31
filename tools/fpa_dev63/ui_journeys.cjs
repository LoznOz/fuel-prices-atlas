/* Observable readiness and independent offline UI journeys. No browser globals
 * may be captured by functions serialized through page.evaluate/waitForFunction. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {assertSettingsOverview}=require('./settings_assertions.cjs');
const button=(root,name)=>root.getByRole('button',{name,exact:true});
const link=(root,name)=>root.getByRole('link',{name,exact:true});
function step(page,name,section,selector){page.fpaStep={name,expectedSection:section,selector};}
function sectionReady(id){
 return panel.ready&&panel.section===id&&!panel.sectionBackPending&&
  (id==='home'?!panel.overview.hidden:!panel.pages[id].hidden)&&
  Object.entries(panel.pages).every(([key,node])=>node.hidden===(key!==id));
}
function searchReady({section,rank,origin,count}){
 return panel.section===section&&panel.ready&&!panel.busy&&!!panel.data&&
  !panel.favouritesSelected&&!!panel.searchKeyForResults()&&
  panel.appliedKey===panel.searchKeyForResults()&&panel.appliedRank===panel.rank&&
  (!rank||panel.rank===rank)&&(!origin||panel.origin.value===origin)&&
  panel.rows.length>0&&(count===undefined||panel.rows.length===count);
}
async function active(page,root,id){
 page.fpaStep={...page.fpaStep,expectedSection:id};
 await page.waitForFunction(sectionReady,id);
 await root.locator(id==='home'?'#overview':'#'+id).waitFor({state:'visible'});
}
async function go(page,root,id){
 step(page,'Navigate to '+id,id,id==='home'?'#overview':'#'+id);
 // Explicit setup route to the menu; the destination uses the visible menu link.
 if(await page.evaluate(()=>panel.section)!=='home')await page.evaluate(()=>panel.showSection('home'));
 await active(page,root,'home');
 if(id!=='home')await link(root,{find:'Find fuel',locations:'Locations',stats:'Stats',settings:'Settings'}[id]).click();
 await active(page,root,id);
 if(id==='locations')await page.waitForFunction(()=>activeOperations.every(c=>c.operation!=='catalog'));
}
async function results(page,root,section,options={}){
 step(page,'Wait for applied search results',section,section==='home'?'#overview .overview-results':'#find .results[aria-label="Eligible stations"]');
 await active(page,root,section);
 await page.waitForFunction(searchReady,{section,...options});
 const scope=root.locator(section==='home'?'#overview .overview-results':'#find .results[aria-label="Eligible stations"]');
 await scope.locator('.compact-station:visible').first().waitFor();
 if(options.count!==undefined)assert.equal(await scope.locator('.compact-station:visible').count(),options.count);
 return scope;
}
async function favouritesReady(page,root){
 step(page,'Load selected Favourite results','find','#find .compact-station');
 await active(page,root,'find');
 await page.waitForFunction(()=>panel.favouritesSelected&&panel.monitorData?.favourites.length===1&&!panel.monitorRequest&&panel.monitorData.values.favourites.fixed.current);
 assert.equal(await button(root.locator('#find'),'Favourites').getAttribute('aria-pressed'),'true');
 await root.locator('#find .compact-station:visible').first().waitFor();
}
async function closeDetails(root){
 const dialog=root.locator('.station-dialog');
 await dialog.getByRole('button',{name:'Back',exact:true}).or(dialog.getByRole('link',{name:'Exit',exact:true})).press('Escape');await dialog.waitFor({state:'detached'});
}
async function gestures(page,root,scope,section){
 step(page,'Station gestures and navigation apps',section,'.compact-station .station-card-action');
 await active(page,root,section);
 const card=scope.locator('.compact-station:visible').first();await card.waitFor();
 const arrow=card.locator('a.directions-button:visible'),body=card.locator('.station-card-action:visible');
 const name=await card.locator('h3').innerText();assert.equal(name,'Example Fuel 1');
 const before=await page.evaluate(()=>handoffs.length);
 await arrow.tap();assert.equal(await page.evaluate(()=>handoffs.length),before+1);assert.equal(await root.locator('.station-dialog').count(),0);
 await body.tap({position:{x:20,y:20}});const dialog=root.locator('.station-dialog');await dialog.waitFor();
 assert.equal(await dialog.locator('h2').innerText(),name);assert.equal(await dialog.locator('a[href^="tel:"]').count(),1);
 assert.doesNotMatch(await dialog.innerText(),/Provisional price|Availability unconfirmed|Reported price - check/);
 assert.match(await dialog.locator('.station-time').innerText(),/Time zone inferred/i);
 const advanced=dialog.locator('details').filter({hasText:'Source details & diagnostics'}).first();
 await advanced.locator(':scope>summary').click();
 assert.match(await advanced.innerText(),/UTC inferred|Cache retrieval timestamp/);
 assert.match(await advanced.innerText(),/Fuel availability/);
 assert.doesNotMatch(await advanced.innerText(),/event meaning unknown|Provisional price interpretation|Live pump price & availability are not confirmed/);
 await advanced.locator(':scope>summary').click();
 await closeDetails(root);
 // Wait for the application's hold-ready marker, not a guessed sleep interval.
 await body.scrollIntoViewIfNeeded();const box=await body.boundingBox();assert.ok(box,'Visible card must have a hit box');
 await page.mouse.move(box.x+20,box.y+20);await page.mouse.down();
 try{await page.waitForFunction(()=>panel.cardPress?.action?.dataset.hold==='ready');}finally{await page.mouse.up();}
 assert.equal(await page.evaluate(()=>handoffs.length),before+2);assert.equal(await root.locator('.station-dialog').count(),0);
 await arrow.click();await arrow.focus();await page.keyboard.press('Enter');assert.equal(await page.evaluate(()=>handoffs.length),before+4);
 for(const app of ['waze','apple']){
  await page.evaluate(app=>panel.setNavigationProvider(app),app);await arrow.tap();
  const url=new URL(await page.evaluate(()=>handoffs.at(-1)));
  assert.equal(url.hostname,app==='waze'?'waze.com':'maps.apple.com');assert.ok(!url.searchParams.has('origin'));
 }
 await page.evaluate(()=>panel.setNavigationProvider('google'));
}
async function seedFavourite(page){
 await page.evaluate(()=>{
  const f={id:'fixed',name:rows[0].station_name,identity:['NSW','NSW',rows[0].station_code,'U91','u91'],retention_days:28};
  monitors.favourites=[f];monitors.revision++;
  monitors.values.favourites.fixed={current:rows[0],history_revision:3,points:[
   {at:new Date(Date.now()-30000).toISOString(),price:'1.719',kind:'price',temporal_class:'current'},
   {at:new Date(Date.now()-20000).toISOString(),price:null,kind:'gap',temporal_class:'unavailable'},
   {at:new Date(Date.now()-10000).toISOString(),price:'1.739',kind:'price',temporal_class:'current'},
  ]};window.holdHistory=true;
 });
}
async function searchJourney({page,root,profile,screenshot}){
 step(page,'Overview responsive initial count','home','#overview .compact-station');
 const overview=root.locator('#overview');await results(page,root,'home',{count:profile.initial,origin:'home'});
 const navigation=root.locator('header');
 const exit=root.locator('header .ha-exit');
 assert.equal(await exit.getAttribute('href'),'/');
 assert.equal(await button(navigation,'Back').isVisible(),false);
 await button(overview,'Favourites').tap();
 await page.waitForFunction(()=>!!panel.monitorData&&!panel.monitorRequest&&panel.favouritesSelected);
 assert.deepEqual(await page.evaluate(()=>panel.monitorData.favourites),[]);
 assert.equal(await button(overview,'Favourites').getAttribute('aria-pressed'),'true');
 await overview.getByText('No favourites yet. Add a station and fuel from station details.',{exact:true}).waitFor();
 assert.equal(await overview.locator('.compact-station:visible').count(),0);
 if(await page.evaluate(()=>(/\.dev(?:7[2-9]|[89][0-9]|[1-9][0-9]{2,})(?:\+|$)/.test(panel.catalog.integration_version)||/^v?0\.2\.0b6/.test(panel.catalog.integration_version)))){
  assert.equal(await overview.locator('.overview-location').isVisible(),false);
  const order=overview.getByRole('group',{name:'Overview station order'});
  const editLabel=await page.evaluate(()=>(Number(/\.dev(\d+)/.exec(panel.catalog.integration_version)?.[1])>=73 || /^v?0\.2\.0b6/.test(panel.catalog.integration_version))?'Edit search':'Change');
  assert.deepEqual(await order.getByRole('button').allTextContents(),['Cheapest','Nearest','Favourites',editLabel]);
 }
 assert.equal(await page.evaluate(()=>panel.overviewFavouriteResults.hidden),false);
 await button(overview,'Nearest').tap();await results(page,root,'home',{rank:'nearest',count:profile.initial});
 step(page,'Responsive paging and unique complete results','home','#overview .compact-station');
 await button(overview,'More stations').click();await results(page,root,'home',{count:profile.initial+profile.more});
 for(let guard=0;await button(overview,'More stations').isVisible();guard++){
  assert.ok(guard<23,'Paging must terminate');const old=await page.evaluate(()=>panel.rows.length);
  await button(overview,'More stations').click();await page.waitForFunction(old=>!panel.busy&&panel.rows.length>old,old);
 }
 await results(page,root,'home',{count:23});assert.equal(await page.evaluate(()=>new Set(panel.rows.map(r=>r.station_code)).size),23);
 await gestures(page,root,overview,'home');await screenshot('overview');
 await go(page,root,'find');const grid=await results(page,root,'find',{count:23});await gestures(page,root,grid,'find');
 step(page,'Section Back returns to Overview','home','.header-back');
 const back=button(navigation,'Back');
 const backBox=await back.boundingBox(),exitBox=await exit.boundingBox();
 if((Number(/\.dev(\d+)/.exec(require('./test_ui.cjs').version)?.[1])>=76 || /^v?0\.2\.0b6/.test(require('./test_ui.cjs').version))){assert(backBox);assert.equal(exitBox,null);}
 else{
 assert.ok(backBox&&exitBox&&Math.abs(backBox.y-exitBox.y)<2&&Math.abs(backBox.height-exitBox.height)<2&&exitBox.x>=backBox.x+backBox.width,'Back sits immediately left of Exit at equal height');}
 if(await page.evaluate(()=>(/\.dev(?:7[2-9]|[89][0-9]|[1-9][0-9]{2,})(?:\+|$)/.test(panel.catalog.integration_version)||/^v?0\.2\.0b6/.test(panel.catalog.integration_version)))){
  await back.click();
  await overview.getByRole('button',{name:/^(Change(?: search)?|Edit search)$/,exact:true}).click();
  await page.waitForFunction(()=>panel.section==='find'&&panel.editor.open);
  assert.equal(await root.locator('#find').getByRole('button',{name:/^(Change(?: search)?|Edit search)$/,exact:true}).count(),(Number(/\.dev(\d+)/.exec(require('./test_ui.cjs').version)?.[1])>=74 || /^v?0\.2\.0b6/.test(require('./test_ui.cjs').version))?1:0);
 }
 await back.click();await active(page,root,'home');
 assert.equal(await button(navigation,'Back').isVisible(),false);
 return async()=>{
  step(page,'Exit FPA opens Home Assistant','home','a.ha-exit');
  await Promise.all([page.waitForURL(new URL('/',page.url()).href),exit.click()]);
  await page.getByRole('heading',{name:'Synthetic Home Assistant',exact:true}).waitFor();
 };
}
async function favouritesStatsJourney({page,root,screenshot}){
 await seedFavourite(page);await go(page,root,'find');
 await button(root.locator('#find'),'Favourites').click();await favouritesReady(page,root);await gestures(page,root,root.locator('#find'),'find');
 if(await page.evaluate(()=>(/\.dev(?:7[2-9]|[89][0-9]|[1-9][0-9]{2,})(?:\+|$)/.test(panel.catalog.integration_version)||/^v?0\.2\.0b6/.test(panel.catalog.integration_version)))){
  const fuel=await page.evaluate(()=>panel.fuelLabel(monitors.favourites[0].identity[4]));
  assert.equal(await root.locator('#find .station-grid-label:visible').innerText(),fuel);
 }else assert.equal(await root.locator('#find .station-grid-label:visible').count(),0);
 const distance=await root.locator('#find .station-distance:visible').innerText();assert.match(distance,/km|m/);
 step(page,'Favourite distances follow valid and incomplete locations','find','#find .station-distance');
 await page.evaluate(()=>{panel.selectSearchOrigin('coordinates');panel.lat.value='-33.7';panel.lon.value='151.0';panel.renderMonitors();});
 assert.notEqual(await root.locator('#find .station-distance:visible').innerText(),distance);
 await page.evaluate(()=>{panel.lat.value='';panel.lon.value='';panel.renderMonitors();});assert.equal(await root.locator('#find .station-distance:visible').count(),0);
 await page.evaluate(()=>panel.selectSearchOrigin('home'));
 await page.evaluate(async()=>{monitors.values.favourites.fixed.current=null;monitors.values.favourites.fixed.status='fuel_reported_unavailable';monitors.revision++;await panel.refreshMonitors();});
 await root.locator('#find').getByText('Fuel reported unavailable',{exact:true}).waitFor();assert.match(await root.locator('#find .station-grid-label:visible').innerText(),/Example Fuel 1/);
 await page.evaluate(async()=>{monitors.values.favourites.fixed.current=rows[0];monitors.values.favourites.fixed.status='available';monitors.revision++;await panel.refreshMonitors();});
 await favouritesReady(page,root);await go(page,root,'stats');
 step(page,'Stats primary cards remain usable while history is held','stats','#stats .stats-section');
 await page.waitForFunction(()=>!!panel.monitorData&&!panel.monitorRequest&&historyWaiters.length>0);
 const sections=root.locator('#stats .stats-section');
 assert.deepEqual(await sections.locator(':scope>summary').allTextContents(),['Favourites','Price monitor','Favourite price history','Fuel price extremes','Provider API activity']);
 assert.deepEqual(await sections.evaluateAll(nodes=>nodes.map(n=>n.open)),[true,true,false,false,false]);
 assert.equal(await sections.nth(0).evaluate(n=>getComputedStyle(n).borderBottomWidth),'0px');
 assert.equal(await sections.nth(1).evaluate(n=>getComputedStyle(n).borderBottomStyle),'solid');
 assert.equal(await root.locator('#stats .history-graph').count(),0);
 assert.equal(await page.evaluate(()=>calls.filter(c=>c.operation==='statistics_preview').length),0);
 await gestures(page,root,sections.nth(0),'stats');await gestures(page,root,sections.nth(1),'stats');
 const favouriteCard=await sections.nth(0).locator('.compact-station').first().boundingBox();
 const actions=await sections.nth(0).locator('.stats-favourite-actions').boundingBox();
 assert.ok(actions.y-(favouriteCard.y+favouriteCard.height)>=6,'Favourite actions are spaced from their cards');
 const monitor=sections.nth(1).locator('.monitor-group').first();
 assert.ok(parseFloat(await monitor.evaluate(n=>getComputedStyle(n).marginBlockEnd))>=6);
 await screenshot('stats');
 step(page,'Released history and gap graph','stats','#stats .history-graph');
 await page.evaluate(()=>releaseHistory());
 await page.waitForFunction(()=>panel.historyData?.revision===panel.monitorData?.revision&&activeOperations.every(c=>c.operation!=='monitor_history'));
 await sections.nth(2).locator(':scope>summary').click();await root.locator('#stats .history-graph circle').first().waitFor();
 assert.equal(await root.locator('#stats .history-gap').count(),1);
 const graph=root.locator('#stats .history-graph');
 assert.equal(await graph.locator('.history-details').getAttribute('open'),null);
 await graph.locator('[role=button]').first().focus();await page.keyboard.press('Enter');
 assert.match(await graph.locator('.history-tooltip').innerText(),/Example Fuel 1.*AUD\/L/);
 await graph.getByLabel('Observation details',{exact:true}).selectOption({index:1});
 await graph.scrollIntoViewIfNeeded();await screenshot('history-observation');await graph.locator('.history-details>summary').click();await graph.scrollIntoViewIfNeeded();await screenshot('history');
 step(page,'Current and delayed extrema and cache reuse','stats','#stats .stats-section');
 await sections.nth(3).locator(':scope>summary').click();const prices=sections.nth(3);
 await button(prices,'Show prices').click();await prices.getByText('Lowest',{exact:true}).waitFor();
 assert.equal(await page.evaluate(()=>calls.filter(c=>c.operation==='statistics_preview').length),1);
 // An equivalent selected monitor snapshot must avoid another preview search.
 await page.evaluate(()=>{
  const selection={fuel:panel.fuel.value,jurisdiction:'AU'};
  const delayed={...rows[0],price_exact:'1.299',freshness:{publication_delayed:true},temporal:{publication_delay_hours:24}};
  monitors.values.statistics={selection,jurisdictions:['NSW'],temporal_groups:{current:{count:23,lowest:rows[0],highest:rows.at(-1)},delayed_24h:{count:1,lowest:delayed,highest:delayed}}};
 });
 await button(prices,'Show prices').click();await prices.locator('.card-delay').filter({hasText:'24h delayed'}).first().waitFor();
 assert.equal(await prices.getByText('Lowest',{exact:true}).count(),1);assert.equal(await prices.getByText('Highest',{exact:true}).count(),1);
 assert.equal(await page.evaluate(()=>calls.filter(c=>c.operation==='statistics_preview').length),1);
 const delayedChip=prices.locator('.extrema-results .card-delay').filter({hasText:'24h delayed'});
 assert.equal(await delayedChip.evaluate(n=>getComputedStyle(n).color),'rgb(255, 130, 124)');
 const nonOverlapping=await delayedChip.evaluate(badge=>{
  const price=badge.previousElementSibling.getBoundingClientRect();
  const delay=badge.getBoundingClientRect();
  const directions=badge.nextElementSibling.querySelector('a,button').getBoundingClientRect();
  return delay.top>=price.bottom && delay.right<=directions.left;
 });
 assert.equal(nonOverlapping,true,'Extrema price, delay badge and directions do not overlap');
 assert.match(await prices.locator('.extrema-results').innerText(),/Most current available prices.*24-hour delay/);
 const showBox=await button(prices,'Show prices').boundingBox(),resultBox=await prices.locator('.extrema-results').boundingBox();
 assert.ok(showBox.y-(resultBox.y+resultBox.height)>=6);
 assert.equal(await prices.getByRole('combobox').first().evaluate(n=>getComputedStyle(n).appearance),'none');
 await prices.scrollIntoViewIfNeeded();await screenshot('extrema');
}
async function settingsLocationsJourney({page,root,screenshot}){
 await go(page,root,'settings');step(page,'Six Settings categories and Appearance','settings','#settings>.settings-category');
 await assertSettingsOverview(page,root);
 assert.equal(await root.locator('#settings > .order-help').isVisible(),false);const categories=root.locator('#settings>.settings-category');
 const diagnostics=categories.nth(5);
 assert.equal(await diagnostics.locator(':scope > .category-help-text ul li').count(),3);
 assert.match(await diagnostics.locator(':scope > .category-help-text a').getAttribute('href'),/DIAGNOSTICS_AND_SUPPORT\.md$/);
 await categories.nth(2).locator(':scope>summary').click();await page.waitForFunction(()=>!!panel.activeSettingsCategory);
 assert.equal(await root.locator('#settings>.settings-category:visible').count(),1);
 await root.locator('#settings summary').filter({hasText:/^Section colours$/}).click();await button(root,'Reset section colours').click();await screenshot('appearance');
 // Exercise the user-visible return control rather than invoking its method.
 await button(root.locator('header'),'Back').click();await assertSettingsOverview(page,root);await screenshot('settings');
 assert.equal(await root.locator('#settings').getByRole('button',{name:'Manual Coordinates',exact:true,includeHidden:true}).count(),0);
 await backupSettingsJourney(page,root,screenshot);
 await go(page,root,'locations');step(page,'Ordinary locations do not expose coordinate entry','locations','.location-choices');
 assert.equal(await root.locator('#locations').getByText('Manual Coordinates',{exact:true}).count(),0);
 assert.equal(await root.locator('#locations .location-settings').count(),0);
 assert.equal(await button(root.locator('#locations'),'Home').getAttribute('aria-pressed'),'true');
 assert.equal(await button(root.locator('#locations'),'My location').getAttribute('aria-pressed'),'false');
 // Recover through the actual Locations Home action, not a rank click with an invalid origin.
 await go(page,root,'locations');await button(root.locator('#locations'),'Home').click();
 await results(page,root,'find',{origin:'home'});assert.equal(await page.evaluate(()=>panel.manualCoordinates),false);
 await go(page,root,'stats');step(page,'Collapsed local provider accounting','stats','#stats>.usage-section');
 const activity=root.locator('#stats>.usage-section');assert.equal(await activity.getAttribute('open'),null);
 const reads=await page.evaluate(()=>calls.filter(c=>c.operation==='api_usage').length);assert.equal(reads,0);
 await activity.locator(':scope>summary').click();await activity.locator('.usage-metrics').waitFor();
 await page.waitForFunction(()=>activeOperations.every(c=>c.operation!=='api_usage'));
 assert.equal(await page.evaluate(()=>calls.filter(c=>c.operation==='api_usage').length),reads+1);
 assert.deepEqual(await activity.locator('.usage-metrics span').allTextContents(),['API requests','Recorded HTTP responses','Price publications']);
 assert.deepEqual(await activity.locator('.usage-metrics strong').allTextContents(),['0','0','0']);
 assert.deepEqual(await activity.locator('.usage-lines dt').allTextContents(),['API requests today:','This month:','Last 28 calendar days:','HTTP success responses:','HTTP error responses:','No response recorded:']);
 assert.equal(await activity.locator('.usage-lines>div').evaluateAll(rows=>rows.every((row,i)=>!i||row.getBoundingClientRect().top>rows[i-1].getBoundingClientRect().top)),true);
 assert.equal(await activity.locator('.usage-lines>div').evaluateAll(rows=>rows.every(row=>{
  const [label,value]=[...row.children].map(n=>getComputedStyle(n));
  return ['fontFamily','fontSize','fontWeight','lineHeight','color'].every(key=>label[key]===value[key]);
 })),true);
 await activity.locator(':scope>summary').click();await activity.locator(':scope>summary').click();
 assert.equal(await page.evaluate(()=>calls.filter(c=>c.operation==='api_usage').length),reads+1);
 assert.equal(await root.locator('#settings>.settings-category:visible').count(),0);await activity.locator('.usage-lines').last().scrollIntoViewIfNeeded();await screenshot('activity');
}
async function backupSettingsJourney(page,root,screenshot){
 step(page,'Download portable YAML and review before confirming a restore','settings','.backup-settings');
 const backup=root.locator('#settings .backup-settings');
 await backup.locator(':scope>summary').click();
 await backup.locator('.category-help summary').click();
 assert.equal(await backup.locator('.category-help-text ol li').count(),3);
 assert.match(await backup.locator('.category-help-text a').getAttribute('href'),/SETTINGS_BACKUP\.md$/);
 await backup.locator('.category-help summary').click();
 assert.equal(await button(backup,'Save FPA settings (YAML)').evaluate(n=>getComputedStyle(n).color),'rgb(255, 225, 107)');
 const [download]=await Promise.all([page.waitForEvent('download'),button(backup,'Save FPA settings (YAML)').click()]);
 assert.match(download.suggestedFilename(),/^\d{8}_\d{4}_fpa_settings\.yaml$/);
 const exported=await download.path();
 assert.match(fs.readFileSync(exported,'utf8'),/^format: fpa.settings/m);
 const apply=button(backup,'Apply restore');assert.equal(await apply.isEnabled(),false);
 await backup.getByLabel('YAML settings file').setInputFiles(exported);
 await button(backup,'Preview restore').click();
 await backup.getByText('Review the changes and confirm to apply.',{exact:true}).waitFor();
 assert.match(await backup.locator('.restore-preview').textContent(),/Browser preferences · Replace/);
 assert.equal(await backup.locator('pre').count(),0);
 assert.deepEqual(await backup.locator('.backup-actions button').allTextContents(),['Preview restore','Apply restore','Cancel restore']);
 assert.deepEqual(await page.evaluate(()=>backupRequests.map(row=>row.operation)),['export','preview']);
 await screenshot('settings-backup-preview');
 await button(backup,'Cancel restore').click();
 assert.equal(await apply.isEnabled(),false);
 assert.deepEqual(await page.evaluate(()=>backupRequests.map(row=>row.operation)),['export','preview']);
 await backup.getByLabel('YAML settings file').setInputFiles(exported);
 await button(backup,'Preview restore').click();
 await backup.getByText('Review the changes and confirm to apply.',{exact:true}).waitFor();
 page.once('dialog',dialog=>dialog.dismiss());await apply.click();
 assert.deepEqual(await page.evaluate(()=>backupRequests.map(row=>row.operation)),['export','preview','preview']);
 page.once('dialog',dialog=>dialog.accept());await apply.click();
 await backup.getByText('Home Assistant settings and browser preferences restored.',{exact:true}).waitFor();
 assert.deepEqual(await page.evaluate(()=>backupRequests.map(row=>row.operation)),['export','preview','preview','apply']);
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem(panel.navKey)).preferred),'waze');
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem(panel.sectionColourKey())).stats),'#227755');
 assert.equal(await page.evaluate(()=>localStorage.getItem(panel.helpKey('stats'))),'true');
 assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem(panel.searchKey())).radius),9);
}
async function detailsNoticesJourney({page,root,policy,screenshot}){
 await go(page,root,'find');const grid=await results(page,root,'find',{origin:'home'});
 step(page,'Station details from active search grid','find','#find .results[aria-label="Eligible stations"] .station-card-action');
 const card=grid.locator('.compact-station:visible').first();await card.locator('.station-card-action:visible').click({position:{x:20,y:20}});
 await root.locator('.station-dialog').waitFor();assert.equal(await root.locator('.station-dialog h2').innerText(),await card.locator('h3').innerText());
 const dialog=root.locator('.station-dialog');
 const back=dialog.getByRole('button',{name:'Back',exact:true});
 const exit=dialog.getByRole('link',{name:'Exit',exact:true});
 if(await back.count()){
  assert.equal(await exit.count(),0);
  assert.ok((await back.boundingBox()).width>=44);
  assert.ok((await back.boundingBox()).height>=44);
 }else{
  assert.equal(await exit.count(),1);
  assert.equal(await exit.getAttribute('href'),'/');
  assert.ok((await exit.boundingBox()).height>=44);
 }
 assert.match(await dialog.locator('.station-time').innerText(),/Prices 1 Nov 2026, 10:00:00\s*am/i);
 assert.equal(await dialog.locator('.station-time small').innerText(),'Time zone inferred');
 assert.match(await dialog.locator('.station-address').innerText(),/Authored Albury fixture, NSW, Australia/);
 assert.equal(await dialog.locator('.station-address + .station-phone a').getAttribute('href'),'tel:+61255500100');
 const addressCases=await page.evaluate(()=>[
  panel.stationAddress({address:'9 Example Rd, Albury NSW 2640, Australia',geographical_jurisdiction:'NSW'}),
  panel.stationAddress({address:'9 Example Rd, Canberra',provider:'NSW',geographical_jurisdiction:'ACT'}),
  panel.stationAddress({address:'9 Example Rd',provider:'NSW',geographical_jurisdiction:null}),
  panel.stationAddress({address:' ',provider:'QLD'})
 ]);
 assert.deepEqual(addressCases,['9 Example Rd, Albury NSW 2640, Australia','9 Example Rd, Canberra, ACT, Australia',(await page.evaluate(()=>(Number(/\.dev(\d+)/.exec(panel.catalog.integration_version)?.[1])>=73 || /^v?0\.2\.0b6/.test(panel.catalog.integration_version)))?'9 Example Rd':'9 Example Rd, Australia'),'Address not supplied']);
 assert.match(await root.locator('.station-dialog > details > summary').textContent(),/^Station source details & diagnostics$/i);
 await screenshot('details');await closeDetails(root);
 await page.evaluate(()=>panel.openStationDetails({...rows[0],availability:'not_provided',interpretation:'provisional'},panel.shadowRoot.querySelector('#find .station-card-action')));
 const evidence=dialog.locator('details').filter({hasText:'Station source details & diagnostics'}).first();
 await evidence.locator(':scope>summary').click();
 assert.match(await evidence.innerText(),/Fuel availability\s+Not reported/);
 assert.match(await evidence.innerText(),/Source-reported price; not independently confirmed/);
 assert.match(await evidence.innerText(),/See Advanced diagnostics for station source details\./);
 assert.doesNotMatch(await evidence.innerText(),/event meaning unknown|Provisional price interpretation|Live pump price & availability are not confirmed/);
 await evidence.locator('.technical-diagnostics > summary').click();
 assert.match(await evidence.innerText(),/time zone is inferred as UTC/i);
 await closeDetails(root);
 await page.evaluate(()=>panel.openStationDetails({...rows[0],inferred_source_instant:null,station_phone:null},panel.shadowRoot.querySelector('#find .station-card-action')));
 assert.match(await root.locator('.station-time small').innerText(),/Time zone unverified/);
 await closeDetails(root);
 await page.evaluate(()=>{panel._hass.locale={...panel._hass.locale,language:'en-AU',time_format:'24'};panel.openStationDetails({...rows[0],source_update_original:'01/11/2026 22:05:09',inferred_source_instant:null,station_phone:null},panel.shadowRoot.querySelector('#find .station-card-action'));});
 assert.match(await root.locator('.station-time').innerText(),/Prices 1 Nov 2026, 22:05:09/);
 assert.match(await root.locator('.station-time small').innerText(),/Time zone unverified/);
 assert.equal(await root.locator('.station-dialog .station-phone').count(),0);
 const bounds=await dialog.boundingBox();assert.ok(bounds.x>3);
 await page.touchscreen.tap(2,Math.round(bounds.y+bounds.height/2));
 await dialog.waitFor({state:'detached'});
 assert.equal(await card.locator('.station-card-action').evaluate(n=>n.getRootNode().activeElement===n),true);
 assert.equal(await page.evaluate(()=>panel.shadowRoot.querySelector('main').scrollWidth>panel.shadowRoot.querySelector('main').clientWidth+1),false);
 await go(page,root,'stats');step(page,'Mandatory Stats source notices','stats','#stats .required-result-notices');
 await page.waitForFunction(()=>!!panel.monitorData&&!panel.monitorRequest);
 await page.evaluate(({policy})=>{
  const year=new Intl.DateTimeFormat('en',{year:'numeric',timeZone:'Australia/Brisbane'}).format(new Date());
  const qld={...rows[0],provider:'QLD',source_domain:'QLD',compliance:{source:policy.source,policy_id:'qld.private.consumer.v1',licence_url:policy.licence_url,notices:policy.notices.map(n=>({id:n.notice_id,text:n.text.replace('[year]',year)}))}};
  panel.statisticsPreview={selection:{fuel:'u91',jurisdiction:'QLD'},jurisdictions:['QLD'],temporal_groups:{current:{count:1,lowest:qld,highest:qld}}};panel.renderStatsNotices();
 },{policy});
 await root.locator('#stats .required-result-notices').waitFor();assert.equal(await root.locator('#stats .source-notice').count(),2);
 const expectedNotices=await page.evaluate(policy=>{const year=new Intl.DateTimeFormat('en',{year:'numeric',timeZone:'Australia/Brisbane'}).format(new Date());return policy.notices.map(n=>n.text.replace('[year]',year));},policy);
 assert.deepEqual(await root.locator('#stats .source-notice').allTextContents(),expectedNotices);
 step(page,'Light surface contrast','stats','#stats');
 const contrasts=await page.evaluate(()=>{
  const style=document.createElement('style');style.textContent='body,fpa-fuelcheck-review,fuel-prices-atlas{background:#fff!important;--primary-background-color:#fff;--primary-text-color:#111;--card-background-color:#fff}';document.head.append(style);
  panel.sectionColours=null;panel.applySectionColours();const surface=getComputedStyle(panel).backgroundColor;
  return ['find','locations','stats','settings'].map(id=>{const c=panel.style.getPropertyValue('--section-'+id);return panel.sourceContrast('rgb('+c.slice(1).match(/../g).map(n=>parseInt(n,16)).join(',')+')',surface);});
 });assert.ok(contrasts.every(c=>c>=4.5));
}
async function mapJourney({page,root,profile,screenshot}){
 await go(page,root,'locations');step(page,'Unavailable map and retry','locations','#locations');
 await button(root.locator('#locations'),'Choose on map').click();
 const dialog=root.getByRole('dialog',{name:'Temporary map point'});
 await dialog.getByLabel('Search saved station names or addresses').waitFor();
 const mapHelp=dialog.locator('.category-help summary');
 assert.equal(await mapHelp.count(),1);
 await mapHelp.click();
 assert.match(await dialog.locator('.category-help-text').innerText(),/not a general address or suburb/);
 await mapHelp.click();
 await dialog.getByText('The Home Assistant map could not load.',{exact:false}).waitFor();assert.equal(await button(dialog,'Use this location').isEnabled(),false);
 await page.evaluate(()=>{installMap();const original=panel.api.bind(panel);panel.api=(op,payload)=>op==='lookup'?Promise.resolve(window.emptyMapLookup?{matches:[],total_matches:0}:{matches:[{label:'Synthetic station',latitude:-36.12,longitude:146.78}],total_matches:20,limited:true}):original(op,payload);});
 await button(dialog,'Retry map').click();
 await dialog.getByLabel('Search saved station names or addresses').fill('Example');await button(dialog,'Find station').click();
 await dialog.getByText('Showing 1 saved station match; more may exist.',{exact:false}).waitFor();
 await page.evaluate(()=>{window.emptyMapLookup=true;});await button(dialog,'Find station').click();
 await dialog.getByText('No usable saved station matches.',{exact:false}).waitFor();
 await button(dialog,'Move synthetic map pin').click();
 assert.match(await dialog.innerText(),/Selected pin/);if(profile.name==='phone')await screenshot('map-contract');
 await button(dialog,'Use this location').click();await dialog.waitFor({state:'detached'});
 await results(page,root,'find',{origin:'coordinates'});
 const state=await page.evaluate(()=>({applied:panel.applied.origin,home:hass.config.latitude,storage:localStorage.getItem(panel.searchKey()),places:panel.catalog.presets.filter(p=>p.kind==='saved').length}));
 assert.deepEqual(state,{applied:{latitude:-36.12,longitude:146.78},home:-33.86,storage:null,places:1});
 await go(page,root,'locations');assert.match(await root.locator('#locations').innerText(),/Current search location: Temporary location/);await screenshot('locations');
}
async function sourcesJourney({page,root,policy,screenshot}){
 await go(page,root,'find');step(page,'Mixed source legend and notices','find','#find .source-legend');
 await page.evaluate(async({policy})=>{
  const year=new Intl.DateTimeFormat('en',{year:'numeric',timeZone:'Australia/Brisbane'}).format(new Date());
  rows[1]={...rows[1],provider:'QLD',source_domain:'QLD',geographical_jurisdiction:'QLD',directions:{...rows[1].directions,provider:'QLD',source_domain:'QLD'},compliance:{source:policy.source,policy_id:'qld.private.consumer.v1',licence_url:policy.licence_url,notices:policy.notices.map(n=>({id:n.notice_id,text:n.text.replace('[year]',year),year_resolved:true,template_sha256:n.sha256}))}};
  await panel.search(false,{refresh:true});
 },{policy});
 await results(page,root,'find');await root.locator('#find .source-legend').waitFor();assert.equal(await root.locator('#find .source-legend li').count(),2);
 const expectedNotices=await page.evaluate(policy=>{const year=new Intl.DateTimeFormat('en',{year:'numeric',timeZone:'Australia/Brisbane'}).format(new Date());return policy.notices.map(n=>n.text.replace('[year]',year));},policy);
 assert.deepEqual(await root.locator('#find .required-result-notices .source-notice').allTextContents(),expectedNotices);
 await page.evaluate(()=>panel.openStationDetails(panel.rows.find(row=>row.provider==='QLD'),panel.shadowRoot.querySelector('#find .station-card-action')));
 const details=root.locator('.station-dialog');await details.waitFor();
 assert.deepEqual(await details.locator(':scope > .source-notice').allTextContents(),expectedNotices);
 await closeDetails(root);
 assert.equal(await page.evaluate(()=>panel.shadowRoot.querySelector('main').scrollWidth>panel.shadowRoot.querySelector('main').clientWidth+1),false);await screenshot('sources');
 await go(page,root,'home');
 await page.waitForFunction(()=>!panel.busy&&panel.rows.some(row=>row.provider==='QLD'));
 assert.equal(await root.locator('.overview-notices .required-result-notices').isVisible(),true);
 assert.deepEqual(await root.locator('.overview-notices .required-result-notices .source-notice').allTextContents(),expectedNotices);
}
const journeys=[['search',searchJourney],['favourites-stats',favouritesStatsJourney],['settings-locations',settingsLocationsJourney],['details-notices',detailsNoticesJourney],['map',mapJourney],['sources',sourcesJourney]];
async function recordFailure(page,error,meta){
 let state;
 try{state=await page.evaluate(selector=>{
  const p=window.panel;
  const inspect=selector=>{
   const nodes=[...(p?.shadowRoot.querySelectorAll(selector)||[])],visible=n=>!!n.getClientRects().length&&getComputedStyle(n).visibility!=='hidden';
   return {count:nodes.length,visible:nodes.filter(visible).length,sample:nodes.slice(0,8).map(n=>({tag:n.tagName,hidden:n.hidden,visible:visible(n),text:(n.innerText||n.getAttribute('aria-label')||'').slice(0,160)}))};
  };
  const key=p?.searchKeyForResults();
  return {section:p?.section,pages:p?.pages?Object.fromEntries(Object.entries(p.pages).map(([id,node])=>[id,{hidden:node.hidden,visible:!!node.getClientRects().length}])):null,
   selected:{favourites:p?.favouritesSelected,rank:p?.rank,origin:p?.origin?.value,manual:p?.manualCoordinates,latitude:p?.lat?.value,longitude:p?.lon?.value},ready:p?.ready,busy:p?.busy,rows:p?.rows?.length,appliedMatches:!!key&&p?.appliedKey===key,monitorDataLoaded:!!p?.monitorData,
   panes:{favouritesHidden:p?.favouriteSearch?.hidden,searchVisible:!!p?.results?.getClientRects().length},
   fixture:{favourites:window.monitors?.favourites?.length,revision:window.monitors?.revision,heldHistory:!!window.holdHistory,historyWaiters:window.historyWaiters?.length,active:window.activeOperations,failures:window.fixtureFailures},
   operations:(window.calls||[]).reduce((counts,c)=>(counts[c.operation]=(counts[c.operation]||0)+1,counts),{}),
   relevant:selector?inspect(selector):[],stationActions:inspect('#find .station-card-action'),dialogs:inspect('dialog')};
 },page.fpaStep?.selector);}catch(diagnosticError){state={diagnosticError:diagnosticError.message};}
 const report={...meta,step:page.fpaStep,state,error:{name:error.name,message:error.message,stack:error.stack}};
 fs.writeFileSync(meta.report,JSON.stringify(report,null,2));
 try{await page.screenshot({path:meta.screenshot,timeout:5000});}catch{}
 console.error(`FAIL ${meta.engine}/${meta.profile}/${meta.journey}: ${page.fpaStep?.name||'mount'}; expected=${page.fpaStep?.expectedSection||'home'} actual=${state.section||'unknown'}; ${error.message.split('\n')[0]}; details=${meta.report}`);
 return report;
}
async function runJourneys({browser,engine,profiles,output,origin,html,component,mount,evidence,sourcesOnly=false,cases=journeys}){
 const policy=JSON.parse(fs.readFileSync(path.join(component,'provider_compliance.json'),'utf8')).policies['qld.private.consumer.v1'];
 for(const profile of profiles){
  const outcomes=[];
  for(const [name,run]of cases.filter(([name])=>!sourcesOnly||name==='sources')){
   const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},isMobile:profile.name!=='desktop',hasTouch:true,serviceWorkers:'block',timezoneId:'America/Los_Angeles'});
   const errors=[];let external=0;const prefix=path.join(output,profile.name+'-'+name);
   await context.route('**/*',route=>{
    const u=new URL(route.request().url());
    if(u.origin===origin&&u.pathname==='/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
    if(u.origin===origin&&u.pathname==='/')return route.fulfill({contentType:'text/html',body:'<h1>Synthetic Home Assistant</h1>'});
    if(u.origin===origin&&u.pathname.endsWith('icon.png'))return route.fulfill({contentType:'image/png',path:path.join(component,'brand/icon@2x.png')});
    external++;evidence.external_requests++;return route.abort();
   });
   await context.tracing.start({screenshots:true,snapshots:true});
   const page=await context.newPage();page.setDefaultTimeout(12000);page.on('pageerror',error=>errors.push(error.message));
   try{
    step(page,'Mount isolated fixture','home','#overview');
    const root=await mount(page,{map:name!=='map'});
    await page.evaluate(()=>{window.handoffs=[];panel.shadowRoot.addEventListener('click',e=>{const a=e.target.closest('a.directions-button');if(a){e.preventDefault();handoffs.push(a.href);}},true);});
    const finish=await run({page,root,profile,policy,screenshot:(screen,element=page)=>element.screenshot({path:prefix+'-'+screen+'.png'})});
    step(page,'Journey completion safeguards',await page.evaluate(()=>panel.section));
    assert.deepEqual(await page.evaluate(()=>fixtureFailures),[]);
    if(finish)await finish();
    assert.deepEqual(errors,[]);assert.equal(external,0);
    outcomes.push({name,outcome:'PASS'});console.log(`PASS ${engine}/${profile.name}/${name}`);
    await context.tracing.stop();
   }catch(error){
    const report=prefix+'-failure.json';
    await recordFailure(page,error,{engine,profile:profile.name,viewport:{width:profile.width,height:profile.height},journey:name,pageErrors:errors,externalRequests:external,report,screenshot:prefix+'-failure.png',trace:prefix+'-trace.zip'});
    outcomes.push({name,outcome:'FAIL',report});evidence.errors.push(...errors);
    try{await context.tracing.stop({path:prefix+'-trace.zip'});}catch{}
   }finally{fs.writeFileSync(prefix+'-checkpoint.json',JSON.stringify({engine,profile:profile.name,completed:outcomes,source_sha256:evidence.source_sha256},null,2));await context.close();}
  }
  evidence.profiles.push({name:profile.name,initial:profile.initial,journeys:outcomes,outcome:outcomes.every(o=>o.outcome==='PASS')?'PASS':'FAIL'});
 }
}
module.exports={go,active,button,runJourneys,recordFailure,searchReady,sectionReady,journeys};
