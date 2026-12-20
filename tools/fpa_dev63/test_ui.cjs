/* Isolated browser acceptance using synthetic HA responses. */
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const {runJourneys,journeys}=require('./ui_journeys.cjs');
const {extra}=require('./extra_journeys.cjs');
const {ownerJourneys,dev70Journeys}=require('./owner_journeys.cjs');
const tempRoot=process.env.FPA_UI_TEMP||path.join(__dirname,'_runtime','browser-temp');fs.mkdirSync(tempRoot,{recursive:true});process.env.TEMP=tempRoot;process.env.TMP=tempRoot;
const playwright = require(process.env.FPA_PLAYWRIGHT || 'playwright');

const baseline = process.argv.includes('--baseline');
const component=(process.argv[4]&&!process.argv[4].startsWith('--')?process.argv[4]:null)||process.env.FPA_COMPONENT||path.resolve(__dirname,'../../custom_components/fuel_prices_atlas');
const fixture = require('../fpa_dev48_consolidated/verification/ui-fixture.json');
const assets = Object.fromEntries(['frontend_datetime.js','consumer_ui.js','atlas_ui.js','monitor_ui.js','fuelcheck_panel.js']
 .map(name => [name, fs.readFileSync(path.join(component,name),'utf8')]));
const {version,domain} = require(path.join(component,'manifest.json'));
const tag = domain === 'fuel_prices_atlas' ? 'fuel-prices-atlas' : 'fpa-fuelcheck-review';
const engine = process.argv[2] || 'webkit';
const origin = process.env.FPA_UI_ORIGIN || 'http://fpa-review.invalid:8123';
const output=path.join(process.env.FPA_UI_EVIDENCE||path.join(__dirname,'evidence'),process.env.FPA_PHASE||process.argv[3]||'candidate',engine);
const profiles = [
 {name:'phone',width:390,height:844,columns:2,initial:4,more:Number(/\.dev(\d+)/.exec(version)?.[1])>=73?2:4},
 {name:'ipad',width:768,height:1024,columns:3,initial:Number(/\.dev(\d+)/.exec(version)?.[1])>=73?3:6,more:version.includes('.dev72+')?6:3},
 {name:'desktop',width:1920,height:1000,columns:7,initial:version.includes('.dev72+')?6:7,more:version.includes('.dev72+')?6:7},
];
const html = `<meta name="viewport" content="width=device-width, initial-scale=1">
<style>html,body,${tag}{margin:0;height:100%;background:#131313;--primary-text-color:#f5f5f5;
--secondary-text-color:#b6b6b6;--primary-background-color:#131313;--card-background-color:#1b1b1b}</style>
<${tag}></${tag}>`;

