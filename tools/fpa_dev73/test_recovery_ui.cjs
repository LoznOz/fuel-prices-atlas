/* Render the actual panel and exercise the explicit recovery journey offline. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {playwright,mount,origin,component,tag}=require('../fpa_dev63/test_ui.cjs');
const {captureHtml}=require('../visual_review/capture_state.cjs');
const out=process.argv[2];fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await playwright.webkit.launch({headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:Number(process.env.FPA_RECOVERY_WIDTH||390),height:Number(process.env.FPA_RECOVERY_HEIGHT||844)},serviceWorkers:'block',locale:'en-AU'});
  await ctx.route('**/*',r=>{const u=new URL(r.request().url());
   if(u.origin===origin&&u.pathname==='/fpa-fuelcheck-review')return r.fulfill({contentType:'text/html',body:captureHtml(tag,'dark')});
   if(u.origin===origin&&u.pathname.endsWith('.png'))return r.fulfill({path:path.join(component,'brand/icon@2x.png')});
   return r.abort();});
  const page=await ctx.newPage();await mount(page);const root=page.locator(tag);
  assert.match(await page.evaluate(()=>panel.fuelWatchPublicationNotice(new Date('2026-12-16T06:30:00Z'))),
   /^Tomorrow’s WA prices are expected to be issued after .*16 Dec 2026, 2:30:00\s*pm Perth time[).]\.?$/i);
  await page.evaluate(async()=>{
   const original=panel.api.bind(panel);window.originalRecoveryApi=original;window.recoveryCalls=[];
   panel.api=(op,payload)=>{if(op==='recovery_authorise'){window.recoveryCalls.push(payload);return new Promise(resolve=>{window.finishRecovery=resolve;});}
    if(op==='support')return Promise.resolve({generated_utc:'2028-02-28T07:00:00Z',health_performance:{versions:{}},
     provider_api_activity:{QLD:{status:'synthetic'},VIC:{status:'other'}},cache_data_quality:{},background_updates_recovery:{}});
    return original(op,payload);};
   window.issueFixture={issues:[{id:'QLD:retry_limit_reached',provider:'QLD',title:'Automatic recovery stopped',severity:'error',manual_recovery_available:true,
    cause:'Automatic attempts have stopped.',impact:'Saved prices expired.',remedy:'Review the recovery options.',target:'update_management'}],preferences:{notifications:true,reminder_minutes:0}};
   await panel.openIssues();
  });
  const dialog=root.locator('.issue-dialog');
  await dialog.locator('.category-help summary').click();
  assert.equal(await dialog.locator('.category-help-text ul li').count(),4);
  assert.match(await dialog.locator('.category-help-text a').getAttribute('href'),/DIAGNOSTICS_AND_SUPPORT\.md$/);
  await dialog.locator('.category-help summary').click();
  const [report]=await Promise.all([page.waitForEvent('download'),dialog.getByRole('button',{name:'Download issue report'}).click()]);
  let reportText='';for await(const chunk of await report.createReadStream())reportText+=chunk;
  assert.equal(JSON.parse(reportText).provider,'QLD');assert.doesNotMatch(reportText,/VIC/);
  await dialog.getByRole('button',{name:'Review a recovery attempt'}).click();
  assert.equal(await dialog.getByRole('button',{name:'Save notification preferences'}).count(),0);
  assert.match(await dialog.innerText(),/one further attempt.*restrictions/s);
  assert.equal(await page.evaluate(()=>window.recoveryCalls.length),0);
  await dialog.getByRole('button',{name:'Authorise one attempt'}).click();
  await dialog.getByRole('status').getByText(/Action received/).waitFor();
  assert.equal(await dialog.getByRole('button',{name:'Authorise one attempt'}).count(),0);
  await page.evaluate(()=>window.finishRecovery({accepted:true,action:'wait',next_permitted_attempt:'2028-03-01T01:00:00+00:00'}));
  await dialog.getByText(/Recovery authorised\. The next attempt is permitted no earlier/).waitFor();
  assert.match(await dialog.innerText(),/does not mean prices have been acquired or published/);
  assert.deepEqual(await page.evaluate(()=>window.recoveryCalls),[{provider:'QLD'}]);
  if(!process.env.FPA_NO_SCREENSHOTS)await page.screenshot({path:path.join(out,'recovery-confirmation.png'),fullPage:true});
  await page.evaluate(async()=>{panel.closePlaceEditor(false);panel.api=(op,payload)=>op==='recovery_authorise'?
   Promise.resolve({accepted:false,state:'correction_or_review_required',explanation:'A response failed validation. Download the issue report and ask for help verifying a correction before another attempt.'}):window.originalRecoveryApi(op,payload);await panel.openIssues();});
  const blocked=root.locator('.issue-dialog');await blocked.getByRole('button',{name:'Review a recovery attempt'}).click();
  await blocked.getByRole('button',{name:'Authorise one attempt'}).click();
  await blocked.getByText(/response failed validation/).waitFor();
  if(!process.env.FPA_NO_SCREENSHOTS)await page.screenshot({path:path.join(out,'recovery-blocked.png'),fullPage:true});
  await page.evaluate(async()=>{panel.closePlaceEditor(false);window.issueFixture.issues[0].manual_recovery_available=false;
   window.issueFixture.issues[0].manual_validation_review_available=true;
   panel.api=(op,payload)=>{if(op==='recovery_authorise'){window.recoveryCalls.push(payload);return Promise.resolve({accepted:true,action:'wait'});}return window.originalRecoveryApi(op,payload);};await panel.openIssues();});
  const review=root.locator('.issue-dialog');await review.getByRole('button',{name:'Review a recovery attempt'}).click();
  assert.match(await review.innerText(),/cannot verify that the problem is corrected/);
  await review.getByRole('button',{name:'I reviewed the failure; authorise one attempt'}).click();
  assert.deepEqual((await page.evaluate(()=>window.recoveryCalls)).at(-1),{provider:'QLD',validation_reviewed:true});
  await page.evaluate(async()=>{panel.closePlaceEditor(false);window.issueFixture.issues[0].id='QLD:credential_review_required';
   window.issueFixture.issues[0].manual_validation_review_available=false;window.issueFixture.issues[0].manual_authentication_review_available=true;await panel.openIssues();});
  const access=root.locator('.issue-dialog');await access.getByRole('button',{name:'Review a recovery attempt'}).click();
  assert.match(await access.innerText(),/only the provider can confirm access/);
  await access.getByRole('button',{name:'I reviewed the failure; authorise one attempt'}).click();
  assert.deepEqual((await page.evaluate(()=>window.recoveryCalls)).at(-1),{provider:'QLD',authentication_reviewed:true});
  await page.evaluate(async()=>{panel.closePlaceEditor(false);window.issueFixture.issues[0].id='QLD:processing_review_required';
   window.issueFixture.issues[0].manual_authentication_review_available=false;window.issueFixture.issues[0].manual_review_categories=['processing'];await panel.openIssues();});
  const processing=root.locator('.issue-dialog');await processing.getByRole('button',{name:'Review a recovery attempt'}).click();
  assert.match(await processing.innerText(),/provider response, processing or publication failed/);
  await processing.getByRole('button',{name:'I reviewed the failure; authorise one attempt'}).click();
  assert.deepEqual((await page.evaluate(()=>window.recoveryCalls)).at(-1),{provider:'QLD',processing_reviewed:true});
  await page.evaluate(async()=>{panel.closePlaceEditor(false);window.issueFixture.issues[0]={id:'QLD:retry_limit_reached',provider:'QLD',
   title:'Recovery authorised',severity:'warning',cause:'Waiting for the permitted time.',impact:'Saved prices expired.',remedy:'Wait for the outcome.',
   target:'update_management',manual_recovery_pending:true,next_permitted_attempt:'2028-03-01T01:00:00+00:00'};await panel.openIssues();});
  const pending=root.locator('.issue-dialog');await pending.getByText(/Next permitted attempt:/).waitFor();
  assert.equal(await pending.getByRole('button',{name:'Review a recovery attempt'}).count(),0);
  await page.evaluate(async()=>{panel.closePlaceEditor(false);Object.assign(window.issueFixture.issues[0],{
   manual_recovery_pending:false,manual_recovery_available:true,next_permitted_attempt:null});
   panel.api=(op,payload)=>op==='recovery_authorise'?Promise.reject(Error('synthetic lost response')):window.originalRecoveryApi(op,payload);await panel.openIssues();});
  const uncertain=root.locator('.issue-dialog');await uncertain.getByRole('button',{name:'Review a recovery attempt'}).click();
  await uncertain.getByRole('button',{name:'Authorise one attempt'}).click();
  await uncertain.getByText(/result could not be confirmed/).waitFor();
  assert.match(await uncertain.innerText(),/may already have been authorised/);
  await page.evaluate(async()=>{panel.closePlaceEditor(false);window.issueFixture.issues=[];
   panel.data.domains.QLD={recovery:{price_state:'valid_current',manual_recovery:{state:'completed',outcome:'published'}}};
   panel.api=window.originalRecoveryApi;await panel.openIssues();});
  const resolved=root.locator('.issue-dialog');await resolved.getByText('No unresolved operational issues.').waitFor();
  await resolved.getByText(/last authorised recovery restored eligible prices/).waitFor();
  await page.evaluate(()=>{
   panel.closePlaceEditor(false);
   panel.api=(op,payload)=>{
    if(op==='issues')return Promise.resolve(window.issueFixture);
    if(op==='issue_action'){window.savedPreferences=payload.preferences;return Promise.resolve(window.issueFixture);}
    if(op==='support')return Promise.resolve({generated_utc:'2028-02-28T07:00:00Z',background_updates_recovery:{},troubleshooting_support:{}});
    return window.originalRecoveryApi(op,payload);
   };
   Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:async text=>{window.copiedSupport=text;}}});
   const area=document.createElement('div');area.id='test-support';panel.shadowRoot.append(area);panel.buildSupportCentre(area);
  });
  const prefs=root.locator('#test-support details').filter({hasText:'Notification preferences'});
  await prefs.locator('summary').click();
  await prefs.getByText('Notification preferences affect alerts, not the underlying issue.').waitFor();
  await prefs.getByRole('button',{name:'Save notification preferences'}).click();
  await prefs.getByText('Notification preferences saved.').waitFor();
  assert.deepEqual(await page.evaluate(()=>window.savedPreferences),{notifications:true,reminder_minutes:0});
  await root.locator('#test-support').getByRole('button',{name:'Copy support summary'}).click();
  assert.equal(JSON.parse(await page.evaluate(()=>window.copiedSupport)).generated_utc,'2028-02-28T07:00:00Z');
  await page.evaluate(async()=>{
   window.issueFixture.preferences={notifications:false,reminder_minutes:0};
   window.issueFixture.issues=[{id:'QLD:retry_limit_reached',provider:'QLD',title:'Automatic recovery stopped',severity:'error',manual_recovery_available:true,
    cause:'Automatic attempts have stopped.',impact:'Saved prices expired.',remedy:'Review the recovery options.',target:'update_management'}];
   await panel.openIssues();
  });
  const notificationsOff=root.locator('.issue-dialog');
  await notificationsOff.getByRole('heading',{name:'QLD · Automatic recovery stopped'}).waitFor();
  await notificationsOff.getByRole('button',{name:'Review a recovery attempt'}).click();
  assert.equal(await notificationsOff.getByRole('button',{name:'Authorise one attempt'}).count(),1);
  console.log(JSON.stringify({status:'PASS',journey:'rendered recovery review, confirmation and evaluated schedule'}));
  await ctx.close();
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
