/* Isolated browser journeys using the shipped FPA UI and a synthetic HA transport. */
const assert = require('node:assert/strict');
const {playwright, mount, origin, tag} = require('../fpa_dev63/test_ui.cjs');
const {captureHtml} = require('../visual_review/capture_state.cjs');

async function backupJourneys(engine) {
 const browser = await playwright[engine].launch({headless:true});
 try {
  for (const [route, viewport] of [
   ['panel', {width:1440,height:960}],
   ['settings', {width:390,height:844}],
  ]) {
   const context = await browser.newContext({viewport, serviceWorkers:'block', acceptDownloads:true});
   await context.route('**/*', request => {
    const url = new URL(request.request().url());
    if (url.origin !== origin || url.pathname !== '/fpa-fuelcheck-review') return request.abort();
    return request.fulfill({contentType:'text/html; charset=utf-8',body:captureHtml(tag,'light')});
   });
   const page = await context.newPage();
   const errors = [];
   page.on('pageerror', error => errors.push(error.message));
   try {
    await mount(page);
    await page.evaluate(route => {
     const pricePanel = document.querySelector('fuel-prices-atlas');
     const hass = pricePanel._hass;
     const server = fpaBackupServer(hass), user = hass.user.id;
     const key = fpaBackupKeys(server,user);
     const other = fpaBackupKeys(server,'another-ha-user');
     const otherServer = fpaBackupKeys('https://another-installation.invalid/','another-ha-user');
     localStorage.setItem(key.navigation,JSON.stringify({preferred:'waze'}));
     localStorage.setItem(other.navigation,JSON.stringify({preferred:'apple'}));
     localStorage.setItem(otherServer.navigation,JSON.stringify({preferred:'apple'}));
     window.backupRequests = [];
     window.nativeWrites = 0;
     window.backupKeys = {key,other,otherServer};
     const callApi = hass.callApi.bind(hass);
     hass.callApi = async (method, url, data) => {
      if (url !== 'fuel_prices_atlas/settings_backup') return callApi(method,url,data);
      backupRequests.push(structuredClone(data));
      if (data.operation === 'export') return {yaml:'format: fpa.settings\nversion: 2\n'};
      if (data.operation === 'preview') return {
       fingerprint:'preview-'+data.browser.navigation, can_apply:true,
       changes:[{category:'browser',action:'replace',before:'waze',after:'google'}],
      };
      assertBackupPreview(data);
      // The fixture models the existing idempotent server apply contract.
      nativeWrites = 1;
      return {browser:{...data.browser,navigation:'google',station_change_days:14,appearance:{fuel:'#226633'}}};
     };
     function assertBackupPreview(data) {
      if (data.fingerprint !== 'preview-'+data.browser.navigation) throw Error('Unexpected preview');
     }
     if (route === 'settings') {
      pricePanel.remove();
      const element = document.createElement('fpa-settings-backup');
      document.body.append(element);
      element.hass={...hass,user:{...hass.user,is_admin:false}};
      window.backupPanel = element;
      window.backupHass = hass;
     } else {
      pricePanel.showSection('settings');
      pricePanel.shadowRoot.querySelector('.backup-settings > summary').click();
     }
    },route);
    const root = page.locator(route==='settings'?'fpa-settings-backup':'.backup-settings');
    if (route==='settings') {
     assert.equal(await root.getByRole('button',{name:'Save FPA settings (YAML)'}).count(),0);
     assert.equal(await root.getByRole('link',{name:'Back to FPA integration settings'}).getAttribute('href'),
      '/config/integrations/integration/fuel_prices_atlas');
     await page.evaluate(()=>{backupPanel.hass=backupHass;});
    }
    const exportButton = root.getByRole('button',{name:'Save FPA settings (YAML)'});
    const download = page.waitForEvent('download');
    await exportButton.click();
    assert.match((await download).suggestedFilename(),/^\d{8}_\d{4}_fpa_settings\.yaml$/);
    assert.equal(await page.evaluate(()=>backupRequests[0].browser.navigation),'waze');
    const file = root.locator('input[type=file]');
    await file.setInputFiles({name:'settings.yaml',mimeType:'application/yaml',
     buffer:Buffer.from('format: fpa.settings\nversion: 1\n')});
    const preview = root.getByRole('button',{name:'Preview restore'});
    const apply = root.getByRole('button',{name:'Apply restore'});
    await preview.click();
    await root.getByText('Review the changes and confirm to apply.').waitFor();
    await page.evaluate(()=>{
     const set = Storage.prototype.setItem;
     window.restoreStorageWrite = () => {Storage.prototype.setItem = set;};
     Storage.prototype.setItem = function(key,data){
      if(key===backupKeys.key.navigation)throw new DOMException('Synthetic blocked write','QuotaExceededError');
      return set.call(this,key,data);
     };
    });
    page.once('dialog', dialog=>dialog.accept());
    await apply.click();
    await root.getByText(/Browser preferences could not be verified/).waitFor();
    assert.deepEqual(await page.evaluate(()=>[
     localStorage.getItem(backupKeys.key.appearance),
     JSON.parse(localStorage.getItem(backupKeys.key.navigation)).preferred,
    ]),[null,'waze']);
    await page.evaluate(()=>restoreStorageWrite());
    await preview.click();
    await root.getByText('Review the changes and confirm to apply.').waitFor();
    page.once('dialog', dialog=>dialog.accept());
    await apply.click();
    await root.getByText('Home Assistant settings and browser preferences restored.').waitFor();
    assert.deepEqual(await page.evaluate(()=>[
     ...Object.values(backupKeys).map(({navigation})=>JSON.parse(localStorage.getItem(navigation)).preferred),
     JSON.parse(localStorage.getItem(backupKeys.key.station_change_days)),nativeWrites,
    ]),['google','apple','apple',14,1]);
    if (route==='settings') {
     const otherPage = await (await browser.newContext({viewport})).newPage();
     await otherPage.route('**/*',route=>route.fulfill({body:'<!doctype html>'}));
     await otherPage.goto(origin);
     assert.equal(await otherPage.evaluate(()=>localStorage.length),0);
     await otherPage.context().close();
    }
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({scope:'shared backup frontend with synthetic HA transport',engine,route,status:'PASS'}));
   } finally {await context.close();}
  }
 } finally {await browser.close();}
}

module.exports = {backupJourneys};
if (require.main===module) backupJourneys(process.argv[2]||'chromium').catch(error=>{
 console.error(error);
 process.exitCode=1;
});
