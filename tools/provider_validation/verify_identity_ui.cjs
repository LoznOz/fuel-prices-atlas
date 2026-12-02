/* Real panel methods in isolated synthetic browser contexts; no external services. */
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {playwright,profiles,origin,html,mount,component}=require('../fpa_dev63/test_ui.cjs');
const {go}=require('../fpa_dev63/ui_journeys.cjs');
const output=process.env.FPA_IDENTITY_UI_EVIDENCE,engine=process.env.FPA_IDENTITY_ENGINE||'chromium';
(async()=>{
 fs.mkdirSync(output,{recursive:true});const evidence={engine,profiles:[],external_requests:0,personal_profiles_used:false};
 const browser=await playwright[engine].launch({headless:true,...(engine==='chromium'?{chromiumSandbox:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND']}:{})});
 try{for(const profile of profiles){
  const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},locale:'en-AU',timezoneId:'Australia/Sydney'});
  await context.route('**/*',route=>{if(route.request().url()===origin+'/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:html});if(new URL(route.request().url()).origin===origin&&new URL(route.request().url()).pathname.endsWith('icon.png'))return route.fulfill({contentType:'image/png',path:path.join(component,'brand/icon@2x.png')});evidence.external_requests++;return route.abort();});
  const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
  const root=await mount(page);await go(page,root,'find');
  await page.evaluate(()=>{
   panel.rows=panel.rows.map(row=>({...row,station_name:'Updated station name',consumer_identity:['QLD','fpa.identity.v1','a'.repeat(64),'5',row.canonical_fuel],change:{previous_name:'Previous station name',current_name:'Updated station name',previous_brand:'Previous brand',current_brand:'Current brand',detected_at:new Date(Date.now()-60000).toISOString()}}));
   panel.renderResults();
  });
  await page.screenshot({path:path.join(output,engine+'-'+profile.name+'-results.png')});
  const indicator=root.getByRole('button',{name:'Station name or brand changed: Updated station name'}).first();await indicator.waitFor();
  const size=await indicator.boundingBox();assert(size.width>=24&&size.height>=24);
  await indicator.focus();await page.keyboard.press('Enter');
  const dialog=root.getByRole('dialog',{name:'Station name and brand change',exact:true});await dialog.waitFor();
  assert((await dialog.innerText()).includes('Previous station name'));assert((await dialog.innerText()).includes('Current brand'));
  await page.screenshot({path:path.join(output,engine+'-'+profile.name+'-change.png')});
  await page.keyboard.press('Escape');assert.equal(await dialog.count(),0);assert(await indicator.evaluate(n=>n===n.getRootNode().activeElement));
  await page.evaluate(()=>{const box=panel.el('section','');box.id='identity-preference-test';panel.stationChangeSettings(box);});
  const preferences=root.locator('#identity-preference-test');await preferences.locator('input').fill('0');await preferences.getByRole('button',{name:'Save station change preference'}).click();
  assert.equal(await indicator.isVisible(),false);
  assert.equal(await page.evaluate(()=>{const original=panel.userId;panel.userId='different-synthetic-user';const days=panel.stationChangeDays();panel.userId=original;return days;}),30);
  assert.equal(await page.evaluate(()=>panel.stationChangeDays()),0);
  const key=await page.evaluate(()=>{const row=panel.rows[0],key=panel.stationKey(row);return key===panel.stationKey({...row,station_name:'Another name',source_domain:'another-generation'});});assert(key);
  // Preference boundary uses the detection instant, not a provider physical-event claim.
  assert.equal(await page.evaluate(()=>{panel.stationChangePreference.days=30;return panel.stationChangeVisible({detected_at:new Date(Date.now()-31*86400000).toISOString()});}),false);
  assert.equal(await page.evaluate(()=>panel.stationChangeVisible({detected_at:new Date(Date.now()+86400000).toISOString()})),false);
  await page.evaluate(async()=>{
   const previous=hass.callApi;window.identityReviewRequests=[];
   hass.callApi=async function(method,url,message){
    if(message?.operation==='identity_options')return {revision:1,items:[{key:['QLD','authored-generation','1'],name:'Authored current outlet',address:'Authored address',reason:'station_continuity_requires_review',candidates:[{uid:'b'.repeat(64),name:'Authored earlier outlet',address:'Authored address'}]}],unresolved_favourites:[],search_matches:[],rollback_available:false,retirement:{records:[]}};
    if(message?.operation==='identity_review'){identityReviewRequests.push(message.payload);throw {status_code:409,body:{error:'identity_episode_requires_new_favourite'}};}
    return previous.apply(this,arguments);
   };
   await panel.reviewStationAssociations();
  });
  const review=root.getByRole('dialog',{name:'Review station associations',exact:true});await review.waitFor();
  await review.getByLabel('Association decision').selectOption('b'.repeat(64));await review.getByRole('button',{name:'Confirm association',exact:true}).click();
  await review.getByText('This favourite belongs to an ended station episode.',{exact:false}).waitFor();
  assert.equal(await page.evaluate(()=>identityReviewRequests.length),1);
  await review.getByRole('button',{name:'Cancel',exact:true}).click();
  assert.deepEqual(errors,[]);evidence.profiles.push({name:profile.name,keyboard_dialog_and_focus:true,off_and_user_isolation:true,stable_details_key:true,admin_review_and_ended_episode_guidance:true,errors});
  await context.close();
 }}finally{await browser.close();fs.writeFileSync(path.join(output,engine+'-identity-summary.json'),JSON.stringify(evidence,null,2));}
 assert.equal(evidence.external_requests,0);console.log(JSON.stringify(evidence));
})().catch(e=>{console.error(e);process.exitCode=1;});
