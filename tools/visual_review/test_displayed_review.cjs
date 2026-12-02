/* Acceptance target: actual pictures and text served by FPA UI Review. Preview is not used. */
const assert=require('node:assert/strict'),fs=require('node:fs'),crypto=require('node:crypto'),path=require('node:path');
const {webkit}=require(process.env.FPA_PLAYWRIGHT||'playwright');
const base='http://127.0.0.1:8768',staging=process.argv[2],out=process.argv[3];
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
(async()=>{
const manifest=JSON.parse(fs.readFileSync(path.join(staging,'review-manifest.json'),'utf8'));
const revision=manifest.revision;
const expectedHelp=Object.keys(JSON.parse(fs.readFileSync(path.join(staging,'help-manifest.json'),'utf8')).items).length;
const expectedStatus=process.env.FPA_EXPECT_VISUAL_STATUS||manifest.visual_acceptance?.status||'controlled';
assert(['awaiting_owner','owner_accepted','controlled'].includes(expectedStatus));
if(expectedStatus==='owner_accepted'){assert.equal(manifest.visual_acceptance.status,expectedStatus);assert.equal(manifest.visual_acceptance.frame_sha256,manifest.items['desktop.overview'].captures.after.sha256);assert.equal(manifest.visual_acceptance.scope,'desktop.overview');}
const browser=await webkit.launch({headless:true});const result={objective:'Actual reviewer displayed after pictures; no preview substitution',cases:[],external_requests:0,physical_acceptance:expectedStatus,acceptance_scope:expectedStatus==='owner_accepted'?'desktop.overview only':'pending'};
try{for(const [device,width,height]of [['desktop',1920,1000],['ipad',768,1024],['phone',390,844]]){
 const context=await browser.newContext({viewport:{width,height},timezoneId:'Australia/Sydney',serviceWorkers:'block'});
 await context.route('**/*',r=>{if(new URL(r.request().url()).origin===base)return r.continue();result.external_requests++;return r.abort();});
 const page=await context.newPage(),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(base+'/?revision='+encodeURIComponent(revision)+'#'+device+'.overview');await page.getByText('Ready for review.',{exact:true}).waitFor();
 const acceptance=await page.locator('#capture-acceptance').innerText();
 if(expectedStatus==='owner_accepted'){assert.match(acceptance,/Owner visually accepted the desktop Fuel overview/);assert.match(acceptance,/Other screens\/devices retain controlled verification only/);}else if(expectedStatus==='awaiting_owner')assert.match(acceptance,/awaiting explicit owner visual acceptance/);else assert.match(acceptance,/Controlled capture verification is separate from owner visual acceptance/);
 const labels=(await page.locator('#builds,#provenance,#progress,#requirements,#preview-links,#pair .meta').allTextContents()).join(' ');
 for(const bad of ['\u00c2\u00b7','\u00c3\u2014','\u00e2\u20ac\u2122'])assert(!labels.includes(bad),'source mojibake in reviewer labels');
 assert(labels.includes('\u00b7'));assert(labels.includes('\u00d7'));assert(labels.includes('window\u2019s'));
 for(const screen of ['overview','find','settings']){
  const id=device+'.'+screen;await page.locator('#screen').selectOption(id);
  const image=page.locator('#pair img').last();await image.waitFor();await image.evaluate(n=>n.decode());
  const src=await image.getAttribute('src'),u=new URL(src);assert.equal(u.origin,base);assert.equal(u.searchParams.get('revision'),revision);
  const response=await context.request.get(src);assert.equal(response.status(),200);const bytes=await response.body();
  const expected=manifest.items[id].captures.after;
  assert.equal(sha(bytes),expected.sha256,'displayed PNG must be the corrected capture, not another rendering');
  assert.equal(u.searchParams.get('sha256'),expected.sha256);
  assert.deepEqual([bytes.readUInt32BE(16),bytes.readUInt32BE(20)],expected.viewport);
  const full=page.locator('#pair a.zoom').last();assert.equal(await full.getAttribute('href'),src);
  assert.equal(expected.capture_state.rootFontSize,'14px');assert.deepEqual(expected.capture_state.focusVisible,[]);
  result.cases.push({device,screen,displayed_sha256:expected.sha256,viewport:expected.viewport});
 }
 assert.deepEqual(errors,[]);await context.close();
}
const helpContext=await browser.newContext();
await helpContext.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
const helpPage=await helpContext.newPage();await helpPage.goto(base+'/help?revision='+encodeURIComponent(revision));
await helpPage.getByLabel('Proposed replacement wording — review proposal only',{exact:true}).waitFor();
assert.equal(await helpPage.locator('#entries option').count(),expectedHelp);
const helpLabels=await helpPage.locator('#build').innerText();assert(helpLabels.includes('\u00b7'));assert(!helpLabels.includes('\u00c2\u00b7'));
result.help_entries=expectedHelp;
// Fetch the exact full-resolution owner inspection frame from the same displayed image route.
const status=await helpPage.evaluate(async()=>await(await fetch('/review-status.json?revision='+encodeURIComponent(new URL(location.href).searchParams.get('revision')))).json());assert.equal(status.bind_address,'127.0.0.1');await helpContext.close();
result.outcome='PASS';
}finally{await browser.close();fs.writeFileSync(out,JSON.stringify(result,null,2));}
})().catch(e=>{console.error(e);process.exitCode=1});
