/* Matched environment comparison: served selected package vs direct delivered frontend. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {playwright,mount,origin,component}=require('../fpa_dev63/test_ui.cjs');
const base=process.env.FPA_REVIEW_URL||'http://127.0.0.1:8768',out=process.argv[2],engine=process.argv[3]||'chromium';
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
const names=['frontend_datetime.js','consumer_ui.js','atlas_ui.js','monitor_ui.js','fuelcheck_panel.js'];
(async()=>{
 fs.mkdirSync(out,{recursive:true});
 const result={engine,cases:[],errors:[],physical_haos:false,external_requests:0};
 const status=await (await fetch(base+'/review-status.json')).json();
 const revision=process.env.FPA_REVIEW_REVISION||status.revision,query='?revision='+encodeURIComponent(revision);
 const selected=await(await fetch(base+'/review-status.json'+query)).json();
 assert.equal(selected.version,require(path.join(component,'manifest.json')).version);
 result.revision=revision;
 const delivered=require('node:child_process').execFileSync(process.env.FPA_PYTHON||'python',['-B','-c',"import runpy,sys; sys.stdout.buffer.write(runpy.run_path(sys.argv[1])['script']('fuelcheck_panel.js').encode('utf-8'))",path.join(component,'frontend_datetime.py')],{encoding:'utf8',maxBuffer:2000000});
 assert.equal(hash(await (await fetch(base+'/preview-panel.js'+query)).text()),hash(delivered),'served module must equal actual delivered Script response');
 result.module_sha256=hash(delivered);
 const browser=await playwright[engine].launch({headless:true,...(engine==='chromium'?{chromiumSandbox:true,args:['--disable-background-networking','--disable-sync','--disable-extensions','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1']}: {})});
 try{
 for(const [device,width,height] of [['phone',390,844],['tablet',768,1024],['desktop',1440,1000]])for(const theme of ['light','dark']){
  const html=await (await fetch(base+'/preview'+query+'&theme='+theme)).text();
  const reference=html.replace(/<script[\s\S]*?<\/script>/g,'');
  const options={viewport:{width,height},locale:'en-AU',timezoneId:'Australia/Sydney',colorScheme:theme,serviceWorkers:'block'};
  const live=await browser.newContext(options),ref=await browser.newContext(options);
  const errors=[];
  for(const context of [live,ref])await context.route('**/*',route=>{
   const u=new URL(route.request().url());
   if(u.origin===base)return route.continue();
   if(context===ref&&u.origin===origin&&u.pathname==='/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html',body:reference});
   if(context===ref&&u.origin===origin&&u.pathname==='/fuel-prices-atlas-icon.png')return route.fulfill({path:path.join(component,'brand/icon@2x.png')});
   result.external_requests++;return route.abort();
  });
  const pages=[await live.newPage(),await ref.newPage()];
  for(const p of pages){p.on('pageerror',e=>errors.push(e.message));await p.clock.setFixedTime(new Date('2026-12-01T09:07:35Z'));}
  await pages[0].goto(base+'/preview'+query+'&theme='+theme);
  await pages[0].waitForFunction(()=>window.panel?.ready&&panel.data&&!panel.busy);
  await pages[0].locator('#journey-review').waitFor();
  await mount(pages[1],{map:false});
  // Match the review-only toolbar's dimensions; compare the component itself.
  const toolbar=await pages[0].locator('aside').innerHTML();
  await pages[1].locator('aside').evaluate((aside,html)=>{aside.innerHTML=html;},toolbar);
  for(const section of ['home','find','locations','stats','settings','appearance','help','station-dialog']){
   for(const p of pages){
    await p.evaluate(section=>panel.showSection(section==='station-dialog'?'find':section==='appearance'?'settings':section==='help'?'home':section),section);
    await require('./capture_state.cjs').restingCapture(p);
    if(section==='appearance')await p.locator('fuel-prices-atlas .settings-category>summary').filter({hasText:'Appearance & display'}).click();
    if(section==='help')await p.locator('fuel-prices-atlas #overview .context-help>summary').click();
    if(section==='station-dialog')await p.locator('fuel-prices-atlas .station-card-action:visible').first().click();
   }
   // Panel has a shadow root: Playwright locators pierce it, CSS rendering stays untouched.
   const shots=[];
   for(let i=0;i<pages.length;i++)shots.push(await pages[i].locator('fuel-prices-atlas').screenshot({animations:'disabled',caret:'hide',path:path.join(out,`${engine}-${device}-${theme}-${section}-${i?'reference':'review'}.png`)}));
   const {PNG}=require(process.env.FPA_PNGJS||'pngjs');
   const images=shots.map(b=>PNG.sync.read(b));assert.equal(images[0].width,images[1].width);assert.equal(images[0].height,images[1].height);
   let maxChannelDelta=0,changedChannels=0;
   for(let i=0;i<images[0].data.length;i++){const delta=Math.abs(images[0].data[i]-images[1].data[i]);maxChannelDelta=Math.max(maxChannelDelta,delta);if(delta)changedChannels++;}
   // Chromium compositor rounds a few shadow-edge channels by one 8-bit unit.
   // All pixels are checked; no region is masked and no percentage allowance.
   assert(maxChannelDelta<=1,`${device}/${theme}/${section} max channel delta ${maxChannelDelta}`);
   const dimensions=await pages[0].evaluate(()=>({viewport:[innerWidth,innerHeight],panel:[panel.clientWidth,panel.clientHeight],font:getComputedStyle(panel).font,colour:getComputedStyle(panel).color,background:getComputedStyle(panel).backgroundColor}));
   result.cases.push({device,theme,section,sha256:hash(shots[0]),reference_sha256:hash(shots[1]),maxChannelDelta,changedChannels,...dimensions});
  }
  assert.deepEqual(errors,[]);await live.close();await ref.close();
  console.log('PASS',engine,device,theme,'8 matched component captures');
 }
 // Reviewer links/naming are tested without writing an owner decision.
 const ctx=await browser.newContext({viewport:{width:390,height:844},locale:'en-AU',timezoneId:'Australia/Sydney'});
 await ctx.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
 const p=await ctx.newPage();await p.goto(base+'/'+query);await p.getByText('Ready for review.',{exact:true}).waitFor();
 assert.equal(await p.locator('#preview-light').isVisible(),true);
 assert.equal(new URL(await p.locator('#preview-dark').getAttribute('href')).searchParams.get('revision'),revision);
 const downloadEvent=p.waitForEvent('download');await p.getByText('Download feedback',{exact:true}).click();
 const download=await downloadEvent,filename=download.suggestedFilename(),prefix='FPA_UI_Review_'+revision+'_';
 assert(filename.startsWith(prefix),'feedback export must name the selected review');
 assert.match(filename.slice(prefix.length),/^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?:_\d{2,})?\.md$/);
 result.export_name=download.suggestedFilename();await ctx.close();
 result.outcome='PASS';
 }catch(e){result.errors.push(e.stack);result.outcome='FAIL';throw e;}
 finally{await browser.close();fs.writeFileSync(path.join(out,engine+'-parity.json'),JSON.stringify(result,null,2));}
})().catch(e=>{console.error(e);process.exitCode=1});
