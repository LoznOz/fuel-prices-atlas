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
   await page.evaluate(()=>{
    const original=panel.api.bind(panel);
    panel.api=async(op,payload)=>op==='api_usage'?{providers:['scheduled','off','paused_for_review','local_limit_reached','not_established','unrecognised'].map((state,i)=>({provider:'P'+i,label:'P'+i,status:'recorded',scope:'One shared source',coverage:i===4?'Recorded reservations only; unrecorded HTTP activity is unknown.':'Totals cover retained journal evidence; daily rows cover 90 days. Responses and price publication cycles are separate recorded facts.',total_requests_charged:3,http_responses_recorded:2,successful_price_publications:1,today:1,month:2,last_28_days:3,http_success_responses:2,http_error_responses:0,uncertain:1,local_allowance:{limit:10,remaining:7,classification:'rolling_31_day_local_ceiling',start:'2026-12-01T00:00:00Z',end:'2026-12-31T00:00:00Z'},acquisition_status:state,next_recorded_due_at:'2026-12-28T01:51:18Z',recorded_outcomes:{},per_operation:{},daily:[]}))}:original(op,payload);
    panel.showSection('stats');
   });
   const activity=root.locator('#stats>.usage-section');await activity.locator(':scope>summary').click();await activity.locator('.usage-metrics').waitFor();
   const help=activity.locator('.usage-help');await help.locator('summary').click();
   assert.deepEqual(await help.locator('li').allTextContents(),['Totals include retained journal entries.','Daily rows cover 90 days.','API responses and price publication cycles are recorded separately.']);
   assert.match(await help.innerText(),/does not establish a provider allowance or quota/);
   await help.locator('summary').click();
   const expected=['Provider updates are set ON','Provider updates are set OFF','Provider updates paused for review','Local request limit reached','Provider update status unknown','Provider update status unknown'];
   for(let i=0;i<expected.length;i++){
    await activity.locator('select').selectOption('P'+i);
    const main=await activity.innerText();assert.match(main,new RegExp(expected[i]));
    assert.doesNotMatch(main,/Totals cover retained journal evidence|Dispatch remains subject|This is a local protection, not a provider entitlement|Routine updates on/);
    assert.match(main,/FPA local limit: 10 reserved API requests/);
    if(i===4)assert.match(main,/unrecorded HTTP activity is unknown/);
   }
   assert.deepEqual(external,[]);
  }finally{await context.close();}
 }}finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
