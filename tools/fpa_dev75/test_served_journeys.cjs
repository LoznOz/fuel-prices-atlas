/* Owner-consumed interactive review, served from the exact verified ZIP. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(process.env.FPA_PLAYWRIGHT||'playwright');
const base='http://127.0.0.1:8768',revision=process.argv[2],out=process.argv[3];
(async()=>{
 const result={revision,cases:[],external_requests:0,physical_haos:false};fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({headless:true});
 try{
  const context=await browser.newContext({viewport:{width:390,height:844},locale:'en-AU',timezoneId:'Australia/Sydney',serviceWorkers:'block'});
  await context.route('**/*',route=>{if(new URL(route.request().url()).origin===base)return route.continue();result.external_requests++;return route.abort();});
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));page.setDefaultTimeout(8000);
  await page.goto(base+'/preview?revision='+revision+'&theme=dark#journey=onboarding.country');
  const root=page.locator('fuel-prices-atlas'),journey=page.getByLabel('Review journey',{exact:true});await journey.waitFor();
  assert.match(await root.locator('dialog').innerText(),/Select country/);result.cases.push('Pinned country selection');
  await journey.selectOption('onboarding.providers');assert.match(await root.locator('dialog').innerText(),/Select provider/);
  assert(!/South Australia/.test(await root.locator('dialog').innerText()));result.cases.push('Available provider selection excludes SA');
  await journey.selectOption('onboarding.WA');assert.match(await root.locator('dialog').innerText(),/no credential fields/);
  await page.getByRole('button',{name:'Show contextual Help',exact:true}).click();assert(await root.locator('dialog .category-help-text').isVisible());
  await page.screenshot({path:path.join(out,'served-wa-guide.png')});result.cases.push('Credential-free guide and Help');
  await journey.selectOption('provider.NT.routine_updates');
  await root.getByRole('spinbutton',{name:'Price update interval (minutes)',exact:true}).waitFor();
  assert.equal(await root.getByRole('spinbutton',{name:'Price update interval (minutes)',exact:true}).inputValue(),'720');result.cases.push('Provider-specific native-default fixture');
  await journey.selectOption('provider.QLD.provider_details');await root.getByLabel('I agree to comply with supplier terms and conditions',{exact:true}).waitFor();
  assert.match(await root.locator('dialog').innerText(),/information from this provider/);result.cases.push('Scoped supplier agreement');
  await page.getByLabel('Synthetic provider state',{exact:true}).selectOption('publication');await journey.selectOption('onboarding.NT');
  assert.match(await root.locator('dialog').innerText(),/1 of 2 price batches received/);result.cases.push('Pending NT publication');
  await page.getByLabel('Synthetic provider state',{exact:true}).selectOption('empty');await journey.selectOption('onboarding.manage');
  assert.match(await root.locator('dialog').innerText(),/No provider connections/);result.cases.push('Empty existing management');
  await page.getByRole('button',{name:'Mark reviewed',exact:true}).click();assert.match(await journey.locator('option:checked').textContent(),/reviewed/);result.cases.push('Browser-local review tracking');
  await page.goto(base+'/?revision='+revision);await page.getByText('Ready for review.',{exact:true}).waitFor();
  const downloadEvent=page.waitForEvent('download');await page.getByText('Download feedback',{exact:true}).click();
  const download=await downloadEvent;assert.match(download.suggestedFilename(),new RegExp('^FPA_UI_Review_'+revision+'_\\d{4}-\\d{2}-\\d{2}_\\d{2}-\\d{2}-\\d{2}(?:_\\d{2,})?\\.md$'));result.export_name=download.suggestedFilename();
  await page.goto(base+'/help?revision='+revision);await page.getByLabel('Proposed replacement wording — review proposal only',{exact:true}).waitFor();
  const helpEvent=page.waitForEvent('download');await page.getByText('Export complete feedback',{exact:true}).click();
  const help=await helpEvent;assert.match(help.suggestedFilename(),new RegExp('^FPA_UI_Review_'+revision+'_Help_\\d{4}-\\d{2}-\\d{2}_\\d{2}-\\d{2}-\\d{2}(?:_\\d{2,})?\\.json$'));result.help_export=help.suggestedFilename();
  assert.deepEqual(errors,[]);assert.equal(result.external_requests,0);result.outcome='PASS';await context.close();
 }catch(e){result.outcome='FAIL';result.error=e.stack;throw e;}
 finally{await browser.close();fs.writeFileSync(path.join(out,'served-journeys.json'),JSON.stringify(result,null,2));}
})().catch(e=>{console.error(e);process.exitCode=1;});
