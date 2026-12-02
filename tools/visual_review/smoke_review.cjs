// Report-only smoke test. Does not load the FPA integration or use a personal profile.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {pathToFileURL} = require('node:url');
const playwright = require(process.env.FPA_PLAYWRIGHT || 'playwright');

(async () => {
  const url = pathToFileURL(process.argv[2]).href;
  const evidence = {};
  for (const engine of ['chromium','webkit']) {
    const browser = await playwright[engine].launch({headless:true,...(engine==='chromium'?{
      chromiumSandbox:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND']}: {})});
    try {
      const context = await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true,serviceWorkers:'block'});
      let external = 0;
      await context.route(/^https?:/, route => { external++; return route.abort(); });
      const page = await context.newPage();
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(url);
      await page.getByLabel('Jump to screen').selectOption('phone.overview');
      const first = page.locator('[id="phone.overview"]');
      assert.equal(await first.getAttribute('open'), '');
      const png = first.locator('[data-engine=webkit] img').first();
      await png.scrollIntoViewIfNeeded();
      await page.waitForFunction(() => document.querySelector('[id="phone.overview"] [data-engine=webkit] img').naturalWidth === 390);
      await page.getByLabel('Browser engine').selectOption('chromium');
      assert.equal(await first.locator('[data-engine=webkit]').isVisible(),false);
      assert.equal(await first.locator('[data-engine=chromium]').isVisible(),true);
      await first.getByLabel('Decision').selectOption('Changes Required');
      await first.getByLabel('Feedback').fill('Synthetic smoke comment <b>literal</b>');
      const downloaded = page.waitForEvent('download');
      await page.getByRole('button',{name:'Export feedback JSON'}).click();
      const download = await downloaded;
      assert.equal(download.suggestedFilename(),'FPA-Dev63-V1-feedback.json');
      const payload = JSON.parse(fs.readFileSync(await download.path(),'utf8'));
      assert.equal(payload.review_revision,'V1');
      assert.equal(payload.complete,false);
      assert.equal(payload.items.length,60);
      assert.equal(new Set(payload.items.map(item=>item.id)).size,60);
      assert.equal(payload.items.find(item=>item.id==='phone.overview').decision,'Changes Required');
      await page.reload();
      await page.getByLabel('Import feedback JSON').setInputFiles({name:'review.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(payload))});
      await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('Feedback imported'));
      assert.equal(await first.getByLabel('Feedback').inputValue(),'Synthetic smoke comment <b>literal</b>');
      await page.getByLabel('Import feedback JSON').setInputFiles({name:'wrong.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify({...payload,review_revision:'V2'}))});
      await page.waitForFunction(() => document.getElementById('status').textContent.includes('different review'));
      assert.equal(await first.getByLabel('Decision').inputValue(),'Changes Required');
      assert.equal(await page.locator('body').evaluate(node => node.scrollWidth <= innerWidth),true);
      assert.deepEqual(errors,[]);
      assert.equal(external,0);
      evidence[engine]={outcome:'PASS',external,checks:['file URL and full-resolution PNG','compact screen jump','engine toggle','download content','import round trip','wrong revision retains edits','phone width']};
      await context.close();
    } finally { await browser.close(); }
  }
  fs.writeFileSync(process.argv[3],JSON.stringify(evidence,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify(evidence));
})().catch(error => {console.error(error);process.exitCode=1;});
