/* Actual frontend actions in synthetic, external-network-blocked contexts. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {playwright,mount,origin,component,tag}=require('../fpa_dev63/test_ui.cjs');
const {captureHtml}=require('../visual_review/capture_state.cjs');
const out=process.argv[2],engine=process.argv[3]||'chromium';fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await playwright[engine].launch({headless:true});const results=[];
 try{for(const theme of ['dark','light'])for(const [device,width,height]of [['phone',390,844],['tablet',768,1024],['desktop',1864,898]]){
  const ctx=await browser.newContext({viewport:{width,height},colorScheme:theme,locale:'en-AU',timezoneId:'Australia/Sydney',serviceWorkers:'block'});
  await ctx.route('**/*',r=>{const u=new URL(r.request().url());if(u.origin===origin&&u.pathname==='/fpa-fuelcheck-review')return r.fulfill({contentType:'text/html; charset=utf-8',body:captureHtml(tag,theme)});if(u.origin===origin&&u.pathname.endsWith('.png'))return r.fulfill({path:path.join(component,'brand/icon@2x.png')});return r.abort();});
  const page=await ctx.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));await mount(page);const root=page.locator(tag);
  // Exercise the actual issue dialog and a provider-scoped support download.
  await page.evaluate(async()=>{
   window.savedIssueApi=panel.api.bind(panel);
   panel.api=(op,payload)=>op==='support'?Promise.resolve({generated_utc:'2028-02-28T07:00:00Z',
    health_performance:{versions:{fpa:'v0.2.0b6.dev4'}},provider_api_activity:{QLD:{last_http_status:200},VIC:{last_http_status:401}},
    cache_data_quality:{QLD:{cache_state:'expired'},VIC:{cache_state:'acquired_cache'}},
    background_updates_recovery:{QLD:{recovery_state:'retry_limit_reached'},VIC:{recovery_state:'available'}}}):op==='recovery_authorise'?Promise.resolve({accepted:true,action:'wait',next_permitted_attempt:'2028-02-28T08:00:00Z'}):window.savedIssueApi(op,payload);
   window.issueFixture={issues:[{id:'QLD:retry_limit_reached',provider:'QLD',title:'Prices unavailable',severity:'error',manual_recovery_available:true,
    cause:'No verified cause.',impact:'Saved prices have expired.',remedy:'Contact support.',target:'provider'}],
    preferences:{notifications:true,reminder_minutes:0}};
   await panel.openIssues();
  });
  const issueDialog=root.locator('.issue-dialog');await issueDialog.waitFor();
  assert.equal(await issueDialog.locator('.category-help summary').count(),1);
  const issueBack=issueDialog.getByRole('button',{name:'Back',exact:true});
  const icon=await issueBack.evaluate(el=>({position:getComputedStyle(el).position,width:el.getBoundingClientRect().width,
   pseudoWidth:parseFloat(getComputedStyle(el,'::before').width)}));
  assert.equal(icon.position,'relative');assert.equal(icon.width,44);assert(icon.pseudoWidth<=44);
  assert.equal(await issueDialog.locator('input[type=checkbox]').count(),0); // Preferences are in Diagnostics.
  await issueDialog.locator('.category-help summary').click();
  assert.match(await issueDialog.locator('.category-help-text').innerText(),/Dismiss notification.*does not fix the issue/s);
  const [download]=await Promise.all([page.waitForEvent('download'),issueDialog.getByRole('button',{name:'Download issue report'}).click()]);
  let reportText='';for await(const chunk of await download.createReadStream())reportText+=chunk;
  const issueReport=JSON.parse(reportText);assert.equal(issueReport.provider,'QLD');
  assert.equal(issueReport.recovery.recovery_state,'retry_limit_reached');assert.doesNotMatch(reportText,/VIC/);
  await issueDialog.getByRole('button',{name:'Review a recovery attempt'}).click();
  await issueDialog.getByRole('button',{name:'Authorise one attempt'}).click();
  await issueDialog.getByText(/Recovery authorised\. The next attempt is permitted no earlier than/).waitFor();
  assert.match(await issueDialog.getByRole('link',{name:'Open GitHub issue form'}).getAttribute('href'),/github\.com\/LoznOz\/fuel-prices-atlas\/issues\/new/);
  if(device==='phone'||device==='desktop')await page.screenshot({path:path.join(out,theme+'-'+device+'-issues.png'),fullPage:true});
  await issueDialog.getByRole('button',{name:'Dismiss notification',exact:true}).click();
  await issueDialog.getByText('Notification dismissed. The issue is still unresolved.').waitFor();
  await page.evaluate(()=>{panel.closePlaceEditor(false);panel.api=window.savedIssueApi;window.issueFixture=null;
   panel.issueData={issues:[],preferences:{notifications:true,reminder_minutes:0}};panel.renderIssueIndicator();panel.showSection('home');});
  if(device==='desktop'&&theme==='dark'){
   const measurement=await page.evaluate(()=>{
    const original=panel._hass;
    try{
     const format=(price_exact,price_basis,locale)=>panel.price({price_exact,price_basis},locale);
     const au=format('1.999','AUD/L','en-AU');
     const us=format('4.199','USD/US gal','en-US');
     const uk=format('1.459','GBP/L','en-GB');
     const ambiguous=format('4.199','USD/gal','en-US');
     const metric=panel.distance(1.609344);
     panel._hass={...original,config:{...original.config,unit_system:{length:'mi'}}};
     return {au,us,uk,ambiguous,metric,imperial:panel.distance(1.609344),radius:panel.distance(16.09344,1,0)};
    }finally{panel._hass=original;}
   });
   assert.deepEqual([measurement.au.text,measurement.au.unit],['$1.999','/L']);
   assert.deepEqual([measurement.us.text,measurement.us.unit],['US$4.199','/US gal']);
   assert.deepEqual([measurement.uk.text,measurement.uk.unit],['145.9p','/L']);
   assert.equal(measurement.ambiguous.text,'Price unavailable');
   assert.equal(measurement.metric,'1.6 km');
   assert.equal(measurement.imperial,'1.0 mi');
   assert.equal(measurement.radius,'10 mi');
  }
  await require('../fpa_dev73/test_combined_ui.cjs')(page,root,{out,theme,device});
  await page.evaluate(()=>panel.showSection('home'));
  assert(await root.locator('header .ha-exit').isVisible());
  for(const name of ['Cheapest','Nearest','Favourites']){
   const buttons=root.locator('#overview .search-order').getByRole('button',{name,exact:true});await buttons.click();
   const appearance=await buttons.evaluate(n=>{const s=getComputedStyle(n);return {border:s.borderTopWidth,color:s.borderTopColor,radius:s.borderRadius,pressed:n.getAttribute('aria-pressed')};});
   assert.equal(appearance.pressed,'true');assert.equal(appearance.border,'2px');assert(!appearance.color.includes('0, 0, 0, 0'));assert.notEqual(appearance.radius,'0px');
  }
  const countBefore=await page.evaluate(()=>panel.rows.length);
  await root.locator('#overview .search-order').getByRole('button',{name:'Nearest',exact:true}).click();
  assert.equal(await page.evaluate(()=>panel.rows.length),countBefore);
  if(device==='desktop'||device==='phone')await page.screenshot({path:path.join(out,theme+'-'+device+'-modes.png'),fullPage:true});
  await page.evaluate(()=>panel.showSection('locations'));assert(!await root.locator('header .ha-exit').isVisible());
  await page.evaluate(()=>{
   panel.loadTemporaryMap=async(editor,parent,seed,select)=>{editor.selectTest=select;};
   panel.editTestLocation({id:'test',label:'Synthetic place',latitude:-33.8,longitude:151.2});
  });
  assert.equal(await root.locator('dialog .ha-exit').count(),0);
  const back=root.locator('dialog').getByRole('button',{name:'Back',exact:true});assert(await back.isVisible());
  const actions=await root.locator('dialog .location-dialog-actions').innerText();assert.match(actions,/Help/);
  await root.locator('dialog input[maxlength="80"]').fill('Unsaved name');await back.click();
  assert(await root.getByRole('button',{name:'Continue editing',exact:true}).isVisible());
  await root.getByRole('button',{name:'Continue editing',exact:true}).click();assert.equal(await root.locator('dialog input[maxlength="80"]').inputValue(),'Unsaved name');
  await back.click();await root.getByRole('button',{name:'Discard changes',exact:true}).click();assert.equal(await root.locator('dialog').count(),0);assert.equal(await page.evaluate(()=>panel.section),'locations');
  await page.evaluate(()=>panel.editTestLocation());await root.locator('dialog input[maxlength="80"]').fill('Saved synthetic point');
  await page.evaluate(()=>panel.placeEditor.selectTest([-34,151]));await root.locator('dialog').getByRole('button',{name:'Back',exact:true}).click();await root.getByRole('button',{name:'Save changes',exact:true}).click();
  assert.equal(await root.locator('dialog').count(),0);assert(await page.evaluate(()=>panel.readTestLocations().some(p=>p.label==='Saved synthetic point')));
  await page.evaluate(()=>panel.editTestLocation());await root.locator('dialog').getByRole('button',{name:'Back',exact:true}).click();assert.equal(await root.locator('dialog').count(),0);
  if(device==='desktop')await page.screenshot({path:path.join(out,theme+'-locations.png'),fullPage:true});
  await page.evaluate(()=>{
   const previous=panel.api.bind(panel);panel.api=(operation,payload)=>operation==='support'?Promise.resolve({health_performance:{},provider_api_activity:{},cache_data_quality:{VIC:{last_successful_acquisition:'2026-12-16T12:23:05.123456+00:00',acquisition_age_seconds:93784.987654,rejected_records:4}},integration_environment:{},troubleshooting_support:{},background_updates_recovery:{VIC:{updates_configured:true,recovery_action:'wait',acquisition_permitted:false,data_impact:'Saved prices remain available under their eligibility rules.',next_permitted_attempt:'2026-12-02T05:00:00Z',validation:{published_observations:21},last_verified_acquisition:{http_status:200}}}}):previous(operation,payload);
   panel.showSection('settings');
  });
  await root.locator('#settings').getByText('Diagnostics & support',{exact:true}).click();
  const cache=root.locator('.support-centre details').filter({hasText:'Cache & data quality'}).first();
  await cache.locator('summary').first().click();await cache.getByText('Cache & data quality details',{exact:true}).click();
  const cacheText=await cache.innerText();
  assert.match(cacheText,/16 Dec 2026, 11:23:05\s*pm/i);
  assert.match(cacheText,/1 day 2 hours 3 minutes 5 seconds/);
  assert.match(cacheText,/acquisition age/);assert.doesNotMatch(cacheText,/acquisition age seconds/);
  assert.doesNotMatch(cacheText,/2026-12-16T12:23:05|93784\.987654/);
  const cacheWidth=await page.evaluate(()=>{const main=panel.shadowRoot.querySelector('main');return {client:main.clientWidth,scroll:main.scrollWidth};});
  assert(cacheWidth.scroll<=cacheWidth.client+1,`Cache diagnostics overflow at ${device}: ${JSON.stringify(cacheWidth)}`);
  await page.evaluate(()=>{window.supportBlobs=[];window.realBlobUrl=URL.createObjectURL;URL.createObjectURL=blob=>{window.supportBlobs.push(blob);return window.realBlobUrl(blob);};});
  await root.getByRole('button',{name:'Download sanitised diagnostics',exact:true}).click();
  const supportRaw=await page.evaluate(async()=>{const blob=window.supportBlobs.find(item=>item.type==='application/json');const result=await blob.text();URL.createObjectURL=window.realBlobUrl;return result;});
  const supportJson=JSON.parse(supportRaw);assert.equal(supportJson.cache_data_quality.VIC.last_successful_acquisition,'2026-12-16T12:23:05.123456+00:00');
  assert.equal(supportJson.cache_data_quality.VIC.acquisition_age_seconds,93784.987654);
  const recovery=root.locator('.support-centre').getByText('Background updates & recovery',{exact:true});await recovery.click();
  assert.match(await root.locator('.support-centre').innerText(),/Victoria — Operational/);
  assert.match(await root.locator('.support-centre').innerText(),/Updates eligible from/);
  assert.doesNotMatch(await root.locator('.support-centre').innerText(),/blocked or waiting|Next permitted attempt|committed snapshot/);
  assert.equal(await root.locator('.support-links a').count(),3);
  if(device==='desktop')await page.screenshot({path:path.join(out,theme+'-diagnostics.png'),fullPage:true});
  await page.evaluate(()=>{
   const previous=panel.api.bind(panel),healthy={updates_configured:true,recovery_action:'wait',data_impact:'Saved prices remain available under their eligibility rules.'};
   panel.catalog.provider_setup=[{title:'Shared synthetic connector',regions:['NSW','ACT','TAS']}];
   panel.api=(op,payload)=>op==='support'?Promise.resolve({background_updates_recovery:{NSW:healthy,ACT:healthy,TAS:healthy}}):previous(op,payload);
  });
  await root.getByRole('button',{name:'Measure cached-data performance',exact:true}).click();
  assert.equal(await root.locator('.support-centre h4').filter({hasText:'Shared synthetic connector — Operational'}).count(),1);
  await page.evaluate(()=>{
   const previous=panel.api.bind(panel);panel.api=async(op,payload)=>{const value=await previous(op,payload);if(op==='support')value.background_updates_recovery.ACT={...value.background_updates_recovery.ACT,data_impact:'The saved prices have expired and are excluded from current results.'};return value;};
  });
  await root.getByRole('button',{name:'Measure cached-data performance',exact:true}).click();
  assert.match(await root.locator('.support-centre').innerText(),/Australian Capital Territory — Status unavailable/);
  assert.match(await root.locator('.support-centre').innerText(),/prices have expired/);
  await page.evaluate(async()=>{
   window.issueFixture={issues:[{id:'QLD:synthetic',provider:'QLD',title:'Prices unavailable',severity:'error',
    cause:'No verified cause.',impact:'Saved prices have expired.',remedy:'Contact support.',target:'provider'}],
    preferences:{notifications:true,reminder_minutes:0}};
   await panel.openIssues();
  });
  await root.locator('.issue-dialog').getByRole('button',{name:'Open diagnostics',exact:true}).click();
  assert.equal(await page.evaluate(()=>panel.section),'settings');
  assert.equal(await page.evaluate(()=>panel.supportSettings.open),true);
  await page.evaluate(()=>{window.issueFixture=null;panel.issueData={issues:[],preferences:{notifications:true,reminder_minutes:0}};panel.renderIssueIndicator();});
  await page.evaluate(()=>{
   panel.showSection('stats');panel.historyData={favourites:[{id:'one',name:'Synthetic station',identity:['NSW','NSW','1','_', 'premium_diesel'],retention_days:30}],values:{favourites:{one:{points:[{at:'2026-11-21T08:00:00Z',price:'2.1'},{at:'2026-11-28T09:00:00Z',price:'2.2'}]}}}};
   panel.statsHistory.open=true;panel.testGraph=panel.el('div','',panel.statsHistory);panel.testGraph.className='test-chart';panel.drawHistory(panel.testGraph,new Set(['one']));
  });
  const graph=root.locator('.test-chart');assert.equal(await graph.locator('.history-grid').count(),3);
  const labels=await graph.locator('svg text[y="250"]').allTextContents();assert(labels.every(t=>!t.includes('2026')&&!t.includes(':')));
  assert.match(await graph.textContent(),/21 Nov 2026/);
  await page.evaluate(()=>{panel.showSection('find');panel.rows=[];panel.data={...panel.data,page:{...panel.data.page,total:0},search_state:'complete'};panel.renderCachedSearch();});
  assert.equal(await root.locator('#find .empty').count(),1);assert.equal(await page.evaluate(()=>panel.count.textContent),'');
  if(device==='desktop'&&theme==='dark'){
   await page.evaluate(()=>{
    window.originalCatalogApi=panel._hass.callApi;
    window.pendingCatalogCalls=0;
    panel._hass.callApi=(method,endpoint,body)=>{
     if(body?.operation==='catalog'){
      window.pendingCatalogCalls++;
      return new Promise(resolve=>{window.finishPendingCatalog=resolve;});
     }
     return window.originalCatalogApi(method,endpoint,body);
    };
    panel.clear();
    const originalTimer=window.setTimeout;
    window.setTimeout=(fn,delay,...args)=>originalTimer(fn,delay===30000?20:delay,...args);
    panel.initialize();window.setTimeout=originalTimer;
   });
   await root.getByRole('alert').filter({hasText:'FPA settings are taking too long'}).waitFor();
   assert.equal(await root.getByRole('button',{name:'Retry local settings'}).count(),0);
   await page.evaluate(()=>window.finishPendingCatalog({}));
   assert.equal(await page.evaluate(()=>window.pendingCatalogCalls),1);
   assert.equal(await root.getByRole('alert').filter({hasText:'FPA settings are taking too long'}).count(),1);
   await page.evaluate(()=>{panel._hass.callApi=window.originalCatalogApi;panel.clear();panel.initialize();});
   await page.waitForFunction(()=>panel.ready&&panel.data&&!panel.busy);
  }
  // A source can have eligible data while its price count is unavailable.
  const sourceEvidence=await page.evaluate(()=>{
   const draw=count=>{panel.renderSources([],{SYN:{cache_state:'acquired_cache',automatic_updates_configured:false,...count}});
    const card=panel.sources.querySelector('[data-source-code="SYN"]');return {text:card?.textContent,count:card?.querySelector('.source-price-count')?.textContent};};
   return [draw({}),draw({current_price_count:3})];
  });
  assert(sourceEvidence[0].text.includes('Eligible saved prices available'));
  assert(!sourceEvidence[0].text.includes('Eligible saved prices available:'));
  assert.equal(sourceEvidence[0].count,undefined);
  assert.equal(sourceEvidence[1].count,'3 current prices');
  if(device==='desktop'){
   const image=fs.readFileSync(path.join(component,'brand/icon@2x.png')).toString('base64');
   await page.setContent(`<meta charset="utf-8"><div style="display:flex"><div style="padding:24px;background:#fff"><img alt="FPA logo on light background" width="160" height="160" src="data:image/png;base64,${image}"></div><div style="padding:24px;background:#0d1117"><img alt="FPA logo on dark background" width="160" height="160" src="data:image/png;base64,${image}"></div></div>`);
   await page.locator('img').first().evaluate(n=>n.decode());assert.equal(await page.locator('img').first().evaluate(n=>n.naturalWidth),512);
   if(theme==='dark')await page.screenshot({path:path.join(out,'readme-logo-themes.png')});
  }
  assert.deepEqual(errors,[]);results.push({device,theme,outcome:'PASS'});await ctx.close();
 }
 }finally{await browser.close();fs.writeFileSync(path.join(out,'readiness-'+engine+'.json'),JSON.stringify(results,null,2));}
 await require('./test_backup_ui.cjs').backupJourneys(engine);
 const activityFeedback=require('node:child_process').spawnSync(process.execPath,[path.join(__dirname,'../fpa_dev72/test_api_activity_feedback.cjs'),engine],{stdio:'inherit',env:process.env,timeout:120000});
 assert.equal(activityFeedback.status,0,'Provider API activity feedback checks failed');
 const storageFeedback=require('node:child_process').spawnSync(process.execPath,[path.join(__dirname,'../fpa_dev72/test_storage_stats_ui.cjs'),engine],{stdio:'inherit',env:process.env,timeout:120000});
 assert.equal(storageFeedback.status,0,'Storage statistics feedback checks failed');
 const stationFeedback=require('node:child_process').spawnSync(process.execPath,[path.join(__dirname,'../fpa_dev63/test_ui.cjs'),engine,'station-feedback','--notice-only'],{stdio:'inherit',env:{...process.env,FPA_UI_EVIDENCE:path.join(out,'station-feedback')},timeout:180000});
 assert.equal(stationFeedback.status,0,'Station Details feedback checks failed');
 if(process.platform==='linux'){
  const native=await require('../visual_review/test_native_ui.cjs').runNative({engine,out});
  console.log(JSON.stringify({scope:'genuine native HA dialogs',engine,status:'PASS',journeys:native}));
 }else{
  const blocked={scope:'genuine native HA dialogs',engine,status:'BLOCKED',reason:'Full native journeys require the verified Linux environment. Windows lacks compatible official audio dependency wheels; existing frontend journeys above are separate.'};
  fs.writeFileSync(path.join(out,'native-'+engine+'-blocked.json'),JSON.stringify(blocked,null,2));console.log(JSON.stringify(blocked));
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