const initialiseFixture = ({fixture,version,map,baseline,tag,domain,wa,nt,scenario})=>{
  window.panel=document.querySelector(tag);
  window.calls=[];
  window.period=false;
  window.saveFailure=false;
  window.fixtureFailures=[];window.activeOperations=[];window.historyWaiters=[];
  window.releaseHistory=()=>{window.holdHistory=false;for(const resolve of historyWaiters.splice(0))resolve();};
  const expiry=new Date(Date.now()+600000).toISOString();
  if(wa)window.period=true;
  const acquired=new Date().toISOString();
  const effective=wa?new Date(Date.now()+15*3600000).toISOString():new Date(Date.now()+86400000).toISOString();
  const row={...fixture.nearest.results[0],provider:'NSW',source_domain:'NSW',native_fuel:'U91',canonical_fuel:'u91',
   geographical_jurisdiction:'NSW',acquired_utc:acquired,display_until:expiry,distance_km:1.1,price_exact:'1.739',price_basis:'AUD/L'};
  row.station_phone='+61 2 5550 0100';row.source_instant=null;row.inferred_source_instant='2026-11-01T10:00:00Z';row.source_timezone_interpretation={status:'inferred',operational_use:true};
  window.rows=Array.from({length:23},(_,i)=>({...row,availability:'not_provided',station_code:'synthetic-'+i,station_name:'Example Fuel '+(i+1),directions:{coordinate_basis:'provider_station_record',station_key:'a'.repeat(64),provider:'NSW',source_domain:'NSW',station_code:'synthetic-'+i,latitude:-33.85+i*.001,longitude:151.2}}));
  if(scenario){
   const names=['Harbour Fuel & Convenience','Riverbend Service Centre','Coastal Roadhouse North Entrance Rest Stop','Valley Village Fuel Stop','Riverside Service Station','North Harbour Travel Centre','Coast Highway Travel & Rest Stop'];
   rows=rows.map((item,i)=>({...item,canonical_fuel:scenario.fuel||item.canonical_fuel,
    price_exact:['2.699','2.749','2.719','2.729','2.759','2.689','2.709'][i%7],
    station_name:names[i%names.length]+(i>=names.length?' '+(i+1):''),
    distance_km:[8.9,10.4,17.3,17.8,18.2,18.4,18.9][i%7],
    acquired_utc:new Date(Date.now()-29*60000).toISOString()}));
  }
  if(nt)window.rows=rows.map((item,i)=>({...item,provider:'NT',source_domain:'myfuel_nt.outlets.v1',
    station_code:String(i).padStart(5,'0'),station_name:'Example Darwin Outlet '+(i+1),
    address:'Example Street, Darwin NT 0800',geographical_jurisdiction:null,station_phone:null,
    directions:{...item.directions,provider:'NT',source_domain:'myfuel_nt.outlets.v1',
      station_code:String(i).padStart(5,'0'),latitude:-12.46+i*.001,longitude:130.84},
    source_instant:null,source_update_original:null,inferred_source_instant:null,source_timezone_interpretation:null,
    temporal:{class:'provider_current'},availability:'reported_available',compliance:nt}));
  const point=(days,price)=>({at:new Date(Date.now()-days*86400000).toISOString(),price,kind:price?'price':'gap',temporal_class:'current'});
  window.monitors={revision:0,max_favourites:5,history_max_points_per_favourite:4096,
   favourites:[],monitors:[{id:'home-default',name:'Home',origin:'home',fuel:'u91',radius:30}],statistics:null,
   values:{favourites:{},monitors:{'home-default':{cheapest:rows[0],nearest:rows[1]}},statistics:null}};
  window.backupRequests=[];
  window.hass={
   user:{id:'viewer',is_admin:true},connected:true,hassUrl:()=>location.origin+'/',
   config:wa?{latitude:-31.95,longitude:115.86,time_zone:'Australia/Perth'}:{latitude:-33.86,longitude:151.21,time_zone:'Australia/Sydney'},
   locale:{language:'en-AU'},states:{},
   async callApi(method,endpoint,{operation,payload,...settings}){
    if(endpoint===domain+'/settings_backup'){
     backupRequests.push({operation,...structuredClone(settings)});
     if(operation==='export')return {yaml:'format: fpa.settings\nversion: 1\n'};
     if(operation==='preview')return {can_apply:true,fingerprint:'synthetic-review',changes:[{category:'browser',action:'replace',before:{navigation:'google'},after:{navigation:'waze'}}]};
     if(operation==='apply'&&settings.fingerprint==='synthetic-review'&&settings.yaml.includes('fpa.settings'))return {browser:{navigation:'waze',appearance:{fuel:'#336633'},section_colours:{stats:'#227755'},help:{home:false,find:false,locations:false,stats:true,settings:false},saved_search:{origin:'home',fuel:'u91',radius:9,rank:'cheapest'}}};
     throw Error('Invalid synthetic settings request');
    }
    assertEndpoint(endpoint);
    calls.push({operation,payload:structuredClone(payload)});
    if(operation==='catalog')return {...fixture.catalog,integration_version:version,paged_results:true,compact_results:true,default_origin:'home',default_fuel:scenario?.fuel||'u91',default_radius:scenario?.radius||30,
     presets:[{id:'home',label:'Home',kind:'home'},{id:'saved:1',label:'Weekend cabin',kind:'saved'}],
     location_management:{owner_entry_id:'synthetic',fixed_home:{latitude:-33.86,longitude:151.21},home_jurisdiction:'NSW'}};
    if(operation==='status')return {domains:wa?{...fixture.nearest.domains,WA:{coverage_status:'metropolitan_only',cache_state:'acquired_cache'}}:fixture.nearest.domains};
    if(operation==='issues')return structuredClone(window.issueFixture||{issues:[],preferences:{notifications:true,reminder_minutes:0}});
    if(operation==='issue_action'){
     const value=window.issueFixture||{issues:[],preferences:{notifications:true,reminder_minutes:0}};
     if(payload.preferences)value.preferences=payload.preferences;
     else{const issue=value.issues.find(i=>i.id===payload.id);if(!issue)throw Error('Missing synthetic issue');issue.dismissed=payload.action==='dismiss';issue.acknowledged=payload.action==='acknowledge';}
     window.issueFixture=value;return structuredClone(value);
    }
    if(operation==='lookup')return {matches:[{id:'authored-map',label:'Authored suburb station',latitude:-36.12,longitude:146.78}],total_matches:1};
    if(operation==='monitor_history'){if(window.holdHistory)await new Promise(resolve=>historyWaiters.push(resolve));return structuredClone(monitors);}
    if(operation==='monitors'){const data=structuredClone(monitors);if(!baseline)for(const value of Object.values(data.values.favourites))delete value.points;return data;}
    if(operation==='api_usage')return {providers:[{provider:'NSW',label:'OneGov NSW/ACT/TAS',status:'no_recorded_activity',scope:'One shared source',coverage:'Recorded reservations only',total_requests_charged:0,http_responses_recorded:0,successful_price_publications:0,today:0,month:0,last_28_days:0,local_allowance:null,recorded_outcomes:{},per_operation:{},daily:[],operations:{},outcomes:{}}]};
    if(operation==='favourite_save'){
     const item=payload.value;
     if(saveFailure)throw {status_code:400,body:{error:'invalid_search'}};
     if(monitors.favourites.some(f=>f.identity[2]===item.identity[2]&&f.identity[4]===item.identity[4]))
      throw {status_code:400,body:{error:'favourite_duplicate'}};
     if(monitors.favourites.length===5)throw {status_code:400,body:{error:'favourite_limit'}};
     item.id='f-'+item.identity[2];monitors.favourites.push(item);monitors.revision++;
     monitors.values.favourites[item.id]={current:rows.find(r=>r.station_code===item.identity[2]),
      points:[point(4,'1.719'),point(3,'1.729'),point(2,null),point(1,'1.739'),point(0,'1.699')]};
     return structuredClone(monitors);
    }
    if(operation==='favourite_delete'){
     monitors.favourites=monitors.favourites.filter(f=>f.id!==payload.value.id);monitors.revision++;
     return structuredClone(monitors);
    }
    if(operation==='statistics_preview')return {selection:payload,coverage_complete:false,jurisdictions:['NSW'],
     temporal_groups:window.previewGroups||{current:{count:23,lowest:rows[0],highest:rows.at(-1)}}};
    if(operation!=='query')throw Error('Unexpected operation '+operation);
    const {offset,limit,ranking}=payload.browse;
    const current=wa?rows.map(row=>({...row,provider:'WA',source_domain:'fuelwatch-metro',geographical_jurisdiction:'WA',native_fuel:'1',directions:null})):rows;
    const candidates=payload.mode==='tomorrow'?current.slice(0,6).map(r=>({...r,...(wa?{price_exact:'1.699'}:{}),effective_from:effective,interpretation:'tomorrow_effective_published'})):current;
    return {...fixture.nearest,results:candidates.slice(offset,offset+limit),mode:payload.mode,
     page:{offset,limit,ranking,total:candidates.length,revision:payload.mode},search_state:'prices_available',
     ...(period?{tomorrow_effective_from:effective,price_period:{future_supported:true,state:'available'}}:{})};
   },
  };
  const respond=hass.callApi;
  hass.callApi=async function(...args){
   const operation=args[2]?.operation,active={operation};activeOperations.push(active);
   try{return await respond.apply(this,args);}
   catch(error){fixtureFailures.push({operation,message:error.message||error.body?.error||String(error)});throw error;}
   finally{activeOperations.splice(activeOperations.indexOf(active),1);}
  };
  function assertEndpoint(value){if(value!==domain+'/fuelcheck_review')throw Error('Unexpected endpoint '+value);}
  window.installMap=()=>{
   customElements.define('ha-locations-editor',class extends HTMLElement {
    connectedCallback(){
     this.style.cssText='background:#264b42;color:white;padding:16px;border:1px solid #81b2a4;box-sizing:border-box';
     this.setAttribute('aria-label','Synthetic Home Assistant map surface');
     const pin=document.createElement('button');pin.type='button';pin.textContent='Move synthetic map pin';
     pin.addEventListener('click',()=>this.dispatchEvent(new CustomEvent('location-updated',{detail:{location:[-36.12,146.78]}})));
     this.append(pin);
    }
   });
  };
  if(map)installMap();
  panel.hass=hass;
 };

