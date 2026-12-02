// Standalone report only. Force the portable download path in each browser,
// and simulate the optional native picker to check its success/cancel/fail states.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {pathToFileURL} = require('node:url');
const playwright = require(process.env.FPA_PLAYWRIGHT || 'playwright');

async function run(context, url) {
  let external = 0;
  await context.route(/^https?:/, route => { external++; return route.abort(); });
  await context.addInitScript(() => {
    Object.defineProperty(window,'showSaveFilePicker',{value:undefined,writable:true,configurable:true});
  });
  let page = await context.newPage();
  const errors = [];
  function monitor(p) { p.on('pageerror', error => errors.push(error.message)); }
  monitor(page);
  await page.clock.install({time:new Date('2026-12-01T09:07:30Z')});
  await page.clock.pauseAt(new Date('2026-12-01T09:07:35Z'));
  await page.goto(url);
  const id = 'desktop.station-details';
  await page.getByLabel('Jump to screen').selectOption(id);
  const item = () => page.locator(`[id="${id}"]`);
  const save = () => page.getByRole('button',{name:'Save Progress',exact:true});
  const comment = () => item().getByLabel('Feedback');
  const waitText = (selector, phrase) => page.waitForFunction(([sel, text]) => document.querySelector(sel).textContent.includes(text),[selector,phrase]);
  for (const [width,height] of [[320,650],[390,844],[768,1024],[1440,900]]) {
    await page.setViewportSize({width,height});
    for (const control of [item().locator('[data-engine=webkit] img').first(), comment()]) {
      await control.evaluate(node => node.scrollIntoView({block:'center'}));
      assert.equal(await page.evaluate(() => {
        const content = document.getElementById('review-content');
        const bar = document.querySelector('.save-bar');
        const button = document.getElementById('save-progress');
        const area = content.getBoundingClientRect(), reserved = bar.getBoundingClientRect(), action = button.getBoundingClientRect();
        return content.scrollTop > 0 && area.bottom <= reserved.top + 1 &&
          action.top >= reserved.top && action.bottom <= innerHeight + 1 &&
          action.left >= 0 && action.right <= innerWidth && content.scrollWidth <= content.clientWidth + 1;
      }),true,`Dedicated Save Progress row at ${width}px`);
    }
  }
  await comment().fill('First pass <literal>');
  await item().getByLabel('Decision').selectOption('Changes Required');
  const other = page.locator('[id="phone.overview"]');
  await page.getByLabel('Jump to screen').selectOption('phone.overview');
  await other.getByLabel('Feedback').fill('Comment on an incomplete item');
  await waitText('#dirty','Unsaved changes');

  async function download() {
    const event = page.waitForEvent('download');
    await save().click();
    const file = await event;
    const payload = JSON.parse(fs.readFileSync(await file.path(),'utf8'));
    assert.match(file.suggestedFilename(),/^FPA_UI_Review_Dev63_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?:_\d{2,})?\.json$/);
    assert.equal(payload.review_revision,'V2');
    assert.equal(payload.complete,false);
    assert.equal(payload.items.length,60);
    assert.equal(new Set(payload.items.map(entry => entry.id)).size,60);
    return {name:file.suggestedFilename(),payload};
  }
  async function importFile(data) {
    await page.getByLabel('Import feedback JSON').setInputFiles({name:'review.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(data))});
  }
  const first = await download();
  await waitText('#save-note','Download requested');
  await waitText('#last-save','No confirmed save');
  await waitText('#dirty','Unsaved changes');
  await importFile(first.payload);
  await waitText('#last-save','V2 file verified');
  await waitText('#dirty','Feedback matches confirmed file');

  await page.getByLabel('Jump to screen').selectOption(id);
  await comment().fill('Second pass with more detail');
  const second = await download();
  assert.equal(first.name,'FPA_UI_Review_Dev63_2026-12-01_20-07-35.json');
  assert.equal(second.name,'FPA_UI_Review_Dev63_2026-12-01_20-07-35_02.json');
  assert.deepEqual(second.payload.items.map(entry => entry.id),first.payload.items.map(entry => entry.id));
  assert.equal(second.payload.items.find(entry => entry.id === 'phone.overview').decision,null);
  assert.equal(second.payload.items.find(entry => entry.id === 'phone.overview').comment,'Comment on an incomplete item');
  assert.equal(second.payload.items.find(entry => entry.id === id).comment,'Second pass with more detail');
  await comment().fill('Unsaved interruption');
  await waitText('#save-note','earlier snapshot');
  const dismissImport = dialog => dialog.dismiss();
  page.once('dialog',dismissImport);
  await importFile(first.payload);
  await waitText('#status','Import cancelled');
  assert.equal(await comment().inputValue(),'Unsaved interruption');
  await page.reload();
  await waitText('#last-save','No confirmed save');
  assert.equal(await comment().inputValue(),'');
  await page.close();
  page = await context.newPage();
  monitor(page);
  await page.clock.install({time:new Date('2026-12-01T09:07:30Z')});
  await page.clock.pauseAt(new Date('2026-12-01T09:07:35Z'));
  await page.goto(url);
  await importFile(second.payload);
  await waitText('#last-save','V2 file verified');
  assert.equal(await comment().inputValue(),'Second pass with more detail');
  assert.equal(await item().getByLabel('Decision').inputValue(),'Changes Required');
  await importFile({...second.payload,review_revision:'V9'});
  await waitText('#status','different review');
  assert.equal(await comment().inputValue(),'Second pass with more detail');

  // Compatibility with an existing owner V1 export of the identical screen set.
  await importFile({...second.payload,review_revision:'V1'});
  await waitText('#last-save','V1 file verified');
  await waitText('#dirty','Unsaved changes');
  const migrated = await download();
  assert.equal(migrated.payload.carried_from_review_revision,'V1');

  await page.evaluate(() => {
    window.showSaveFilePicker = async () => ({getFile:async()=>({size:0}),createWritable:async () => ({
      write:async bytes => { window.pickerPayload = JSON.parse(await bytes.text()); },
      close:async () => {}, abort:async () => {}
    })});
  });
  await save().click();
  await waitText('#last-save','File saved');
  assert.equal(await page.evaluate(() => window.pickerPayload.items.length),60);
  await comment().fill('Unconfirmed picker edit');
  await page.evaluate(() => { window.showSaveFilePicker = async () => { throw new DOMException('Cancelled','AbortError'); }; });
  await save().click();
  await waitText('#save-note','Save cancelled');
  await waitText('#dirty','Unsaved changes');
  await page.evaluate(() => {
    window.showSaveFilePicker = async () => ({getFile:async()=>({size:0}),createWritable:async () => ({
      write:async () => {}, close:async () => { throw Error('Synthetic close failure'); }, abort:async () => {}
    })});
  });
  await save().click();
  await waitText('#save-note','Save failed');
  await waitText('#dirty','Unsaved changes');
  assert.equal(await comment().inputValue(),'Unconfirmed picker edit');
  await page.evaluate(()=>{window.pickerWrite=false;window.showSaveFilePicker=async()=>({getFile:async()=>({size:42}),createWritable:async()=>{window.pickerWrite=true;throw Error('must not write');}});});
  await save().click();await waitText('#save-note','Existing feedback retained');
  assert.equal(await page.evaluate(()=>window.pickerWrite),false);
  assert.equal(await comment().inputValue(),'Unconfirmed picker edit');
  assert.deepEqual(errors,[]);
  assert.equal(external,0);
  return {outcome:'PASS',external,checks:['reserved bar at 320/390/768/1440px','partial snapshots and repeated downloads',
    'unconfirmed download and confirmed import','reload and interrupted-review resume','declined stale and rejected invalid import',
    'V1 migration','simulated native picker success, cancellation and close failure']};
}

(async () => {
  const evidence = {};
  for (const engine of ['chromium','webkit']) {
    const browser = await playwright[engine].launch({headless:true,...(engine==='chromium'?{
      chromiumSandbox:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND']}: {})});
    try {
      const context = await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true,serviceWorkers:'block',timezoneId:'Australia/Sydney'});
      context.setDefaultTimeout(8000);
      evidence[engine] = await run(context,pathToFileURL(process.argv[2]).href);
      await context.close();
    } finally { await browser.close(); }
  }
  fs.writeFileSync(process.argv[3],JSON.stringify(evidence,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify(evidence));
})().catch(error => {console.error(error);process.exitCode=1;});
