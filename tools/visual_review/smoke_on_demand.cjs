/* End-to-end smoke test. Must use a disposable copy of the review workspace. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const readline = require('node:readline');
const [python, source, scratch] = process.argv.slice(2);
const {webkit} = require(process.env.FPA_PLAYWRIGHT ||
  'playwright');

async function run() {
  assert(!fs.existsSync(scratch), 'Use a new disposable destination');
  const revision = 'Synthetic-smoke';
  const run = path.join(scratch,'runs',revision);
  fs.mkdirSync(run,{recursive:true});
  const manifest = JSON.parse(fs.readFileSync(path.join(source,'review-manifest.json')));
  manifest.revision = revision;
  fs.writeFileSync(path.join(run,'review-manifest.json'),JSON.stringify(manifest));
  for (const [side] of Object.entries({before:true,after:true})) {
    fs.cpSync(path.join(source,side,'images'),path.join(run,side,'images'),{recursive:true});
  }
  const server = spawn(python,[path.join(__dirname,'fpa_ui_review.py'),'--workspace',scratch,'--revision',revision],{stdio:['ignore','pipe','inherit']});
  let browser;
  try {
    const url = await new Promise((resolve,reject) => {
      const lines = readline.createInterface({input:server.stdout});
      lines.once('line', line => resolve(line.match(/http:\/\/127\.0\.0\.1:\d+/)[0]));
      server.once('exit', code => reject(Error('Local review stopped with ' + code)));
      server.once('error',reject);
    });
    browser = await webkit.launch({headless:true});
    const context = await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
    const blocked = [];
    await context.route('**/*', route => {
      if(route.request().url().startsWith(url + '/')) return route.continue();
      blocked.push(route.request().url());
      return route.abort();
    });
    const page = await context.newPage();
    await page.goto(url);
    await page.getByText('Ready for review.').waitFor();
    await page.getByLabel('Device').selectOption('phone');
    await page.getByLabel('Screen').selectOption('phone.wa-today');
    await page.locator('#pair img').first().waitFor();
    await page.waitForFunction(() => [...document.querySelectorAll('#pair img')].every(i => i.complete && i.naturalWidth > 0));
    await page.getByLabel('Decision').selectOption('Changes required');
    await page.getByLabel('Comments').fill('Synthetic smoke test comment');
    await page.getByRole('button',{name:'Save decision'}).click();
    await page.getByText('Decision saved to the local review history.').waitFor();
    await page.reload();
    await page.getByText('Ready for review.').waitFor();
    assert.equal(await page.getByLabel('Device').inputValue(),'phone');
    assert.equal(await page.getByLabel('Decision').inputValue(),'Changes required');
    assert.equal(await page.getByLabel('Comments').inputValue(),'Synthetic smoke test comment');
    await page.getByLabel('Decision').selectOption('Deferred');
    await page.getByRole('button',{name:'Save decision'}).click();
    await page.getByText('Decision saved to the local review history.').waitFor();
    const history = JSON.parse(fs.readFileSync(path.join(scratch,'decisions.json')));
    assert.deepEqual(history.map(event=>event.decision),['Changes required','Deferred']);
    assert(history.every(event=>event.id==='phone.wa-today'));
    const feedback = await (await context.request.get(url+'/feedback.md')).text();
    assert.match(feedback,/## Deferred/);
    const forbidden = await context.request.post(url+'/decision',{data:{}});
    assert.equal(forbidden.status(),403);
    assert.deepEqual(blocked,[]);
    if (process.env.FPA_REVIEW_SMOKE_IMAGE) await page.screenshot({path:process.env.FPA_REVIEW_SMOKE_IMAGE});
    console.log('PASS local browser comparison, full-resolution images, save, reload, history and feedback');
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
}
run().catch(error=>{console.error(error);process.exitCode=1;});
