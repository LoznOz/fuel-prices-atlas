/* Verify NT attribution, result paging and routine counters in isolated browsers. */
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {playwright,profiles,origin,html,component,mount}=require('../fpa_dev63/test_ui.cjs');
const {go}=require('../fpa_dev63/ui_journeys.cjs');

const output=path.resolve(process.argv[2]);
const policy=require(path.join(component,'provider_compliance.json')).policies['nt.private.current.v1'];
const nt={source:policy.source,licence_url:policy.licence_url,source_links:policy.source_links,
  notices:policy.notices.map(n=>({id:n.notice_id,text:n.text}))};
const engine=process.argv[3]||'webkit';

async function verifyAllowance(page,root,profile,theme){
 await page.evaluate(theme=>{
  if(theme==='light'){
   const style=panel.style;
   style.background='#fafafa';
   style.setProperty('--primary-text-color','#161616');
   style.setProperty('--secondary-text-color','#454545');
   style.setProperty('--primary-background-color','#fafafa');
   style.setProperty('--card-background-color','#ffffff');
  }
  document.documentElement.style.fontSize='110%';
  window.ntFacts={cache_state:'missing',credential_status:'validated',automatic_updates_configured:true,
   authorized_remaining:0,grant_installed:false,routine_updates:true,current_price_count:0,
   routine_request_allowance:{used:4,remaining:3996,limit:4000,window_days:31},
   nt_batch_progress:{state:'downloading',reference_staged:true,staged_price_batches:2,committed_price_batches:0,
    received_price_batches:2,expected_price_batches:22},
   recovery:{action:'hold',state:'uncertain_request'}};
  const respond=hass.callApi;
  hass.callApi=async function(...args){
   const reply=await respond.apply(this,args);
   if(args[2]?.operation==='status')return {domains:{...reply.domains,NT:structuredClone(ntFacts)}};
   return reply;
  };
 },theme);
 await go(page,root,'settings');
 await root.locator('#settings>.settings-category>summary').getByText(/^Manage sources$/i).click();
 await page.evaluate(()=>panel.refreshSourceStatus());
 const card=root.locator('[data-source-code=NT]');
 const advanced=card.locator('.source-advanced>summary');
 const details=card.locator('.source-advanced');
 const progress=card.locator('.nt-bootstrap');
 const allowance=details.locator('dt').getByText('FPA requests remaining (rolling 31 days)',{exact:true});
 assert.equal(await card.getByRole('button',{name:/^(Manage updates|Update management)$/,exact:true}).count(),1);
 await progress.getByText('Initial NT price download in progress',{exact:true}).waitFor();
 assert.equal(await progress.getByText('2 of 22 price batches received',{exact:true}).count(),1);
 assert.equal(await card.getByText('Acquisition on hold',{exact:true}).count(),0);
 assert.equal(await allowance.isVisible(),false);
 await advanced.click();
 await allowance.waitFor();
 assert.equal(await card.evaluate(node=>getComputedStyle(node).getPropertyValue('--primary-background-color').trim()),theme==='light'?'#fafafa':'#131313');
 assert.equal(await details.getByText('3,996 of 4,000',{exact:true}).count(),1);
 assert.equal(await details.getByText('Original test grant requests remaining',{exact:true}).count(),0);
 assert.match(await card.innerText(),/No accepted prices/);
 assert.equal(await card.evaluate(node=>node.scrollWidth>node.clientWidth+1),false);
 for(const label of [/^(Manage updates|Update management)$/,'Advanced']){
  const box=await card.getByText(label,{exact:true}).boundingBox();
  assert.ok(box.height>=44);
 }
 await advanced.focus();
 await page.evaluate(()=>panel.refreshSourceStatus());
 assert.equal(await advanced.evaluate(node=>node.matches(':focus')&&node.parentElement.open),true);
 await card.screenshot({path:path.join(output,`${engine}-${profile.name}-${theme}-nt-bootstrap.png`)});
 await page.evaluate(()=>{
  ntFacts.nt_batch_progress.state='scheduled';
  ntFacts.recovery={action:'wait',next_permitted_attempt:'2026-11-23T00:04:00+00:00'};
  return panel.refreshSourceStatus();
 });
 await progress.getByText('Initial NT price download scheduled',{exact:true}).waitFor();
 assert.match(await progress.innerText(),/Waiting for the next scheduled request/);
 assert.equal(await card.getByText('Next attempt',{exact:true}).count(),1);
 if(profile.name==='phone'&&theme==='dark')await card.screenshot({path:path.join(output,`${engine}-phone-nt-scheduled.png`)});
 await page.evaluate(()=>{
  ntFacts.nt_batch_progress.state='recovery_pending';
  ntFacts.recovery={action:'hold',state:'uncertain_request'};
  return panel.refreshSourceStatus();
 });
 await progress.getByText('Initial NT price download interrupted',{exact:true}).waitFor();
 assert.match(await progress.innerText(),/Review the recorded request before resuming/);
 await page.evaluate(()=>{
  ntFacts.nt_batch_progress.staged_cohort_expired=true;
  ntFacts.nt_batch_progress.received_price_batches=0;
  ntFacts.recovery={action:'ready',state:'scheduled'};
  return panel.refreshSourceStatus();
 });
 await progress.getByText('The previous batch set expired. FPA will start a fresh set when the next request is permitted.',{exact:true}).waitFor();
 assert.equal(await progress.getByText('0 of 22 price batches received',{exact:true}).count(),1);
 await page.evaluate(()=>{
  ntFacts.nt_batch_progress.state='validation_hold';
  ntFacts.recovery={action:'hold',state:'deterministic_validation_review'};
  return panel.refreshSourceStatus();
 });
 await progress.getByText('Review the response validation details before resuming.',{exact:true}).waitFor();
 if(profile.name==='ipad'&&theme==='light')await card.screenshot({path:path.join(output,`${engine}-ipad-nt-validation-hold.png`)});
 await page.evaluate(()=>{
  ntFacts.routine_request_allowance={used:4,remaining:0,limit:4,window_days:31};
  ntFacts.nt_batch_progress.state='on_hold';
  ntFacts.recovery={action:'hold',state:'budget_constrained'};
  return panel.refreshSourceStatus();
 });
 await progress.getByText('Review the acquisition status before resuming.',{exact:true}).waitFor();
 assert.equal(await details.getByText('0 of 4',{exact:true}).count(),1);
 assert.equal(await details.getByText('3,996 of 4,000',{exact:true}).count(),0);
 await page.evaluate(()=>{
  ntFacts.nt_batch_progress={state:'published',committed_price_batches:22,received_price_batches:22,expected_price_batches:22};
  ntFacts.routine_request_allowance={used:24,remaining:3976,limit:4000,window_days:31};
  ntFacts.cache_state='acquired_cache';ntFacts.current_price_count=214;ntFacts.recovery={action:'wait'};
  return panel.refreshSourceStatus();
 });
 assert.equal(await card.locator('.nt-bootstrap').count(),0);
 assert.equal(await card.getByText('214 current prices',{exact:true}).count(),1);
 assert.equal(await details.getByText('Saved prices available',{exact:true}).count(),1);
 assert.equal(await details.getByText('Authorised and active',{exact:true}).count(),0);
}

