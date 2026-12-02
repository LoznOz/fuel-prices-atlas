/* Read-only acceptance of the actual delivered loopback Help inventory. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {webkit}=require(process.env.FPA_PLAYWRIGHT||'playwright');
const base='http://127.0.0.1:8768';
(async()=>{
 const browser=await webkit.launch({headless:true});
 try{for(const [name,width,height] of [['phone',390,844],['tablet',768,1024],['desktop',1440,1000]]){
  const context=await browser.newContext({viewport:{width,height}});
  await context.route('**/*',route=>new URL(route.request().url()).origin===base?route.continue():route.abort());
  const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(base+'/help?revision=Dev73');
  await page.getByLabel('Proposed replacement wording — review proposal only',{exact:true}).waitFor();
  assert.match(await page.locator('#progress').textContent(),/40 Help entries/);
  assert.equal(await page.locator('#entries option').count(),40);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.getByText('Rendered implementation previews',{exact:true}).click();
  await page.waitForFunction(()=>[...document.querySelectorAll('img')].every(i=>i.complete&&i.naturalWidth>0));
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.deepEqual(errors,[]);
  if(process.env.FPA_HELP_EVIDENCE){fs.mkdirSync(process.env.FPA_HELP_EVIDENCE,{recursive:true});await page.screenshot({path:path.join(process.env.FPA_HELP_EVIDENCE,'help-delivered-'+name+'.png'),fullPage:true});}
  console.log('PASS delivered Help reviewer '+name+' with actual captures');
  await context.close();
 }}finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
