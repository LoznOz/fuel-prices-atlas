const assert = require('node:assert/strict');
const fs = require('node:fs');
const {pathToFileURL} = require('node:url');
const playwright = require(process.env.FPA_PLAYWRIGHT || 'playwright');

async function verify(browser, url) {
  const context = await browser.newContext({viewport:{width:390,height:844},acceptDownloads:true,serviceWorkers:'block'});
  let external = 0;
  await context.route(/^https?:/, route => { external++; return route.abort(); });
  await context.addInitScript(() => Object.defineProperty(window,'showSaveFilePicker',{value:undefined,configurable:true}));
  try {
    const page=await context.newPage();
    const errors=[];page.on('pageerror',error=>errors.push(error.message));
    await page.goto(url);
    assert.equal(await page.locator('.item').count(),48);
    assert.equal(await page.locator('#phone [data-role=decision]').count(),16);
    assert.equal(await page.locator('#ipad [data-role=decision],#desktop [data-role=decision]').count(),0);
    await page.getByLabel('Jump to screen').selectOption('ipad.backup-preview');
    assert.equal(await page.locator('[id="ipad.backup-preview"]').getAttribute('open'),'');
    await page.getByLabel('Jump to screen').selectOption('phone.overview');
    const item=page.locator('[id="phone.overview"]');
    await item.getByLabel('Decision').selectOption('Approved');
    await item.getByLabel('Feedback').fill('Synthetic review test');
    const event=page.waitForEvent('download');
    await page.getByRole('button',{name:'Save Progress',exact:true}).click();
    const result=JSON.parse(fs.readFileSync(await (await event).path(),'utf8'));
    assert.equal(result.build,'0.2.0b3.dev63+review2');
    assert.equal(result.review_revision,'V2');
    assert.equal(result.items.length,16);
    assert.equal(result.items.every(x=>x.device==='phone'),true);
    assert.equal(result.complete,false);
    await page.reload();
    await page.getByLabel('Import feedback JSON').setInputFiles({name:'feedback.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(result))});
    await page.waitForFunction(()=>document.getElementById('last-save').textContent.includes('V2 file verified'));
    assert.equal(await item.getByLabel('Feedback').inputValue(),'Synthetic review test');
    assert.equal(await item.getByLabel('Decision').inputValue(),'Approved');
    assert.deepEqual(errors,[]);assert.equal(external,0);
    return {outcome:'PASS',owner_items:16,responsive_reference_items:32,external};
  } finally {await context.close();}
}

(async()=>{
  const evidence={},url=pathToFileURL(process.argv[2]).href;
  for (const engine of ['chromium','webkit']) {
    const browser=await playwright[engine].launch({headless:true,...(engine==='chromium'?{
      chromiumSandbox:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--no-first-run','--host-resolver-rules=MAP * ~NOTFOUND']}: {})});
    try {evidence[engine]=await verify(browser,url);} finally {await browser.close();}
  }
  fs.writeFileSync(process.argv[3],JSON.stringify(evidence,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify(evidence));
})().catch(error=>{console.error(error);process.exitCode=1;});