async function mount(page,{map=true,wa=false,nt=null,scenario=null}={}){
 await page.goto(origin+'/fpa-fuelcheck-review');
 // Each independent journey owns a fresh synthetic browser-storage fixture.
 await page.evaluate(()=>{localStorage.clear();sessionStorage.clear();});
 await page.addScriptTag({content:Object.values(assets).join('\n')});
 await page.evaluate(initialiseFixture,{fixture,version,map,baseline,tag,domain,wa,nt,scenario});
 await page.waitForFunction(()=>panel.ready&&panel.data&&!panel.busy&&panel.appliedKey===panel.searchKeyForResults());
 if(version.includes('.dev73+') || /^v?0\.2\.0b6/.test(version)){
  const measured=await page.evaluate(()=>({width:innerWidth,columns:getComputedStyle(panel.overviewResults).gridTemplateColumns.split(' ').length,phone:matchMedia('(max-width:700px)').matches}));
  const profile=profiles.find(item=>item.width===measured.width);
  if(profile){profile.columns=measured.columns;profile.initial=measured.columns*(measured.phone?2:1);profile.more=measured.columns;}
 }
 return page.locator(tag);
}


module.exports={playwright,profiles,origin,html,component,mount,initialiseFixture,fixture,version,tag,domain};
if(require.main===module)(async()=>{
 fs.mkdirSync(output,{recursive:true});
 const runId=process.env.FPA_UI_RUN_ID||new Date().toISOString().replace(/[:.]/g,'-');
 const runOutput=path.join(output,runId);fs.mkdirSync(runOutput,{recursive:true});
 const summaryName=process.argv.includes('--sources-only')?'source-summary.json':'ui-summary.json';
 const evidence={engine,version,run_id:runId,profiles:[],errors:[],external_requests:0,personal_profiles_used:false,provider_requests:0,outcome:'FAIL'};
 evidence.source_sha256=Object.fromEntries(Object.entries(assets).map(([name,code])=>[name,createHash('sha256').update(code).digest('hex')]));
 evidence.harness_sha256=Object.fromEntries(['test_ui.cjs','ui_journeys.cjs','settings_assertions.cjs','extra_journeys.cjs','owner_journeys.cjs'].map(name=>[name,createHash('sha256').update(fs.readFileSync(path.join(__dirname,name))).digest('hex')]));
 let browser;
 try{
  browser=await playwright[engine].launch({headless:true,...(engine==='chromium'?{chromiumSandbox:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND']}:{})});
  const cases=process.argv.includes('--dev70-focused')?[ownerJourneys.at(-1),...dev70Journeys]:
   process.argv.includes('--owner-final')?ownerJourneys:
   process.argv.includes('--map-only')?journeys.filter(([name])=>name==='map'):
   process.argv.includes('--help-settings-only')?journeys.filter(([name])=>name==='settings-locations'):
   process.argv.includes('--notice-only')?journeys.filter(([name])=>['details-notices','sources'].includes(name)):
   process.argv.includes('--dev64-focused')?journeys.filter(([name])=>['search','favourites-stats','details-notices'].includes(name)):
   process.argv.includes('--v3-focused')?[...journeys,...extra].filter(([name])=>['search','favourites-stats','settings-locations','details-notices','saved-place-origin'].includes(name)):
   process.argv.includes('--extra-only')?extra:[...journeys,...extra];
  await runJourneys({browser,engine,profiles,output:runOutput,origin,html,component,mount,evidence,cases,sourcesOnly:process.argv.includes('--sources-only')});
  evidence.outcome=evidence.profiles.length===profiles.length&&evidence.profiles.every(p=>p.outcome==='PASS')&&evidence.external_requests===0?'PASS':'FAIL';
 }catch(error){
  evidence.launch_or_runner_error={message:error.message,stack:error.stack};
  console.error(`FAIL ${engine}: launch/runner error; ${error.message.split('\n')[0]}`);
 }finally{
  if(browser)try{await browser.close();}catch(error){evidence.outcome='FAIL';evidence.close_error=error.message;}
  const text=JSON.stringify(evidence,null,2);
  fs.writeFileSync(path.join(runOutput,summaryName),text);
  fs.writeFileSync(path.join(output,summaryName),text);
  console.log(`${evidence.outcome} ${engine}: ${evidence.profiles.reduce((n,p)=>n+p.journeys.filter(j=>j.outcome==='PASS').length,0)} journeys passed; reports=${runOutput}`);
  if(evidence.outcome!=='PASS')process.exitCode=1;
 }
})().catch(error=>{console.error(`FAIL ${engine}: ${error.message.split('\n')[0]}`);process.exitCode=1;});
