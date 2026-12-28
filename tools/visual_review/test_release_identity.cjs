/* Actual loopback review: published identity, legacy reference and export guards. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {webkit}=require(process.env.FPA_PLAYWRIGHT||'playwright');
const base='http://127.0.0.1:8768',out=process.argv[2];
const commit='3e456db2e8389cba495298286f67b830837ce432',version='v0.2.0b5';
const result={objective:'Published-source reviewer identity, displayed source and preserved historical selection',external_requests:0,cases:[]};
(async()=>{
 const browser=await webkit.launch({headless:true});
 try{
  for(const [device,width,height] of [['desktop',1280,1000],['phone',390,844]]){
   const ctx=await browser.newContext({viewport:{width,height},locale:'en-AU',timezoneId:'Australia/Sydney',serviceWorkers:'block'});
   await ctx.route('**/*',r=>{if(new URL(r.request().url()).origin===base)return r.continue();result.external_requests++;return r.abort();});
   const page=await ctx.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.goto(base+'/#'+device+'.overview');await page.getByText('Ready for review.',{exact:true}).waitFor();
   assert.equal(new URL(page.url()).searchParams.get('revision'),version);
   const identity=await page.locator('#review-identity').innerText();
   assert(identity.includes('Published release'));assert(identity.includes(version));assert(identity.includes(commit));assert(identity.includes('Review generated'));
   assert.match(await page.locator('#revision option[value="Dev76"]').innerText(),/Historical/);
   assert.equal(await page.locator('#pair img').count(),1,'Published source must not be a Dev76 comparison');
   await page.locator('#pair img').evaluate(n=>n.decode());
   await page.screenshot({path:path.join(out,'published-review-'+device+'.png')});
   const status=await (await ctx.request.get(base+'/review-status.json')).json();
   assert.equal(status.revision,version);assert.equal(status.review.status,'published_release');assert.equal(status.review.source_commit,commit);assert(status.review.generated_at);
   assert.equal(status.bind_address,'127.0.0.1');
   const image=new URL(await page.locator('#pair img').getAttribute('src'));
   const real=await ctx.request.get(image.href);assert.equal(real.status(),200);
   assert.equal(crypto.createHash('sha256').update(await real.body()).digest('hex'),image.searchParams.get('sha256'));
   image.searchParams.set('sha256','wrong');assert.equal((await ctx.request.get(image.href)).status(),409);
   assert.equal((await ctx.request.get(base+'/?revision=v0.2.0b999')).status(),404);
   await page.goto(base+'/help?revision='+version);await page.getByLabel('Proposed replacement wording — review proposal only',{exact:true}).waitFor();
   const help=await page.locator('#review-identity').innerText();assert(help.includes(version)&&help.includes(commit)&&help.includes('Published release'));
   for(const [endpoint,kind,ext] of [['feedback.md','','md'],['history.json','Decisions_','json'],['help-feedback.json','Help_','json']]){
    const response=await ctx.request.get(base+'/'+endpoint+'?revision='+version+'&offset=-660');assert.equal(response.status(),200);
    assert.match(response.headers()['content-disposition'],new RegExp('FPA_UI_Review_v0\\.2\\.0b5_'+kind+'\\d{4}-\\d{2}-\\d{2}_\\d{2}-\\d{2}-\\d{2}(?:_\\d{2,})?\\.'+ext));
   }
   await page.goto(base+'/?revision=Dev76#'+device+'.overview');await page.getByText('Ready for review.',{exact:true}).waitFor();
   const historical=await page.locator('#review-identity').innerText();assert(historical.includes('Historical reference'));assert(historical.includes('0.2.0b3.dev76'));assert(historical.includes('ac1da11d5e10301e3eb7c210ff7e1dde62742b08'));
   await page.locator('#pair img').last().evaluate(n=>n.decode());
   assert.deepEqual(errors,[]);result.cases.push({device,published_identity:identity,historical_identity:historical,export_names:'PASS',negative_source_and_asset_checks:'PASS'});
   await ctx.close();
  }
  const ctx=await browser.newContext({viewport:{width:1280,height:900},serviceWorkers:'block'});
  await ctx.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
  const page=await ctx.newPage();await page.goto(base+'/preview?revision='+version+'&theme=dark');
  assert((await page.locator('aside').innerText()).includes(commit));assert((await page.locator('aside').innerText()).includes('published release'));
  await page.locator('fuel-prices-atlas').waitFor();await page.waitForFunction(()=>window.panel?.ready);
  assert(await page.evaluate(version=>panel.shadowRoot.textContent.includes(version),version));
  await ctx.close();assert.equal(result.external_requests,0);result.outcome='PASS';
 }finally{await browser.close();fs.writeFileSync(path.join(out,'release-identity.json'),JSON.stringify(result,null,2)+'\n');}
})().catch(e=>{console.error(e);process.exitCode=1;});
