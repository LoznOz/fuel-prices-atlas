/* Genuine Core/frontend journeys. No request fulfilment, flow API writes or UI clones. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {spawn,spawnSync}=require('node:child_process');
const {randomUUID}=require('node:crypto');
const net=require('node:net'),os=require('node:os');
const source=path.resolve(__dirname,'../..');
const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function waitFor(fn,label,timeout=60000){const end=Date.now()+timeout;while(Date.now()<end){const value=await fn();if(value)return value;await delay(100);}throw Error('Timed out: '+label);}
async function freePort(){const server=net.createServer();await new Promise((resolve,reject)=>{server.once('error',reject);server.listen(0,'127.0.0.1',resolve);});const port=server.address().port;await new Promise(resolve=>server.close(resolve));return port;}

const JOURNEYS=Object.freeze(['onboarding','backup','saved-place','cancellation','provider-reconfigure']);

function selection(journey){
 assert(journey==='all'||JOURNEYS.includes(journey),'Unknown native journey');
 return journey==='all'?JOURNEYS:[journey];
}

function collectNativeResults(out, engine, journey, revision) {
 const selected=selection(journey), results=[], blocked=[];
 const output=path.join(out,'native-'+engine+'-results.json');
 if(fs.existsSync(output))fs.unlinkSync(output);
 const installations=[['desktop','desktop'],['phone','phone']];
 if(engine==='chromium'&&journey==='all')installations.push(['multi-desktop','desktop']);
 for(const [directory,device] of installations){
  const filename=path.join(out,directory,'native-'+engine+'-results.json');
  const child=JSON.parse(fs.readFileSync(filename,'utf8'));
  assert.equal(child.source_commit,revision,'Native installation source mismatch');
  assert.equal(child.synthetic,true,'Native installation must be synthetic');
  assert.deepEqual([...child.selected].sort(),[...selected].sort(),'Native installation journey mismatch');
  assert(Array.isArray(child.results)&&child.results.length>0,'Native installation produced no results');
  assert(child.results.every(item=>item.device===device && item.outcome==='PASS'),
   'Native installation did not pass every recorded journey');
  results.push(...child.results);
  blocked.push(...child.blocked_external_requests);
 }
 const combined={source_commit:revision,synthetic:true,selected,results,blocked_external_requests:blocked};
 fs.writeFileSync(output,JSON.stringify(combined,null,2));
 return results;
}

async function runNative({engine='chromium',out,journey='all',deviceOnly=null,multiOnly=false}){
 if(journey==='onboarding')process.env.FPA_TEST_ONBOARDING_BLOCKING='1';
 if(deviceOnly===null){
  fs.mkdirSync(out,{recursive:true});
  const resultPath=path.join(out,'native-'+engine+'-results.json');
  if(fs.existsSync(resultPath))fs.unlinkSync(resultPath);
  const all=[];
  // Exercise the populated multi-provider upgrade first so a regression there
  // fails before the longer desktop and phone journeys consume runner time.
  if(engine==='chromium'&&journey==='all')
   all.push(...await runNative({engine,out:path.join(out,'multi-desktop'),journey,deviceOnly:'desktop',multiOnly:true}));
  for(const device of ['desktop','phone']){
   const childOut=path.join(out,device);
   all.push(...await runNative({engine,out:childOut,journey,deviceOnly:device}));
  }
  const revision=spawnSync('git',['-C',source,'rev-parse','HEAD'],{encoding:'utf8'});
  assert.equal(revision.status,0,'Cannot determine native source revision');
  return collectNativeResults(out,engine,journey,revision.stdout.trim());
 }
 assert(['desktop','phone'].includes(deviceOnly));
 const selected=selection(journey);
 const includes=name=>selected.includes(name);
 const noScreenshots=!!process.env.FPA_NO_SCREENSHOTS||(process.env.GITHUB_ACTIONS==='true'&&journey==='onboarding');
 assert(['chromium','webkit','firefox'].includes(engine),'Supported isolated browser engine required');
 assert(out,'Native UI evidence destination required');fs.mkdirSync(out,{recursive:true});
 assert(process.env.FPA_UI_TEMP,'FPA_UI_TEMP must identify an owned disposable parent outside Git');
 fs.mkdirSync(path.resolve(process.env.FPA_UI_TEMP),{recursive:true});
 const python=process.env.FPA_PYTHON||'python',helper=path.join(__dirname,'native_review.py');
 // Both runner work/temp and /home inherit ACLs rejected by the actual private
 // store. Reuse the approved ephemeral CI /var/lib placement recipe. The only
 // privileged action creates this new uniquely named leaf for the nonroot user;
 // existing directories/ACLs stay intact, and browser profiles use FPA_UI_TEMP.
 let parent;
 if(process.platform==='linux'&&process.env.GITHUB_ACTIONS==='true'){
  const uid=process.getuid(),gid=process.getgid();assert.notEqual(uid,0,'Native CI worker must remain nonroot');
  const base='/var/lib';assert.equal(fs.realpathSync(base),base,'Native CI base must be literal');
  assert(fs.lstatSync(base).isDirectory()&&!fs.lstatSync(base).isSymbolicLink());
  parent=path.join(base,'fpa-native-ui-'+engine+'-'+randomUUID());
  assert.equal(path.dirname(parent),base);assert(/^fpa-native-ui-(chromium|webkit|firefox)-[0-9a-f-]{36}$/.test(path.basename(parent)));
  assert(!fs.existsSync(parent),'Native CI fixture must be new');
  const made=spawnSync('sudo',['-n','install','-d','-m','0700','-o',String(uid),'-g',String(gid),'--',parent],{encoding:'utf8',timeout:10000});
  assert.equal(made.status,0,'New native CI fixture creation failed: '+made.stderr);
  const info=fs.lstatSync(parent);assert(info.isDirectory()&&!info.isSymbolicLink());assert.equal(info.uid,uid);assert.equal(info.gid,gid);assert.equal(fs.realpathSync(parent),parent);
 }else{
  const nativeBase=process.platform==='linux'?path.resolve(process.env.FPA_NATIVE_PARENT||os.homedir()):path.resolve(process.env.FPA_UI_TEMP);
  parent=fs.mkdtempSync(path.join(nativeBase,'.fpa-native-ui-'+engine+'-'));
 }
 if(process.platform==='linux')assert.equal(fs.statSync(parent).mode&0o777,0o700,'Fresh native fixture must be private');
 const workspace=path.join(parent,'FPA_UI_Review_Native'),port=await freePort(),reviewerPort=await freePort();
 const commit=spawnSync('git',['-C',source,'rev-parse','HEAD'],{encoding:'utf8'});assert.equal(commit.status,0);
 const revision=commit.stdout.trim();
 const version=JSON.parse(fs.readFileSync(path.join(source,'custom_components/fuel_prices_atlas/manifest.json'),'utf8')).version;
 const intended=version.replace(/\.dev\d+$/,'');
 assert(/^v\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?$/.test(intended),'Native review requires an explicit public version');
 const args=['-X','utf8','-B',helper,'prepare','--workspace',workspace,'--source',source,'--commit',revision,'--status','development_candidate','--intended-version',intended,'--port',String(port),'--reviewer-port',String(reviewerPort)];
 if(process.env.FPA_FRONTEND_ASSETS)args.push('--frontend-assets',process.env.FPA_FRONTEND_ASSETS);
 const prepared=spawnSync(python,args,{cwd:source,encoding:'utf8',timeout:60000});
 assert.equal(prepared.status,0,'Native fixture preparation failed: '+prepared.stderr);
 const descriptor=prepared.stdout.trim().split(/\r?\n/).at(-1),origin='http://127.0.0.1:'+port;
 const credentials=JSON.parse(fs.readFileSync(descriptor,'utf8'));
 assert.equal(typeof credentials.username,'string');assert.equal(typeof credentials.password,'string');assert(credentials.password.length>0,'Owned descriptor requires its per-instance synthetic password');
 const logPath=path.join(out,'native-'+engine+'-backend.log'),log=fs.openSync(logPath,'wx');
 let worker=spawn(python,['-X','utf8','-B',helper,'serve',descriptor],{cwd:source,stdio:['ignore',log,log]});
 const results=[],blocked=[];let browser,page,stage='Core availability',lastObserved=null,lastTransportError=null,workerError=null;
 worker.once('error',error=>{workerError=error;});
 const safeText=text=>String(text).split(credentials.password).join('[synthetic password redacted]').replace(/SYNTHETIC-[A-Z-]+/g,'[synthetic input redacted]')
  .replace(/([?&](?:token|code|authSig|access_token|refresh_token)=)[^&#\s"'<>]+/gi,'$1[credential redacted]')
  .replace(/(["']?(?:password|client_secret|subscriber_token|access_token|refresh_token)["']?\s*[:=]\s*)(["'])(.*?)\2/gi,'$1"[credential redacted]"')
  .replace(/(Bearer\s+)[A-Za-z0-9._~+\/-]+/gi,'$1[credential redacted]');
 async function pollStatus(){
  if(workerError)throw Error('Native Core worker spawn failed: '+workerError.message);
  if(worker.exitCode!==null||worker.signalCode!==null)throw Error('Native Core worker exited: code='+worker.exitCode+' signal='+worker.signalCode);
  let response;
  try{response=await fetch(origin+'/api/fpa_native_review/status',{signal:AbortSignal.timeout(5000)});}
  catch(error){lastTransportError=error.cause?.code||error.name;return false;}
  if(!response.ok){lastTransportError='HTTP '+response.status;return false;}
  try{return await response.json();}
  catch(error){if(error instanceof SyntaxError)throw error;lastTransportError=error.cause?.code||error.name;return false;}
 }
 try{
  const status=await waitFor(pollStatus,'native Core listener',180000);
  assert.equal(status.review.source_commit,revision);assert.equal(status.ha_core,'2026.12.0');assert.equal(status.ha_frontend,'20261125.4');
  stage='genuine frontend bootstrap';
  const ready=await waitFor(async()=>{const value=await pollStatus();return !value||value.native_dialogs?.status==='initializing'?false:value;},'genuine frontend bootstrap',180000);
  assert.equal(ready.native_dialogs.status,'ready','Genuine native frontend blocked: '+JSON.stringify(ready.native_dialogs));
  const playwright=require(process.env.FPA_PLAYWRIGHT||'playwright');browser=await playwright[engine].launch({headless:true});
  for(const [device,width,height]of (deviceOnly==='desktop'?[['desktop',1440,960]]:[['phone',390,844]])){
   stage=device+' login';const context=await browser.newContext({viewport:{width,height},locale:'en-US',timezoneId:'Australia/Sydney',serviceWorkers:'block'});
   await context.route('**/*',route=>{const u=new URL(route.request().url());if(u.origin===origin)return route.continue();blocked.push({device,host:u.host,path:u.pathname});return route.abort();});
   page=await context.newPage();page.setDefaultTimeout(30000);let last=null;const observed=[];
   page.on('response',async response=>{if(response.url().startsWith(origin+'/api/config/config_entries/')&&['GET','POST'].includes(response.request().method())&&response.ok()){try{const v=await response.json();if(v.type){last=v;lastObserved={type:v.type,step:v.step_id||null,errors:Object.keys(v.errors||{})};observed.push(lastObserved);}}catch{}}});
   // The native role=dialog lives inside ha-dialog/wa-dialog shadow DOM and
   // does not own their assigned field/footer nodes as DOM descendants. Scope
   // to the real picker/flow hosts, retaining all actual slotted controls.
   // Matched frontend 20261125.4 reflects open on both dialog shell types;
   // the picker uses ha-adaptive-dialog (bottom sheet on narrow screens).
   const dialog=()=>page.locator('dialog-add-integration,dialog-data-entry-flow')
    .filter({has:page.locator('ha-adaptive-dialog[open],ha-dialog[open]')}).last();
   const readNative=command=>page.evaluate(command=>document.querySelector('home-assistant').hass.callWS(command),command);
   // ha-selector-text forwards the schema name to ha-input, wa-input
   // and its native input. Use that actual control when slotted label IDs do
   // not form a DOM label association across the nested shadow boundaries.
   const nativeInput=name=>dialog().locator('input[name="'+name+'"]');
   const step=expected=>waitFor(()=>last?.step_id===expected&&last,device+' native step '+expected);
   const submit=()=>dialog().getByRole('button',{name:/^(Next|Submit|Save|Confirm)$/i}).last().click();
   // Matched ha-select renders ha-picker-field type=button and its own
   // ha-dropdown-item choices (11945 frontend chunk), rather than a combobox.
   async function select(label,option){await dialog().getByRole('button',{name:label}).click();await dialog().locator('ha-select ha-dropdown-item').filter({hasText:option}).filter({visible:true}).first().click();}
   // Exact matched frontend's dialog-data-entry-flow renders Finish for saved
   // entries and a footer Close for abort results. Scope to the footer so its
   // always-present header Close cannot race the result's actual rendering.
   async function finish(){await dialog().locator('ha-dialog-footer').getByRole('button',{name:/^(Finish|Done|Skip and finish|Close)$/i}).last().click();await waitFor(async()=>!await page.getByRole('dialog').count(),'native result closed');}
   async function add(){last=null;await page.goto(origin+'/config/integrations/dashboard');await page.getByRole('button',{name:'Add integration',exact:true}).click();await dialog().getByRole('textbox').first().fill('Fuel Prices Atlas');await dialog().getByText('Fuel Prices Atlas',{exact:true}).last().click();await step('consumer_country');}
   async function chooseQueensland(){
    const coverage=dialog().locator('ha-selector-select').last();
    await coverage.waitFor();
    const count=await coverage.evaluate(element=>element.selector.select.options.length);
    if(count<6){
     const checkbox=coverage.getByRole('checkbox',{name:/Queensland/i});
     if(!await checkbox.isChecked())await checkbox.check();
     await waitFor(()=>coverage.evaluate(el=>Array.isArray(el.value)&&el.value.includes('QLD')),'Queensland selection retained');
     if(multiOnly){const wa=coverage.getByRole('checkbox',{name:/Western Australia/i});if(!await wa.isChecked())await wa.check();}
    }else{
     await coverage.getByRole('toolbar',{name:'States and territories'})
      .getByRole('button',{name:'Add',exact:true}).click();
     await page.getByText('Queensland',{exact:true}).filter({visible:true}).last().click();
     await waitFor(()=>coverage.evaluate(el=>Array.isArray(el.value)&&el.value.includes('QLD')),'Queensland selection retained');
     if(multiOnly){
      await coverage.getByRole('toolbar',{name:'States and territories'}).getByRole('button',{name:'Add',exact:true}).click();
      await page.getByText('Western Australia',{exact:true}).filter({visible:true}).last().click();
     }
    }
    if(multiOnly)await waitFor(()=>coverage.evaluate(el=>Array.isArray(el.value)&&el.value.includes('QLD')&&el.value.includes('WA')),'both provider selections retained');
    await submit();
   }
   async function cancel(){await dialog().getByRole('button',{name:'Close',exact:true}).filter({visible:true}).first().click();const confirm=page.getByRole('button',{name:/^(Yes|Discard|Abort|Cancel setup)$/i}).filter({visible:true}).last();const action=await waitFor(async()=>!await page.getByRole('dialog').count()?'closed':await confirm.isVisible()?'confirm':false,'native cancellation result or confirmation');if(action==='confirm')await confirm.click();await waitFor(async()=>!await page.getByRole('dialog').count(),'native cancellation');}
   // The expanded entry also owns saved-place rows with their own Configure
   // and Menu buttons. Target the actual titled header, not all descendants.
   async function entryRow(title){await page.goto(origin+'/config/integrations/integration/fuel_prices_atlas');const row=page.locator('ha-config-entry-row').filter({hasText:title}).locator('ha-row-item').filter({hasText:title}).first();await row.waitFor();return row;}
   async function enableSyntheticProvider(title,provider){
    const row=await entryRow(title);last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('provider_settings');
    await dialog().getByText('Automatic fuel-price updates',{exact:true}).click();
    const form=provider==='WA'?'wa_dormant':'routine_updates';await step(form);
    const toggle=dialog().getByRole('checkbox',{name:'Enable automatic fuel-price updates'});
    assert.equal(await toggle.isChecked(),false,'New provider must start paused');
    await toggle.press('Space');last=null;await submit();
    const outcome=await waitFor(()=>last?.type==='create_entry'||['provider_use','wa_use'].includes(last?.step_id)?last:false,
     'explicit synthetic enablement or source review');
    if(outcome.type!=='create_entry'){
     const consent=dialog().getByRole('checkbox',{name:'I agree to comply with supplier terms and conditions',exact:true});
     if(!await consent.isChecked())await consent.press('Space');
     last=null;await submit();await step(form);
     const resumed=dialog().getByRole('checkbox',{name:'Enable automatic fuel-price updates'});
     assert.equal(await resumed.isChecked(),true,'Confirmed source review retains the unsaved enable draft');
     last=null;await submit();await waitFor(()=>last?.type==='create_entry','explicit provider enable saved');
    }
    await finish();
   }
   async function verifyPanelAndDiagnostics(titles){
    const diagnosticEntries=(await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'}))
     .filter(entry=>titles.includes(entry.title));
    assert.equal(diagnosticEntries.length,titles.length,'all selected synthetic provider entries required');
    await page.goto(origin+'/fuel-prices-atlas');
    await page.waitForFunction(()=>document.querySelector('home-assistant')?.hass?.callApi);
    const downloads=page.evaluate(async ids=>Promise.all(ids.map(async id=>{
     const data=await Promise.race([
      document.querySelector('home-assistant').hass.callApi('GET','diagnostics/config_entry/'+id),
      new Promise((_,reject)=>setTimeout(()=>reject(Error('native_diagnostics_timeout')),30000))]);
     return data?.data?.diagnostics_provider_requests===0;
    })),diagnosticEntries.map(entry=>entry.entry_id)).then(values=>({values}),error=>({error:error.message}));
    const restoredPanel=page.locator('fuel-prices-atlas');
    await restoredPanel.waitFor();
    await waitFor(()=>restoredPanel.evaluate(element=>element.ready),'real panel catalog after upgrade',30000);
    const diagnosticResult=await downloads;
    assert.ifError(diagnosticResult.error);
    assert.deepEqual(diagnosticResult.values,titles.map(()=>true));
   }
   await page.goto(origin+'/config/integrations/dashboard');await page.getByRole('textbox',{name:'Username',exact:true}).fill(credentials.username);await page.getByRole('textbox',{name:'Password',exact:true}).fill(credentials.password);await page.getByRole('button',{name:'Log in',exact:true}).click();await page.getByRole('button',{name:'Add integration',exact:true}).waitFor();
   if(journey==='onboarding' && deviceOnly==='desktop'){
    stage='synthetic actual Home Assistant example dashboard';
    const file=path.join(source,'docs/user/fpa_entity_verification.yaml');
    const converted=spawnSync(python,['-c','import json,sys,yaml; print(json.dumps(yaml.safe_load(open(sys.argv[1],encoding="utf-8"))))',file],{encoding:'utf8',timeout:30000});
    assert.equal(converted.status,0,'Example YAML parse failed: '+converted.stderr);
    const dashboard=JSON.parse(converted.stdout),ids=[];
    await page.evaluate(async config=>{
     const hass=document.querySelector('home-assistant').hass;
     const common={station_name:'Synthetic Station',temporal_class:'current',source_update_original:'Synthetic provider time',acquired_utc:'2026-12-28T01:51:18+00:00',unit_of_measurement:'AUD/L',state_class:'measurement'};
     const fixtures={
      'sensor.fpa_example_fuel_unleaded_91_price':['1.83',common],
      'sensor.fpa_home_premium_diesel_cheapest_price':['1.91',common],
      'sensor.fpa_home_premium_diesel_nearest_price':['1.95',common],
      'sensor.fpa_au_u91_combined_lowest_price':['1.80',{...common,covered_jurisdictions:['NSW','VIC'],matches:2}],
      'sensor.fpa_au_u91_combined_highest_price':['2.10',{...common,temporal_class:'delayed_24h'}]
     };
     for(const region of ['nsw','tas','qld','vic','wa','nt'])fixtures['sensor.fpa_'+region+'_status']=['ready',{
      friendly_name:'FPA '+region.toUpperCase()+' status',acquired_utc:region==='nt'?null:region==='vic'?'invalid':'2026-12-28T01:51:18+00:00'}];
     for(const [id,[state,attributes]] of Object.entries(fixtures))await hass.callApi('POST','states/'+id,{state,attributes});
     const bounded=(operation,label)=>Promise.race([operation,new Promise((_,reject)=>setTimeout(()=>reject(Error(label+' timed out')),15000))]);
     await bounded(hass.callWS({type:'lovelace/dashboards/create',url_path:'fpa-example',title:'Synthetic FPA example',icon:'mdi:gas-station',show_in_sidebar:true,require_admin:false}),'dashboard creation');
     await bounded(hass.callWS({type:'lovelace/config/save',url_path:'fpa-example',config}),'dashboard save');
    },dashboard);
    await page.goto(origin+'/fpa-example/fpa-verification');
    await page.getByText('Original acquisition times (Home Assistant local time)',{exact:true}).waitFor();
    await page.getByText('28 Dec 2026, 12:51:18 PM',{exact:false}).first().waitFor();
    for(const [label,w,h] of [['desktop',1440,960],['tablet',768,1024],['phone',390,844]]){
     await page.setViewportSize({width:w,height:h});
     await page.getByText('FPA NT status',{exact:true}).waitFor();
     const rows=page.locator('hui-markdown-card li');
     assert.match(await rows.filter({hasText:'NT:'}).innerText(),/Not available/);
     assert.match(await rows.filter({hasText:'VIC:'}).innerText(),/Not available/);
     assert.match(await rows.filter({hasText:'NSW\/ACT:'}).innerText(),/28 Dec 2026, 12:51:18 PM/);
     assert.equal(await page.locator('hui-entities-card').count(),3);
     assert.equal(await page.locator('hui-history-graph-card').count(),1);
     assert.equal(await page.locator('hui-statistics-graph-card').count(),2);
     assert.equal(await page.locator('hui-markdown-card').count(),1);
     assert.equal(await page.locator('hui-warning').count(),0,'Example has a missing entity or card warning');
     assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),'Dashboard overflows horizontally');
     console.log('PASS synthetic HA dashboard '+label+' valid and unavailable timestamps');
    }
    await page.evaluate(async()=>{
     const hass=document.querySelector('home-assistant').hass;
     const ids=['sensor.fpa_example_fuel_unleaded_91_price','sensor.fpa_home_premium_diesel_cheapest_price','sensor.fpa_home_premium_diesel_nearest_price','sensor.fpa_au_u91_combined_lowest_price','sensor.fpa_au_u91_combined_highest_price',...['nsw','tas','qld','vic','wa','nt'].map(s=>'sensor.fpa_'+s+'_status')];
     for(const id of ids)await hass.callApi('DELETE','states/'+id);
    });
    await page.setViewportSize({width,height});
    await page.goto(origin+'/config/integrations/dashboard');await page.getByRole('button',{name:'Add integration',exact:true}).waitFor();
    results.push({device,journey:'synthetic example dashboard desktop tablet phone',outcome:'PASS'});
   }
   const before=await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'});assert.equal(before.length,0,'Each device starts from an independent genuine HA installation');
   {
    if(process.env.FPA_TEST_ONBOARDING_BLOCKING==='1'){
     assert.match(fs.readFileSync(logPath,'utf8'),/FPA native onboarding blocking detector enabled/);
     const initial=await pollStatus();assert.equal(initial.onboarding_cache.misses,0,'Guide must be cold before first setup');
     await add();await cancel();
     const first=await pollStatus();assert.equal(first.onboarding_cache.misses,1,'First setup must load the guide once');
     await add();await cancel();
     const second=await pollStatus();assert.equal(second.onboarding_cache.misses,1,'Repeat setup must reuse the cached guide');
     assert(second.onboarding_cache.hits>first.onboarding_cache.hits,'Repeat setup must use the guide cache');
     assert(!/Detected blocking call[^\n]*provider_onboarding\.py/.test(fs.readFileSync(logPath,'utf8')),
      'Home Assistant detected event-loop blocking in the onboarding guide');
     results.push({device,journey:'fresh and repeated native setup with HA blocking detector',outcome:'PASS'});
    }
    stage=device+' guided setup';await add();await chooseQueensland();await step('credentials');
    const token=nativeInput('subscriber_token');
    const acknowledgement=dialog().getByRole('checkbox',{name:'I confirm the provider conditions above'});
    async function submitCredential(value){
     await token.fill(value);
     if(!await acknowledgement.isChecked())await acknowledgement.press('Space');
     await submit();
    }
    await token.fill('SYNTHETIC-VALID');await submit();
    await waitFor(()=>last?.step_id==='credentials'&&last.errors?.base==='provider_use_confirmation_required','native source use required');
    await submitCredential('SYNTHETIC-OFFLINE');
    await waitFor(()=>last?.step_id==='credentials'&&last.errors?.base==='cannot_connect','actual transient validation failure');
    await submitCredential('SYNTHETIC-INVALID');
    await waitFor(()=>last?.step_id==='credentials'&&last.errors?.base==='invalid_auth','actual validation rejection');
    await submitCredential('SYNTHETIC-VALID');
    if(multiOnly){
     await dialog().getByText(/Western Australia — FuelWatch RSS/).first().waitFor();
     const waConsent=dialog().getByRole('checkbox',{name:'I confirm the provider conditions above'});
     if(!await waConsent.isChecked())await waConsent.press('Space');
     await submit();
    }
    await step('consumer_defaults');
    await dialog().locator('ha-selector-number input[type=number]').fill('35');await submit();
    await waitFor(()=>last?.type==='create_entry','native preferences saved');
    await dialog().getByText(/New provider connections are saved with automatic updates off/).waitFor();
    await finish();
    // Inspect the actual local accounting view before any synthetic enable.
    const beforeEnable=await waitFor(async()=>{
     try{
      const value=await page.evaluate(()=>document.querySelector('home-assistant').hass.callApi('POST','fuel_prices_atlas/fuelcheck_review',
       {operation:'api_usage',payload:{time_zone:'Australia/Sydney'}}));
      const rows=value?.providers||[],qld=rows.find(row=>row.provider==='qld_direct');
      const wa=multiOnly?rows.find(row=>row.provider==='wa_fuelwatch'):null;
      return qld&&(!multiOnly||wa)?{qld,wa}:false;
     }catch{return false;}
    },'fresh local accounting available before enabling',60000);
    for(const row of [beforeEnable.qld,...(multiOnly?[beforeEnable.wa]:[])]){
     assert.notEqual(row.status,'unknown','Fresh accounting cannot be unknown');
     assert(row.total_requests_charged===0||(row.status==='not_configured'&&row.total_requests_charged===null),
      'No reservation may precede explicit provider enablement');
     assert.notEqual(row.acquisition_status,'scheduled','Fresh provider must not be scheduled');
    }
    // Synthetic explicit enable follows the paused setup; real provider access
    // remains separately authorised and the test transport cannot leave CI.
    await enableSyntheticProvider('QLD — Fuel Price Reporting','QLD');
    if(multiOnly)await enableSyntheticProvider('Western Australia — FuelWatch RSS Connection','WA');
    if(multiOnly){
     const entries=await waitFor(async()=>{const v=await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'});return v.length===3&&v.every(e=>e.state==='loaded')?v:false;},'both provider entries and owner loaded');
     assert(entries.some(e=>e.title==='QLD — Fuel Price Reporting'));
     assert(entries.some(e=>e.title==='Western Australia — FuelWatch RSS Connection'));
     results.push({device,journey:'fresh native setup with independent QLD and WA providers',outcome:'PASS'});
     await waitFor(async()=>{
      const states=await page.evaluate(()=>Object.values(document.querySelector('home-assistant').hass.states));
      return states.some(state=>state.entity_id.startsWith('sensor.') && state.attributes.station_name==='Synthetic station');
     },'populated synthetic provider store',480000);
     await new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>reject(Error('Synthetic Core did not stop')),30000);
      worker.once('exit',()=>{clearTimeout(timer);resolve();});worker.kill('SIGINT');
     });
     const migration=spawnSync(python,['-X','utf8','-B',path.join(__dirname,'migrate_synthetic_journal.py'),descriptor],
      {cwd:source,encoding:'utf8',timeout:60000});
     assert.equal(migration.status,0,'Synthetic journal migration failed: '+safeText(migration.stderr||''));
     workerError=null;
     worker=spawn(python,['-X','utf8','-B',helper,'serve',descriptor],{cwd:source,stdio:['ignore',log,log]});
     worker.once('error',error=>{workerError=error;});
     await waitFor(async()=>{const state=await pollStatus();return state?.native_dialogs?.status==='ready'&&state;},
      'multi-provider synthetic Core restarted',180000);
     await page.reload();
     await page.waitForFunction(()=>document.querySelector('home-assistant')?.hass?.callWS, null, {timeout:120000});
     await waitFor(async()=>{const v=await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'});return v.length===3&&v.every(e=>e.state==='loaded');},'restarted provider entries loaded');
     await verifyPanelAndDiagnostics(['QLD — Fuel Price Reporting','Western Australia — FuelWatch RSS Connection']);
     results.push({device,journey:'populated multi-provider restart: real panel and both native diagnostics',outcome:'PASS'});
     await context.close();page=null;return results;
    }
    // Disable the optional interface through the real native integration flow.
    let ownerRow=await entryRow('FPA — Fuel Search');last=null;
    await ownerRow.getByRole('button',{name:'Configure',exact:true}).click();await step('init');
    await dialog().getByText('Dedicated FPA interface',{exact:true}).last().click();await step('interface');
    const panelSwitch=dialog().getByRole('checkbox',{name:'Show the dedicated FPA interface'});
    if(await panelSwitch.isChecked())await panelSwitch.press('Space');
    await submit();await waitFor(()=>last?.type==='create_entry','native interface disabled');await finish();
    const sensorStates=await waitFor(async()=>{
     const states=await page.evaluate(()=>Object.values(document.querySelector('home-assistant').hass.states));
     const matching=states.filter(state=>state.entity_id.startsWith('sensor.') &&
      state.attributes.station_name==='Synthetic station' &&
      state.attributes.canonical_fuel==='premium_diesel');
     return matching.length>=2 ? matching : false;
    },'Home monitoring price sensors from accounted synthetic acquisition',480000);
    for(const sensor of sensorStates){
     assert.equal(Number(sensor.state),1.599);
     assert.equal(sensor.attributes.unit_of_measurement,'AUD/L');
     assert.equal(sensor.attributes.provider,'QLD');
     assert.equal(sensor.attributes.radius_km,35);
    }
    assert.equal(await page.getByRole('link',{name:'Fuel Prices Atlas',exact:true}).count(),0);
    results.push({device,journey:'native first Home sensor prices with interface disabled',outcome:'PASS'});
    results.push({device,journey:'native provider setup starts paused and requires explicit enablement',outcome:'PASS'});
   }
   let row;
   if(includes('backup')){
    stage=device+' Settings backup with price panel disabled';
    async function configureOwner(){
     row=await entryRow('FPA — Fuel Search');last=null;
     await row.getByRole('button',{name:'Configure',exact:true}).click();await step('init');
   }
   async function enableInterface(enabled){
    await configureOwner();
    await dialog().getByText('Dedicated FPA interface',{exact:true}).last().click();await step('interface');
    const toggle=dialog().getByRole('checkbox',{name:'Show the dedicated FPA interface'});
    // HA's checked icon overlays the internal input. Use its keyboard control.
    if(await toggle.isChecked()!==enabled)await toggle.press('Space');
    await waitFor(async()=>await toggle.isChecked()===enabled,'interface checkbox changed');
    await submit();await waitFor(()=>last?.type==='create_entry','actual interface setting saved');await finish();
   }
   await enableInterface(false);
   assert.equal(await page.getByRole('link',{name:'Fuel Prices Atlas',exact:true}).count(),0);
   await configureOwner();
   await dialog().getByText('Backup & Restore',{exact:true}).click();
   const backupLink=dialog().getByRole('link',{name:'Open FPA Backup & Restore'});
   await backupLink.click();
   await page.waitForURL(origin+'/fpa-settings-backup');
   const backup=page.locator('fpa-settings-backup');
   // Only seed a browser-local preference. Native API writes still come from the real UI.
   const browserKeys=await page.evaluate(()=>{
    const hass=document.querySelector('home-assistant').hass;
    const key='fpa.navigation.v2.'+JSON.stringify([hass.hassUrl('/'),hass.user.id]);
    const otherUser='fpa.navigation.v2.'+JSON.stringify([hass.hassUrl('/'),'synthetic-other-user']);
    const otherInstallation='fpa.navigation.v2.'+JSON.stringify(['https://synthetic.invalid/','synthetic-other-user']);
    localStorage.setItem(key,JSON.stringify({preferred:'waze'}));
    localStorage.setItem(otherUser,JSON.stringify({preferred:'apple'}));
    localStorage.setItem(otherInstallation,JSON.stringify({preferred:'google'}));
    return {key,otherUser,otherInstallation};
   });
   const browserKey=browserKeys.key;
   const download=page.waitForEvent('download');
   await backup.getByRole('button',{name:'Save FPA settings (YAML)'}).click();
   const exported=await download;
   const backupFile=await exported.path();
   assert.match(fs.readFileSync(backupFile,'utf8'),/^format: fpa.settings$/m);
   assert.equal(await page.getByRole('link',{name:'Fuel Prices Atlas',exact:true}).count(),0);
   await page.evaluate(key=>localStorage.setItem(key,JSON.stringify({preferred:'apple'})),browserKey);
   await backup.locator('input[type=file]').setInputFiles(backupFile);
   await backup.getByRole('button',{name:'Preview restore'}).click();
   await backup.getByText('Review the changes and confirm to apply.').waitFor();
   page.once('dialog',prompt=>prompt.accept());
   await backup.getByRole('button',{name:'Apply restore'}).click();
   await backup.getByText('Home Assistant settings and browser preferences restored.').waitFor();
   assert.equal(await page.evaluate(key=>JSON.parse(localStorage.getItem(key)).preferred,browserKey),'waze');
   assert.deepEqual(await page.evaluate(keys=>[JSON.parse(localStorage.getItem(keys.otherUser)).preferred,
    JSON.parse(localStorage.getItem(keys.otherInstallation)).preferred],browserKeys),['apple','google']);
   const separateBrowser=await browser.newContext({serviceWorkers:'block'});
   try{
    await separateBrowser.route('**/*',route=>new URL(route.request().url()).origin===origin?route.continue():route.abort());
    const otherPage=await separateBrowser.newPage();await otherPage.goto(origin+'/auth/authorize');
    assert.equal(await otherPage.evaluate(key=>localStorage.getItem(key),browserKey),null);
   }finally{await separateBrowser.close();}
   await backup.getByRole('link',{name:'Back to FPA integration settings'}).click();
   await page.waitForURL(origin+'/config/integrations/integration/fuel_prices_atlas');
   await enableInterface(true);
   await page.goto(origin+'/fuel-prices-atlas');
   // The actual panel consumes the same export produced through HA Settings.
   const panel=page.locator('fuel-prices-atlas');
   await panel.locator('a[href="#fpa-settings"]').click();
   await panel.locator('.backup-settings > summary').click();
   await panel.locator('.backup-settings input[type=file]').setInputFiles(backupFile);
   await panel.getByRole('button',{name:'Preview restore'}).click();
   await panel.getByText('No settings changes are needed.').waitFor();
   // Exercise an actual apply through the dedicated panel using the Settings export.
   await page.evaluate(key=>localStorage.setItem(key,JSON.stringify({preferred:'apple'})),browserKey);
   await panel.getByRole('button',{name:'Preview restore'}).click();
   await panel.getByText('Review the changes and confirm to apply.').waitFor();
   page.once('dialog',prompt=>prompt.accept());
   await panel.getByRole('button',{name:'Apply restore'}).click();
   await panel.getByText('Home Assistant settings and browser preferences restored.').waitFor();
   assert.equal(await page.evaluate(key=>JSON.parse(localStorage.getItem(key)).preferred,browserKey),'waze');
   const panelDownload=page.waitForEvent('download');
   await panel.getByRole('button',{name:'Save FPA settings (YAML)'}).click();
   const panelFile=await (await panelDownload).path();
   const panelYaml=fs.readFileSync(panelFile,'utf8');
   assert.match(panelYaml,/^format: fpa.settings$/m);
   assert.match(panelYaml,/^  default_radius_km: [0-9.]+$/m);
   const updatedYaml=panelYaml.replace(/^  default_radius_km: [0-9.]+$/m,'  default_radius_km: 47');
   await page.evaluate(key=>localStorage.setItem(key,JSON.stringify({preferred:'apple'})),browserKey);
   await configureOwner();
   await dialog().getByText('Backup & Restore',{exact:true}).click();
   await dialog().getByRole('link',{name:'Open FPA Backup & Restore'}).click();
   await page.waitForURL(origin+'/fpa-settings-backup');
   const again=page.locator('fpa-settings-backup');
   async function assertRestoredRadius(){
    const download=page.waitForEvent('download');
    await again.getByRole('button',{name:'Save FPA settings (YAML)'}).click();
    assert.match(fs.readFileSync(await (await download).path(),'utf8'),/^  default_radius_km: 47(?:\.0)?$/m);
   }
   await again.locator('input[type=file]').setInputFiles({
    name:'fpa-settings.yaml',mimeType:'application/yaml',buffer:Buffer.from(updatedYaml),
   });
   await again.getByRole('button',{name:'Preview restore'}).click();
   await again.getByText('Review the changes and confirm to apply.').waitFor();
   // Fail a real browser write after the genuine HA endpoint has applied.
   await page.evaluate(key=>{
    const original=Storage.prototype.setItem;
    window.fpaRestoreStorage=()=>{Storage.prototype.setItem=original;};
    Storage.prototype.setItem=function(name,value){
     if(name===key)throw new DOMException('Synthetic failure','QuotaExceededError');
     return original.call(this,name,value);
    };
   },browserKey);
   page.once('dialog',prompt=>prompt.accept());
   await again.getByRole('button',{name:'Apply restore'}).click();
   await again.getByText(/Browser preferences could not be verified/).waitFor();
   assert.equal(await page.evaluate(key=>JSON.parse(localStorage.getItem(key)).preferred,browserKey),'apple');
   await assertRestoredRadius();
   await page.evaluate(()=>window.fpaRestoreStorage());
   await again.getByRole('button',{name:'Preview restore'}).click();
   await again.getByText('Review the changes and confirm to apply.').waitFor();
   page.once('dialog',prompt=>prompt.accept());
   await again.getByRole('button',{name:'Apply restore'}).click();
   await again.getByText('Home Assistant settings and browser preferences restored.').waitFor();
   assert.equal(await page.evaluate(key=>JSON.parse(localStorage.getItem(key)).preferred,browserKey),'waze');
   await assertRestoredRadius();
   await again.getByRole('link',{name:'Back to FPA integration settings'}).click();
   await page.waitForURL(origin+'/config/integrations/integration/fuel_prices_atlas');
   results.push({device,journey:'both backup entry points, reverse interchange and failed browser write retry',outcome:'PASS'});
   results.push({device,journey:'Settings backup with panel disabled, return, and dedicated-panel preview',outcome:'PASS'});
   }
   if(includes('onboarding')){
    stage=device+' native Home monitor administration';
    row=await entryRow('FPA — Fuel Search');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('init');
    await dialog().getByText('Favourites and area monitors',{exact:true}).click();await step('native_management');
    await dialog().getByText('Area monitors',{exact:true}).click();await step('native_areas');
    await select('Area monitor','Home');await submit();await step('native_area_edit');
    await dialog().locator('ha-selector-number input[type=number]').fill('36');
    await submit();await step('native_management');
    await dialog().getByText('Favourites',{exact:true}).click();await step('native_favourites');
    await submit();await step('native_favourite_search');
    await nativeInput('text').fill('Synthetic station');await submit();await step('native_favourite_choose');
    await select('Station','Synthetic station');await submit();await step('native_management');
    await dialog().getByText('Price statistics',{exact:true}).click();await step('native_statistics');
    await select('Coverage','Queensland');
    const statisticsSwitch=dialog().getByRole('checkbox',{name:'Enable statistics sensors'});
    if(!await statisticsSwitch.isChecked())await statisticsSwitch.press('Space');
    await submit();await step('native_management');
    await cancel();
    // The dedicated panel reads the same authoritative configuration that the
    // native options flow just updated; it must not have a separate copy.
    row=await entryRow('FPA — Fuel Search');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('init');
    await dialog().getByText('Dedicated FPA interface',{exact:true}).last().click();await step('interface');
    const interfaceToggle=dialog().getByRole('checkbox',{name:'Show the dedicated FPA interface'});
    if(!await interfaceToggle.isChecked())await interfaceToggle.press('Space');
    await submit();await waitFor(()=>last?.type==='create_entry','interface enabled for consistency check');await finish();
    await page.goto(origin+'/fuel-prices-atlas');
    const panel=page.locator('fuel-prices-atlas');
    await panel.waitFor();
    // The shell's expanded attribute means docked preference, not drawer
    // visibility. If the actual modal drawer is open, dismiss its backdrop.
    const shell=page.locator('home-assistant-main');
    if(await shell.evaluate(node=>node.shadowRoot?.querySelector('ha-drawer')?.open===true&&node.hasAttribute('modal'))){
     await page.mouse.click(width-8,height-8);
     await waitFor(()=>shell.evaluate(node=>node.shadowRoot?.querySelector('ha-drawer')?.open!==true),'HA phone navigation drawer closed');
    }
    await panel.locator('a[href="#fpa-stats"]').click();
    await waitFor(()=>panel.evaluate(element=>element.monitorData?.favourites?.some(item=>item.name==='Synthetic station')
     && element.monitorData?.monitors?.some(item=>item.id==='home-default' && item.radius===36)
     && element.monitorData?.statistics?.jurisdiction==='QLD' && element.monitorData.statistics.sensors===true),
     'dedicated interface reads native monitor changes');
    stage=device+' native FPA storage summary';
    const storage=panel.locator('#stats details.stats-section').filter({hasText:'FPA storage'});
    await storage.locator('summary').first().click();
    await storage.getByRole('button',{name:'Measure storage'}).click();
    await storage.getByText(/^(Complete scan of known FPA storage locations|Partial measurement, not a total):/).waitFor();
    await storage.getByText(/^Measurement finished /).waitFor();
    assert.match(await storage.innerText(),/Recorder, backups/);
    results.push({device,journey:'native FPA storage measurement and exclusions',outcome:'PASS'});
    await panel.locator('.header-back').click();
    await panel.locator('a[href="#fpa-settings"]').click();
    await panel.locator('.location-management > summary').click();
    // Record only synthetic geometry and shell state to distinguish a real HA
    // phone drawer overlay from a product layout or scrolling failure.
    const monitorSummary=panel.locator('.location-management').getByText('Area price monitors',{exact:true});
    await monitorSummary.scrollIntoViewIfNeeded();
    const hit=await monitorSummary.evaluate(node=>{
     const r=node.getBoundingClientRect(),x=Math.max(0,Math.min(innerWidth-1,r.left+r.width/2)),y=Math.max(0,Math.min(innerHeight-1,r.top+r.height/2));
     let root=document,top;const hit=[];
     while((top=root.elementFromPoint(x,y))){hit.push({tag:top.tagName.toLowerCase(),modal:top.hasAttribute('modal'),expanded:top.hasAttribute('expanded')});if(!top.shadowRoot)break;root=top.shadowRoot;}
     return {viewport:[innerWidth,innerHeight],target:[r.left,r.top,r.width,r.height],hit};
    });
    const drawerOpen=await shell.evaluate(node=>node.shadowRoot?.querySelector('ha-drawer')?.open===true);
    console.log('Synthetic HA shell hit test',JSON.stringify({device,drawerOpen,...hit}));
    // Real pointer input and the resulting open state witness actual behaviour;
    // this also distinguishes a Chromium shadow hit-test mismatch from an
    // overlay that genuinely blocks the user.
    const box=await monitorSummary.boundingBox();assert(box);
    await page.mouse.click(box.x+box.width/2,box.y+box.height/2);
    await waitFor(()=>monitorSummary.evaluate(node=>node.parentElement?.open===true),'area monitor category opened by pointer');
    await panel.getByRole('button',{name:'Edit monitor Home',exact:true}).click();
    const editor=panel.locator('dialog[open]');
    await editor.getByLabel('Radius (km)').fill('37');
    await editor.getByRole('button',{name:'Save monitor'}).click();
    await waitFor(async()=>!await editor.count(),'dedicated monitor saved');
    row=await entryRow('FPA — Fuel Search');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('init');
    await dialog().getByText('Favourites and area monitors',{exact:true}).click();await step('native_management');
    await dialog().getByText('Area monitors',{exact:true}).click();await step('native_areas');
    await select('Area monitor','Home');await submit();await step('native_area_edit');
    assert.equal(await dialog().locator('ha-selector-number input[type=number]').inputValue(),'37');
    await cancel();
    results.push({device,journey:'native and dedicated monitor, favourite and statistics consistency',outcome:'PASS'});
    stage=device+' dedicated favourite edit and persistence';
    await page.goto(origin+'/fuel-prices-atlas');await panel.waitFor();
    if(await shell.evaluate(node=>node.shadowRoot?.querySelector('ha-drawer')?.open===true&&node.hasAttribute('modal'))){
     await page.mouse.click(width-8,height-8);
     await waitFor(()=>shell.evaluate(node=>node.shadowRoot?.querySelector('ha-drawer')?.open!==true),'HA phone navigation drawer closed after return');
    }
    await panel.locator('a[href="#fpa-stats"]').click();
    const favouriteBefore=await waitFor(()=>panel.evaluate(element=>{
     const item=element.monitorData?.favourites?.find(value=>value.name==='Synthetic station');
     return item?{id:item.id,identity:item.identity}:false;
    }),'synthetic favourite loaded before edit');
    await panel.locator('.header-back').click();
    await panel.locator('a[href="#fpa-locations"]').click();
    await panel.locator('#locations').getByRole('button',{name:'Edit Locations',exact:true}).click();
     const favouriteSummary=panel.locator('.location-management').getByText('Favourite stations',{exact:true});
     await favouriteSummary.scrollIntoViewIfNeeded();
     const favouriteHit=await favouriteSummary.evaluate(node=>{
      const r=node.getBoundingClientRect(),x=Math.max(0,Math.min(innerWidth-1,r.left+r.width/2)),y=Math.max(0,Math.min(innerHeight-1,r.top+r.height/2));
      let root=document,top;const hit=[];
      while((top=root.elementFromPoint(x,y))){hit.push({tag:top.tagName.toLowerCase(),modal:top.hasAttribute('modal'),expanded:top.hasAttribute('expanded')});if(!top.shadowRoot)break;root=top.shadowRoot;}
      return {viewport:[innerWidth,innerHeight],target:[r.left,r.top,r.width,r.height],hit};
     });
     console.log('Synthetic HA favourite hit test',JSON.stringify({device,...favouriteHit}));
     assert.equal(await favouriteSummary.evaluate(node=>node.parentElement?.open),false,'Favourite category initially closed');
     const favouriteBox=await favouriteSummary.boundingBox();assert(favouriteBox);
     await page.mouse.click(favouriteBox.x+favouriteBox.width/2,favouriteBox.y+favouriteBox.height/2);
     await waitFor(()=>favouriteSummary.evaluate(node=>node.parentElement?.open===true),'favourite category opened by pointer');
    await panel.getByRole('button',{name:'Edit favourite Synthetic station',exact:true}).click();
    const favouriteEditor=panel.locator('dialog[open]');
    await favouriteEditor.getByLabel('Name',{exact:true}).fill('Synthetic station renamed');
    await favouriteEditor.getByRole('button',{name:'Save favourite'}).click();
    await favouriteEditor.getByText('Favourite saved.',{exact:true}).waitFor();
    await favouriteEditor.getByRole('button',{name:'Cancel',exact:true}).click();
    await page.reload();await panel.waitFor();await panel.locator('a[href="#fpa-stats"]').click();
    const favouriteAfter=await waitFor(()=>panel.evaluate(element=>{
     const item=element.monitorData?.favourites?.find(value=>value.name==='Synthetic station renamed');
     return item?{id:item.id,identity:item.identity}:false;
    }),'renamed favourite loaded after reload');
    assert.deepEqual(favouriteAfter,favouriteBefore,'Favourite identity must survive an actual edit and reload');
    results.push({device,journey:'dedicated favourite edit preserves identity across reload',outcome:'PASS'});
    stage=device+' native update settings Help';
    row=await entryRow('QLD — Fuel Price Reporting');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('provider_settings');
    await dialog().getByText('Update settings Help',{exact:true}).click();await step('routine_help');
    await dialog().getByText('FPA request limit',{exact:true}).waitFor();
    await dialog().getByText(/Disabling updates pauses price collection/).waitFor();
    const further=dialog().getByRole('link',{name:'Fuel Prices Atlas — Help and documentation'});
    assert.equal(await further.getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/CONFIGURATION.md');
    assert(await dialog().locator('li').count()>=3);
    await cancel();
    results.push({device,journey:'native update Help and public documentation link',outcome:'PASS'});
    stage=device+' native FPA setup Help';
    row=await entryRow('FPA — Fuel Search');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('init');
    await dialog().getByText('Help and setup guidance',{exact:true}).click();await step('help');
    await dialog().getByText('Provider setup',{exact:true}).waitFor();
    await dialog().getByText('Search locations',{exact:true}).waitFor();
    const setupHelp=dialog().getByRole('link',{name:'Fuel Prices Atlas — Help and documentation'});
    assert.equal(await setupHelp.getAttribute('href'),'https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/PROVIDERS.md');
    assert(await dialog().locator('li').count()>=3);
    await cancel();
    results.push({device,journey:'native FPA setup Help and public documentation link',outcome:'PASS'});
    stage=device+' provider pause and resume';
    async function updateProvider(enabled){
     row=await entryRow('QLD — Fuel Price Reporting');last=null;
     await row.getByRole('button',{name:'Configure',exact:true}).click();await step('provider_settings');
     await dialog().getByText('Automatic fuel-price updates',{exact:true}).click();await step('routine_updates');
     const toggle=dialog().getByRole('checkbox',{name:'Enable automatic fuel-price updates'});
     if(await toggle.isChecked()!==enabled)await toggle.press('Space');
     await submit();await waitFor(()=>last?.type==='create_entry','provider update setting saved');await finish();
    }
    await updateProvider(false);
    const providerEntry=(await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'}))
     .find(entry=>entry.title==='QLD — Fuel Price Reporting');
    assert(providerEntry);
    // Exercise HA's supported reload service while paused; the entry must not
    // silently reactivate after the integration lifecycle transition.
    await page.evaluate(entryId=>document.querySelector('home-assistant').hass.callService(
     'homeassistant','reload_config_entry',{entry_id:entryId}),providerEntry.entry_id);
    await waitFor(async()=>{
     const entries=await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'});
     return entries.some(entry=>entry.entry_id===providerEntry.entry_id&&entry.state==='loaded');
    },'paused provider reloaded');
    // Exercise the real native recovery confirmation while acquisition is
    // disabled. This must explain the refusal rather than imply an attempt.
    row=await entryRow('QLD — Fuel Price Reporting');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('provider_settings');
    await dialog().getByText('Automatic fuel-price updates',{exact:true}).click();await step('routine_updates');
    await dialog().getByText('Advanced',{exact:true}).click();
    await dialog().getByRole('checkbox',{name:'I reviewed any interrupted request; retain its charge and authorise one recovery attempt if permitted'}).press('Space');
    await submit();await step('routine_recovery_result');
    await dialog().getByText(/Automatic updates are off/).waitFor();
    await dialog().getByRole('button',{name:'Done',exact:true}).last().click();
    await waitFor(()=>last?.type==='create_entry','recovery refusal acknowledged');await finish();
    results.push({device,journey:'native recovery refusal explains disabled updates',outcome:'PASS'});
    row=await entryRow('QLD — Fuel Price Reporting');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('provider_settings');
    await dialog().getByText('Automatic fuel-price updates',{exact:true}).click();await step('routine_updates');
    assert.equal(await dialog().getByRole('checkbox',{name:'Enable automatic fuel-price updates'}).isChecked(),false);
    await cancel();
    const homeSensors=await page.evaluate(()=>Object.values(document.querySelector('home-assistant').hass.states)
     .filter(state=>state.entity_id.startsWith('sensor.fpa_home_')&&state.attributes.station_name==='Synthetic station')
     .map(state=>({id:state.entity_id,state:state.state,unit:state.attributes.unit_of_measurement})).sort((a,b)=>a.id.localeCompare(b.id)));
    assert.equal(homeSensors.length,2);
    // Restart the actual isolated Core process with the same owned config and
    // journal, rather than creating a new installation or seeding its outcome.
    await new Promise((resolve,reject)=>{
     const timer=setTimeout(()=>reject(Error('Synthetic Core did not stop')),30000);
     worker.once('exit',()=>{clearTimeout(timer);resolve();});worker.kill('SIGINT');
    });
    // Migrate only this stopped, descriptor-validated synthetic installation.
    // The following real Core restart must restore the resulting v2 journal.
    const migration=spawnSync(python,['-X','utf8','-B',path.join(__dirname,'migrate_synthetic_journal.py'),descriptor],
     {cwd:source,encoding:'utf8',timeout:60000});
    assert.equal(migration.status,0,'Synthetic journal migration failed: '+safeText(migration.stderr||''));
    workerError=null;
    worker=spawn(python,['-X','utf8','-B',helper,'serve',descriptor],{cwd:source,stdio:['ignore',log,log]});
    worker.once('error',error=>{workerError=error;});
    await waitFor(async()=>{const state=await pollStatus();return state?.native_dialogs?.status==='ready'&&state;},
     'synthetic Core restarted',180000);
    await page.reload();
    await waitFor(async()=>{
     const actual=await page.evaluate(()=>Object.values(document.querySelector('home-assistant')?.hass?.states||{})
      .filter(state=>state.entity_id.startsWith('sensor.fpa_home_')&&state.attributes.station_name==='Synthetic station')
      .map(state=>({id:state.entity_id,state:state.state,unit:state.attributes.unit_of_measurement})).sort((a,b)=>a.id.localeCompare(b.id)));
     return JSON.stringify(actual)===JSON.stringify(homeSensors);
    },'Home sensor values and identities restored after Core restart',120000);
    // Exercise actual HA diagnostics HTTP alongside the real FPA catalog on
    // the existing restarted installation; never include diagnostic bodies in
    // artifacts. The deterministic lock-order test controls the race separately.
    await verifyPanelAndDiagnostics(['QLD — Fuel Price Reporting']);
    row=await entryRow('QLD — Fuel Price Reporting');last=null;
    await row.getByRole('button',{name:'Configure',exact:true}).click();await step('provider_settings');
    await dialog().getByText('Automatic fuel-price updates',{exact:true}).click();await step('routine_updates');
    assert.equal(await dialog().getByRole('checkbox',{name:'Enable automatic fuel-price updates'}).isChecked(),false);
    await cancel();await updateProvider(true);
    results.push({device,journey:'provider pause persists across reload and Core restart and can resume',outcome:'PASS'});
   }
   if(includes('saved-place')){
    stage=device+' saved map place';row=await entryRow('FPA — Fuel Search');await row.getByRole('button',{name:'Menu',exact:true}).click();await row.locator('ha-dropdown-item[value="subentry_saved_location"]').click();await step('user');await dialog().getByText('Choose a point and radius on the map',{exact:true}).click();await step('map');await nativeInput('name').fill('SYNTHETIC '+device+' place');const map=dialog().getByRole('region',{name:'Map',exact:true});const point=dialog().locator('ha-selector-location input[type=number]');const previousPoint=await point.evaluateAll(nodes=>nodes.map(n=>n.value));await map.click({position:{x:120,y:100}});await waitFor(async()=>JSON.stringify(await point.evaluateAll(nodes=>nodes.map(n=>n.value)))!==JSON.stringify(previousPoint),'native map click updated selected point');if(!noScreenshots)await page.screenshot({path:path.join(out,'native-'+engine+'-'+device+'-location.png')});await submit();await waitFor(()=>last?.type==='create_entry','actual saved place');await finish();results.push({device,journey:'native map selector and saved place',outcome:'PASS'});
   }
   if(includes('cancellation')){
    const savedBeforeCancel=await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'});
    stage=device+' cancellation and reopening';await add();if(!noScreenshots)await page.screenshot({path:path.join(out,'native-'+engine+'-'+device+'-cancel.png')});await cancel();await add();await step('consumer_country');await cancel();
    // Real browser navigation is an additional exit route, with no synthetic
    // flow response or replacement of Core's saved-state APIs.
    await page.goto(origin+'/config/integrations/integration/fuel_prices_atlas');await page.goto(origin+'/config/integrations/dashboard');await page.goBack();await page.locator('ha-config-entry-row').first().waitFor();
    const savedAfterCancel=await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'});assert.deepEqual(savedAfterCancel.map(e=>e.entry_id).sort(),savedBeforeCancel.map(e=>e.entry_id).sort());results.push({device,journey:'cancel, reopen and browser Back with retained entries',outcome:'PASS'});
   }
   if(includes('provider-reconfigure')){
    stage=device+' provider reconfigure';row=await entryRow('QLD — Fuel Price Reporting');await row.getByRole('button',{name:'Menu',exact:true}).click();await row.locator('ha-dropdown-item[value="reconfigure"]').click();await step('reconfigure');await nativeInput('subscriber_token').fill('SYNTHETIC-UPDATED');await submit();await waitFor(()=>last?.type==='abort','actual provider reconfiguration');await finish();results.push({device,journey:'native provider reconfigure',outcome:'PASS'});
   }
   const entries=await waitFor(async()=>{const value=await readNative({type:'config_entries/get',domain:'fuel_prices_atlas'});return value.length===2&&value.every(e=>e.state==='loaded')?value:false;},'genuine saved entries loaded after native reconfiguration');
   const owner=entries.find(e=>e.title==='FPA — Fuel Search');assert(owner);const places=await readNative({type:'config_entries/subentries/list',entry_id:owner.entry_id});if(includes('saved-place'))assert(places.some(p=>p.title==='SYNTHETIC '+device+' place'));
   if(!noScreenshots)await page.screenshot({path:path.join(out,'native-'+engine+'-'+device+'-complete.png')});fs.writeFileSync(path.join(out,'native-'+engine+'-'+device+'-steps.json'),JSON.stringify(observed,null,2));const deviceResults=results.filter(r=>r.device===device);console.log(JSON.stringify({native_ui:deviceResults.every(r=>r.outcome==='PASS')?'PASS':'INCOMPLETE',engine,device,source_commit:revision,journeys:deviceResults,entries:entries.length,saved_places:places.length}));await context.close();page=null;
  }
  if(includes('onboarding')){
   const coreLog=fs.readFileSync(logPath,'utf8');
   assert(!/Task exception was never retrieved[\s\S]{0,1500}status_inputs_changed/.test(coreLog),
    'Status projection churn must not escape from a background sensor task');
  }
  const incomplete=results.filter(result=>result.outcome!=='PASS');
  if(incomplete.length){
   stage='native journey acceptance';
   throw Error(incomplete.map(result=>result.journey+': '+result.reason).join('; '));
  }
  return results;
 }catch(error){let aria='<page unavailable>',location=null,controls=[];if(page){if(!noScreenshots)await page.screenshot({path:path.join(out,'native-'+engine+'-failure.png')}).catch(()=>{});aria=safeText(await page.locator('body').ariaSnapshot().catch(()=>'<unavailable>')).split('\n').filter(line=>!/password|subscriber.token|client.secret|access.token/i.test(line)).join('\n').slice(0,5000);controls=await page.locator('input').evaluateAll(nodes=>nodes.slice(0,30).map(n=>({name:n.name.slice(0,80),type:n.type,id:n.id.slice(0,80),required:n.required}))).catch(()=>[]);const url=new URL(page.url());location=url.origin+url.pathname;fs.writeFileSync(path.join(out,'native-'+engine+'-failure.txt'),'Stage: '+stage+'\n'+aria);}const backendTail=safeText(fs.readFileSync(logPath,'utf8')).split('\n').filter(line=>!line.includes('aiohttp.access')).slice(-80).join('\n').slice(-16000);console.error(JSON.stringify({native_ui:'FAIL',engine,source_commit:revision,stage,url:location,last_flow:lastObserved,worker_exit_code:worker.exitCode,worker_exit_signal:worker.signalCode,last_transport_error:lastTransportError,controls,aria,backend_tail:backendTail}));
  if(process.platform==='linux'&&(stage==='Core availability'||stage==='genuine frontend bootstrap'||/_acl|private.*acl/i.test(backendTail))){
   const probe=spawnSync(python,['-c',`import os,sys,json,stat
from pathlib import Path
p=Path(sys.argv[1]); rows=[]
for item in (p,*p.parents):
 s=item.lstat(); row=dict(path=str(item),mode=oct(stat.S_IMODE(s.st_mode)),uid=s.st_uid,gid=s.st_gid,symlink=stat.S_ISLNK(s.st_mode))
 try: row['acl_attributes']=[n for n in os.listxattr(item,follow_symlinks=False) if 'acl' in n.lower()]
 except OSError as e: row['xattr_errno']=e.errno
 rows.append(row)
print(json.dumps(dict(euid=os.geteuid(),ancestors=rows)))`,parent],{encoding:'utf8',timeout:5000});
   console.error('Native fixture read-only placement check: '+safeText(probe.stdout||probe.stderr).slice(-8000));
  }
  throw Error('Native '+engine+' '+stage+': '+safeText(error.message));}
 finally{if(browser)await browser.close();if(worker.exitCode===null&&worker.signalCode===null){await new Promise(resolve=>{const timer=setTimeout(resolve,10000);worker.once('exit',()=>{clearTimeout(timer);resolve();});worker.kill('SIGINT');});if(worker.exitCode===null&&worker.signalCode===null)worker.kill('SIGKILL');}fs.closeSync(log);fs.writeFileSync(path.join(out,'native-'+engine+'-results.json'),JSON.stringify({source_commit:revision,synthetic:true,selected,stage,results,blocked_external_requests:blocked,workspace},null,2));}
}
module.exports={runNative,selection,collectNativeResults};
if(require.main===module){
 const [out,engine,journey,...extra]=process.argv.slice(2);
 if(extra.length||!journey||journey==='all'||!['chromium','webkit'].includes(engine)){
  console.error('Usage: test_native_ui.cjs OUTPUT chromium|webkit JOURNEY');
  process.exitCode=2;
 }else{
  runNative({out,engine,journey}).catch(error=>{
   console.error(error.message);
   process.exitCode=1;
  });
 }
}
