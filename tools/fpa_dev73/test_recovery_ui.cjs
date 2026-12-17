/* Render the actual panel and exercise the explicit recovery journey offline. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {playwright,mount,origin,component,tag}=require('../fpa_dev63/test_ui.cjs');
const {captureHtml}=require('../visual_review/capture_state.cjs');
const out=process.argv[2];fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await playwright.webkit.launch({headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block',locale:'en-AU'});
  await ctx.route('**/*',r=>{const u=new URL(r.request().url());
   if(u.origin===origin&&u.pathname==='/fpa-fuelcheck-review')return r.fulfill({contentType:'text/html',body:captureHtml(tag,'dark')});
   if(u.origin===origin&&u.pathname.endsWith('.png'))return r.fulfill({path:path.join(component,'brand/icon@2x.png')});
   return r.abort();});
  const page=await ctx.newPage();await mount(page);const root=page.locator(tag);
  await page.evaluate(async()=>{
   const original=panel.api.bind(panel);window.originalRecoveryApi=original;window.recoveryCalls=[];
   panel.api=(op,payload)=>{if(op==='recovery_authorise'){window.recoveryCalls.push(payload);return Promise.resolve({accepted:true,action:'wait',next_permitted_attempt:'2028-03-01T01:00:00+00:00'});}return original(op,payload);};
   window.issueFixture={issues:[{id:'QLD:retry_limit_reached',provider:'QLD',title:'Automatic recovery stopped',severity:'error',manual_recovery_available:true,
    cause:'Automatic attempts have stopped.',impact:'Saved prices expired.',remedy:'Review the recovery options.',target:'update_management'}],preferences:{notifications:true,reminder_minutes:0}};
   await panel.openIssues();
  });
  const dialog=root.locator('.issue-dialog');await dialog.getByRole('button',{name:'Review a recovery attempt'}).click();
  assert.match(await dialog.innerText(),/one further attempt.*restrictions/s);
  assert.equal(await page.evaluate(()=>window.recoveryCalls.length),0);
  await dialog.getByRole('button',{name:'Authorise one attempt'}).click();
  await dialog.getByText(/Recovery authorised\. The next attempt is permitted no earlier/).waitFor();
  assert.deepEqual(await page.evaluate(()=>window.recoveryCalls),[{provider:'QLD'}]);
  await page.screenshot({path:path.join(out,'recovery-confirmation.png'),fullPage:true});
  await page.evaluate(async()=>{panel.closePlaceEditor(false);panel.api=(op,payload)=>op==='recovery_authorise'?
   Promise.resolve({accepted:false,state:'correction_or_review_required',explanation:'A response failed validation. Download the issue report and ask for help verifying a correction before another attempt.'}):window.originalRecoveryApi(op,payload);await panel.openIssues();});
  const blocked=root.locator('.issue-dialog');await blocked.getByRole('button',{name:'Review a recovery attempt'}).click();
  await blocked.getByRole('button',{name:'Authorise one attempt'}).click();
  await blocked.getByText(/response failed validation/).waitFor();
  await page.screenshot({path:path.join(out,'recovery-blocked.png'),fullPage:true});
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
  console.log(JSON.stringify({status:'PASS',journey:'rendered recovery review, confirmation and evaluated schedule'}));
  await ctx.close();
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