(async()=>{
 const browser=await playwright[engine].launch({headless:true,...(engine==='chromium'?{
  args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND']}: {})});
 const results=[];
 try{
  for(const profile of profiles)for(const theme of ['dark','light']){
   const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},serviceWorkers:'block',colorScheme:theme});
   const external=[];
   try{
    await context.route('**/*',route=>{
     if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});
     if(route.request().url()===origin+'/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand','icon.png'),contentType:'image/png'});
     external.push(route.request().url());return route.abort();
    });
    const page=await context.newPage();
    const root=await mount(page,{nt});
    const cards=root.locator('#overview .compact-station');
    await cards.first().waitFor();
    const expected=await page.evaluate(()=>{
     const grid=panel.overviewResults;
     return getComputedStyle(grid).gridTemplateColumns.split(' ').length*(matchMedia('(max-width:700px)').matches?2:1);
    });
    assert.equal(await cards.count(),expected);
    assert.match(await cards.first().innerText(),/Example Darwin Outlet 1/);
    const attribution=root.locator('.overview-notices .required-result-notices');
    assert.match(await attribution.innerText(),/Northern Territory of Australia/);
    for(const link of nt.source_links)
     assert.equal(await attribution.getByRole('link',{name:link.label,exact:true}).getAttribute('href'),link.url);
    await cards.first().locator('.station-card-action').click();
    const dialog=root.locator('.station-dialog');
    await dialog.waitFor();
    assert.match(await dialog.locator('.station-time').innerText(),/Retrieved .*Source update time unavailable/);
    assert.match(await dialog.innerText(),/Darwin NT 0800, Australia/);
    for(const link of nt.source_links)
     assert.equal(await dialog.getByRole('link',{name:link.label,exact:true}).getAttribute('href'),link.url);
    fs.mkdirSync(output,{recursive:true});
    if(theme==='dark')await page.screenshot({path:path.join(output,`${engine}-${profile.name}-nt-details.png`)});
    await dialog.getByRole('button',{name:'Back',exact:true}).click();
    await verifyAllowance(page,root,profile,theme);
    assert.deepEqual(external,[]);
    results.push({engine,profile:profile.name,theme,count:profile.initial,outcome:'PASS',providerRequests:0});
   }finally{await context.close();}
  }
 }finally{await browser.close();}
 fs.writeFileSync(path.join(output,`${engine}-nt-browser.json`),JSON.stringify(results,null,2));
 console.log(`PASS NT ${engine} ${results.length} viewport and theme journeys`);
})().catch(error=>{console.error(error);process.exitCode=1;});
