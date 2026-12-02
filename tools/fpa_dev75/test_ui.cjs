/* Changed acceptance targets, including negative witnesses and lifecycle seams. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {playwright,mount,origin,component,tag}=require('../fpa_dev63/test_ui.cjs');
const install=require('./review_fixture.cjs'),{captureHtml,restingCapture}=require('../visual_review/capture_state.cjs');
const config=JSON.parse(cp.execFileSync(process.env.FPA_PYTHON,['-X','utf8','-B',path.join(__dirname,'fixture.py'),component],{encoding:'utf8',maxBuffer:2000000}));
const out=process.argv[2],engine=process.argv[3]||'chromium';
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const result={engine,cases:[],external_requests:0,physical_haos:false};
 const browser=await playwright[engine].launch({headless:true});
 try{for(const [device,width,height]of [['phone',390,844],['tablet',768,1024],['desktop',1864,898]]){
  const ctx=await browser.newContext({viewport:{width,height},locale:'en-AU',timezoneId:'Australia/Sydney',serviceWorkers:'block'});
  await ctx.route('**/*',r=>{const u=new URL(r.request().url());if(u.origin===origin&&u.pathname==='/fpa-fuelcheck-review')return r.fulfill({contentType:'text/html; charset=utf-8',body:captureHtml(tag)});if(u.origin===origin&&u.pathname.endsWith('.png'))return r.fulfill({path:path.join(component,'brand/icon@2x.png')});result.external_requests++;return r.abort();});
  const page=await ctx.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await mount(page);await page.evaluate(install,config);const root=page.locator(tag);
  await page.evaluate(()=>{panel.issuesUnavailable=false;panel.issueData={issues:[]};panel.renderIssueIndicator();});
  assert(!await root.locator('.issue-bell').isVisible());
  const exit=await root.locator('header .ha-exit').boundingBox(),header=await root.locator('header').boundingBox();
  assert(Math.abs(exit.x+exit.width-header.x-header.width)<2,JSON.stringify({device,exit,header}));
  for(const count of [2,0,1,0]){
   await page.evaluate(count=>{panel.issueData={issues:Array.from({length:count},(_,i)=>({id:String(i),severity:'error'}))};panel.renderIssueIndicator();},count);
   assert.equal(await root.locator('.issue-bell').isVisible(),count>0);
  }
  assert.equal(await root.getByRole('button',{name:'Use my current location',exact:true}).count(),0);
  await page.evaluate(()=>panel.showSection('sources'));
  const headings=await root.locator('.manage-sources .settings-category>summary').evaluateAll(nodes=>nodes.map(n=>({text:n.textContent,after:getComputedStyle(n,'::after').content,before:getComputedStyle(n,'::before').content})));
  assert(headings.length>=4);assert(headings.every(n=>['none','""','normal'].includes(n.after)));assert(headings.every(n=>n.before==='""'));
  await page.evaluate(()=>panel.openProviderSetup());assert.match(await root.locator('dialog').innerText(),/Select country/);
  await root.locator('dialog').getByRole('button',{name:'Australia',exact:true}).click();
  assert.equal(await root.locator('dialog').getByRole('button',{name:/South Australia/}).count(),0);
  for(const p of config.providers){
   await page.evaluate(p=>panel.openProviderSetup('guide',{...p,country:'AU'}),p);
   const text=await root.locator('dialog').innerText();assert(text.includes(p.mechanism));assert(text.includes('Settings > Devices & services'));
   for(const f of p.credentials)assert(text.includes(f.label));
   if(p.provider==='WA')assert(text.includes('no credential fields'));
   assert.equal(await root.locator('dialog .category-help svg').count(),1);
   await page.evaluate(()=>{const d=panel.placeEditor.dialog;d.querySelector('.category-help').open=true;});
   if(device==='phone'&&p.provider==='WA')await page.screenshot({path:path.join(out,'phone-wa-onboarding.png'),fullPage:true});
   await page.evaluate(code=>panel.openProviderOptions(code),p.provider);
   assert.match(await root.locator('.provider-dialog-help').textContent(),/Choose Routine updates/);
   await page.evaluate(()=>panel.submitPlaceStep(panel.placeEditor,{next_step_id:'routine_updates'}));
   assert.match(await root.locator('.provider-dialog-help').textContent(),/local safeguard/);
   if(p.provider==='WA'||config.compliance.bindings[p.provider]){
    await page.evaluate(()=>panel.submitPlaceStep(panel.placeEditor,{enabled:true,...Object.fromEntries(panel.placeEditor.flow.data_schema.filter(f=>f.name!=='enabled').map(f=>[f.name,f.default]))}));
    assert.match(await root.locator('dialog').innerText(),/Without acceptance, fuel station information from this provider/);
    assert.equal(await root.locator('dialog .standard-help svg').count(),1);
    assert.equal(await root.getByLabel('I agree to comply with supplier terms and conditions',{exact:true}).count(),1);
    await page.evaluate(()=>panel.submitPlaceStep(panel.placeEditor,{acknowledge:false}));
    assert.match(await root.locator('dialog').innerText(),/then Confirm/);
    if(device==='phone'&&p.provider==='QLD')await page.screenshot({path:path.join(out,'phone-conditions.png'),fullPage:true});
    await page.evaluate(()=>panel.submitPlaceStep(panel.placeEditor,{acknowledge:true}));
    assert(['routine_updates','wa_dormant'].includes(await page.evaluate(()=>panel.placeEditor.flow.step_id)));
   }
   await page.evaluate(()=>panel.closePlaceEditor());
  }
  await page.evaluate(()=>{panel.catalog.provider_entries=[];panel.openProviderSetup('manage');});assert.match(await root.locator('dialog').innerText(),/No provider connections/);
  await page.evaluate(()=>{const second={...panel.catalog.provider_setup[0],service:'synthetic-second-country',countries:['NZ'],title:'Synthetic second country'};panel.catalog.provider_setup.push(second);panel.openProviderSetup();});
  await root.locator('dialog').getByRole('button',{name:'New Zealand',exact:true}).click();assert.equal(await root.locator('dialog .row-action').count(),1);
  await page.evaluate(()=>{window.reviewFailure=true;panel.catalog.provider_entries=[{provider:'NSW',entry_id:'fuelcheck_onegov'}];return panel.openProviderOptions('NSW');});
  assert.match(await root.locator('dialog').innerText(),/could not open/);
  await page.evaluate(()=>{panel.closePlaceEditor();window.reviewFailure=false;});
  // Late native-start completion must cancel its owning flow without resurrecting a dialog.
  await page.evaluate(()=>{const call=hass.callApi.bind(hass);hass.callApi=(method,url,body)=>url.endsWith('/flow')&&method==='POST'?new Promise(resolve=>window.releaseLate=()=>resolve({type:'menu',flow_id:'late-owned',menu_options:[]})):call(method,url,body);panel.openProviderOptions('NSW');panel.closePlaceEditor(false);});
  await page.evaluate(()=>releaseLate());await page.waitForTimeout(30);assert.equal(await root.locator('dialog').count(),0);
  await page.evaluate(require('./journey_picker.cjs'),{...config,version:'dev75-test'});
  await page.getByLabel('Review journey',{exact:true}).selectOption('onboarding.country');
  assert.match(await root.locator('dialog').innerText(),/Select country/);
  await page.getByRole('button',{name:'Show contextual Help',exact:true}).click();
  assert(await root.locator('dialog .category-help-text').isVisible());
  await page.getByRole('button',{name:'Mark reviewed',exact:true}).click();
  assert.match(await page.getByLabel('Review journey',{exact:true}).locator('option:checked').textContent(),/reviewed/);
  await page.getByLabel('Synthetic provider state',{exact:true}).selectOption('publication');
  await page.getByLabel('Review journey',{exact:true}).selectOption('onboarding.NT');
  assert.match(await root.locator('dialog').innerText(),/1 of 2 price batches received/);
  assert.equal(await page.evaluate(()=>panel.rows.length),0);
  assert.deepEqual(errors,[]);result.cases.push({device,outcome:'PASS',providers:config.providers.length});await ctx.close();
 }
 assert.equal(result.external_requests,0);result.outcome='PASS';
 }catch(e){result.outcome='FAIL';result.error=e.stack;throw e;}
 finally{await browser.close();fs.writeFileSync(path.join(out,'result-'+engine+'.json'),JSON.stringify(result,null,2));}
})().catch(e=>{console.error(e);process.exitCode=1;});
