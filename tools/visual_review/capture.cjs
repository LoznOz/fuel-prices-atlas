/* Uses the existing isolated FPA renderer and a fixed synthetic scenario. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const {playwright, profiles, origin, component, mount, tag} = require('../fpa_dev63/test_ui.cjs');
const screens = require('./screens.json');
const {captureHtml,restingCapture,scenario:reviewScenario}=require('./capture_state.cjs');
const html=captureHtml(tag);
const selectedScreens=process.env.FPA_CAPTURE_SCREENS?.split(',');
for(const p of profiles)if(p.name==='desktop'){p.width=1864;p.height=898;}
const {version} = require(path.join(component, 'manifest.json'));
const [out, engine] = process.argv.slice(2);
const digest = value => crypto.createHash('sha256').update(value).digest('hex');
const fixedClock = new Date('2026-12-01T09:07:35Z');
const modern = !version.endsWith('+wa4') && fs.readFileSync(path.join(component,'atlas_ui.js'),'utf8').includes('price_period');

async function open(root, page, section) {
  await page.evaluate(name => panel.showSection(name), section);
  await root.locator(section === 'home' ? '#overview' : '#' + section).waitFor();
}

async function optionsFixture(page) {
  // This replays the native flow contract. The FPA Options Flow dialog itself is shipped JS.
  const native = modern ? fs.readFileSync(path.join(component,'wa_support.py'),'utf8') : '';
  const statement = key => native.match(new RegExp("^"+key+"='([^'\r\n]+)'","m"))?.[1];
  const consent={personal_use:statement('PERSONAL_USE'),attribution:statement('ATTRIBUTION'),terms_url:statement('TERMS_URL')};
  if(version.includes('.dev70+'))assert.ok(consent.personal_use&&consent.attribution&&consent.terms_url);
  await page.evaluate(({modern,consent}) => {
    const call = hass.callApi.bind(hass);
    const form = (step_id, data_schema, errors = {}) => ({type:'form', flow_id:'synthetic', step_id, data_schema, errors});
    const updates = (enabled=false, errors={}) => form('wa_dormant', [
      {name:'enabled',type:'boolean',default:enabled},
      {name:'resume_after_review',type:'boolean',default:false},
      {name:'rolling_limit',type:'integer',default:32}
    ], errors);
    panel.catalog.provider_entries = [{provider:'WA',entry_id:'synthetic'}];
    let step = 'start';
    hass.callApi = async (method, endpoint, body) => {
      if (!endpoint.startsWith('config/config_entries/options/flow')) return call(method, endpoint, body);
      if (step === 'start') { step = 'menu'; return {type:'menu',flow_id:'synthetic',menu_options:['routine_updates','provider_details']}; }
      if (step === 'menu') { step = 'draft'; return updates(); }
      if (step === 'draft') {
        if (!body.enabled) throw Error('Synthetic updates checkbox was not enabled');
        if (!modern) return updates(true,{base:'wa_enable_confirmation_required'});
        step = 'review';
        return {...form('wa_use',[{name:'acknowledge',type:'boolean',default:false}]),
          description_placeholders:{...consent,review_prompt:'Confirm the conditions to return to your draft.'}};
      }
      if (step === 'review' && body.acknowledge) { step = 'resumed'; return updates(true); }
      throw Error('Unexpected synthetic provider flow stage');
    };
  }, {modern,consent});
}

async function scenario(id, page, root) {
  if (id === 'overview') return;
  const section = id.startsWith('storage-')?'stats':['locations','stats','settings'].includes(id) ? id :
    ['sources','confirmation'].includes(id) ? 'settings' : 'find';
  await open(root,page,section);
  if (id === 'find') {
    await root.locator('#find .station-card-action:visible').first().waitFor();
    return;
  }
  if (id === 'search-tools') {
    await page.evaluate(() => {
      panel.origin.value='saved:1';
      panel.updateUseHome();
      panel.renderSearchSelection();
      panel.catalog.test_locations=[{id:'border',label:'Albury–Wodonga border',latitude:-36.098,longitude:146.905}];
      panel.renderTestLocations();
    });
    await root.getByRole('button',{name:/^use home$/i}).waitFor();
    await root.getByRole('button',{name:/^change search$/i}).click();
  }
  if (id === 'station-details' || id === 'station-source-details') {
    await root.locator('#find .station-card-action').first().click();
    await root.locator('.station-dialog').waitFor();
    await root.locator('.station-dialog > details > summary').filter({hasText:'Station source details & diagnostics'}).click();
    if(id==='station-source-details')await root.locator('.station-dialog .station-facts dt').filter({hasText:'Price status'}).evaluate(el=>el.scrollIntoView({block:'center'}));
  }
  if (id === 'storage-complete' || id === 'storage-partial') {
    await page.evaluate(partial=>{
      const previous=panel._hass.callApi.bind(panel._hass);
      panel._hass.callApi=async(method,endpoint,payload)=>{
        if(endpoint.endsWith('/request_safety')&&payload.operation==='storage_statistics'){
          const measured='2027-01-01T00:00:00+00:00';
          return {storage_statistics:{measured_at:measured,inventory:{measured_at:measured,
            coverage:partial?'partial':'complete',issues:partial?['some entries could not be measured']:[],
            files:partial?18:34,logical_bytes:9000000,allocated_bytes:partial?null:9400000,
            categories:[{category:'Home Assistant FPA stores',files:8,logical_bytes:4000000,allocated_bytes:4100000},
              {category:'Routine provider data — source bodies',files:10,logical_bytes:5000000,allocated_bytes:partial?null:5300000}]},
            providers:[{provider:'WA',coverage:partial?'partial':'complete',files:10,other_files:2,
              logical_bytes:5000000,other_logical_bytes:4096,
              allocated_bytes:partial?null:5300000,other_allocated_bytes:8192}]}};
        }
        return previous(method,endpoint,payload);
      };
    },id==='storage-partial');
    const section=root.locator('#stats details.stats-section').filter({hasText:'FPA storage'});
    await section.locator(':scope > summary').click();
    await section.getByRole('button',{name:'Measure storage'}).click();
    await section.getByText(/^(Total measured|Partial amount observed|Complete scan of known FPA storage locations|Partial measurement, not a total)/).first().waitFor();
    await section.scrollIntoViewIfNeeded();
  }
  if (id === 'sources' || id === 'confirmation') {
    await root.locator('#settings summary').filter({hasText:/^manage sources$/i}).click();
    if (id === 'confirmation') {
      await optionsFixture(page);
      await page.evaluate(() => panel.openProviderOptions('WA'));
      const dialog = root.getByRole('dialog');
      await dialog.getByRole('button',{name:/routine updates/i}).click();
      await dialog.getByRole('checkbox',{name:/^(enabled|Enable routine updates)$/i,exact:true}).check();
      await dialog.getByRole('button',{name:'Continue'}).click();
      await dialog.getByText(modern ? /confirm the conditions to return to your draft|confirm saves this connection.*acceptance and returns to your unsaved Routine updates draft/i : /confirm the conditions before enabling updates/i).waitFor();
    }
  }
  if (id === 'wa-tomorrow') {
    const toggle = root.locator('.period-toggle');
    const button = await toggle.count() ? toggle : root.getByRole('button',{name:'Tomorrow',exact:true});
    await button.click();
    await page.waitForFunction(() => panel.data?.mode === 'tomorrow' && !panel.busy);
    assert.match(await root.locator('#find').innerText(), /1\.699/);
    assert.doesNotMatch(await root.locator('#find').innerText(), /1\.739/);
  }
}

async function checks(id, page, root) {
  const issues = await page.evaluate(() => {
    const main = panel.shadowRoot.querySelector('main');
    const visible = node => node && node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden';
    const problems = [];
    if (main.scrollWidth > main.clientWidth + 1) problems.push('Horizontal content overflow');
    for (const group of panel.shadowRoot.querySelectorAll('.period-group,.search-order-row')) {
      if (!visible(group)) continue;
      for (const button of group.querySelectorAll('button')) {
        if (visible(button) && button.scrollWidth > button.clientWidth + 1) problems.push('Control clips: ' + button.textContent);
      }
    }
    return problems;
  });
  const actions = [];
  for (const control of await root.locator('.nav-icon:visible').all()) {
    const box = await control.boundingBox();
    if (box.width < 44 || box.height < 44) issues.push('Navigation target below 44 × 44 CSS px');
  }
  if (id === 'station-details' && await root.locator('.station-back').count()) {
    await root.locator('.station-back').press('Enter');
    await root.locator('.station-dialog').waitFor({state:'detached'});
    assert(await page.evaluate(() => panel.shadowRoot.activeElement?.matches('.station-card-action')));
    actions.push('Keyboard Back restored focus to the station card');
  }
  if (id === 'wa-tomorrow') {
    await page.emulateMedia({reducedMotion:'reduce'});
    const group = root.locator('.period-group');
    if (await group.count()) {
      const durations = await group.evaluate(node => getComputedStyle(node,'::before').transitionDuration);
      if (!durations.split(',').every(value => parseFloat(value) === 0)) issues.push('Reduced motion leaves outline transitions enabled');
    }
    const toggle = root.locator('.period-toggle');
    const today = await toggle.count() ? toggle : root.getByRole('button',{name:'Today',exact:true});
    await today.press('Enter');
    await page.waitForFunction(() => panel.data?.mode === 'unified' && !panel.busy);
    actions.push('Keyboard switching kept current and future prices separate');
  }
  if (id === 'confirmation' && modern) {
    const dialog = root.getByRole('dialog');
    await dialog.getByRole('checkbox',{name:/confirm these conditions|acknowledge these conditions|agree to comply with supplier terms and conditions/i}).check();
    await dialog.getByRole('button',{name:/^(Continue|Confirm)$/}).click();
    assert(await dialog.getByRole('checkbox',{name:/^(enabled|Enable routine updates)$/i,exact:true}).isChecked());
    assert.equal(await dialog.getByRole('spinbutton',{name:/^(rolling limit|FPA rolling request limit)$/i}).inputValue(),'32');
    actions.push('Synthetic native response returned the original update draft');
  }
  return {issues,actions};
}

async function run() {
  const images = path.join(out,'images');
  fs.mkdirSync(images,{recursive:true});
  require('./preview_fixture.cjs')(path.join(out,'preview-fixture.js'));
  const evidence = {version,engine,captured_at:new Date().toISOString(),fixture_clock:fixedClock.toISOString(),environment:{theme:'matched dark preset #111111/#1c1c1c',locale:'en-AU',timezone:'Australia/Sydney',ha_map:'synthetic placeholder',native_backend:'authored responses',frontend:'exact package JS'},items:{},errors:[]};
  let browser;
  try {
    browser = await playwright[engine].launch({headless:true,...(engine === 'chromium' ? {
      chromiumSandbox:true,args:['--disable-background-networking','--disable-component-update','--disable-sync','--disable-extensions','--host-resolver-rules=MAP * ~NOTFOUND']
    } : {})});
    for (const profile of profiles) {
      for (const [id] of screens) {
        if(selectedScreens&&!selectedScreens.includes(id))continue;
        const key = profile.name + '.' + id;
        const result = evidence.items[key] = {viewport:[profile.width,profile.height],issues:[],actions:[]};
        const context = await browser.newContext({viewport:{width:profile.width,height:profile.height},hasTouch:profile.name!=='desktop',serviceWorkers:'block',timezoneId:'Australia/Sydney',locale:'en-AU',colorScheme:'dark',deviceScaleFactor:1});
        try {
          await context.route('**/*', route => {
            const url = new URL(route.request().url());
            if (url.origin === origin && url.pathname === '/fpa-fuelcheck-review') return route.fulfill({contentType:'text/html; charset=utf-8',body:html});
            if (url.origin === origin && url.pathname.endsWith('.png')) return route.fulfill({path:path.join(component,'brand/icon@2x.png')});
            result.issues.push('Blocked non-fixture request');
            return route.abort();
          });
          const page = await context.newPage();
          page.setDefaultTimeout(5000);
          page.on('pageerror',error => result.issues.push(error.message));
          await page.clock.setFixedTime(fixedClock);
          const root = await mount(page,{wa:id.startsWith('wa-'),scenario:id.startsWith('wa-')?{...reviewScenario,fuel:'u91'}:reviewScenario});
          await scenario(id,page,root);
          result.capture_state=await restingCapture(page);
          const snap = {animations:'allow',caret:'hide'};
          const file = key + '.png';
          const bytes = await page.screenshot({...snap,path:path.join(images,file)});
          result.path = 'images/' + file;
          result.sha256 = digest(bytes);
          result.visual_sha256 = digest(await page.screenshot({...snap,style:'fuel-prices-atlas::part(version){visibility:hidden} .header-version{visibility:hidden!important}'}));
          const assessment = await checks(id,page,root);
          result.issues.push(...assessment.issues);
          result.actions.push(...assessment.actions);
        } catch (error) {
          result.issues.push(error.message.split('\n')[0]);
        } finally {
          await context.close();
        }
        console.log(key, result.path ? 'captured' : 'missing', result.issues.join(' / '));
      }
    }
    if(!selectedScreens)await require('./capture_help.cjs')(browser,out);
  } catch(error) {
    evidence.errors.push(error.message.split('\n')[0]);
  } finally {
    if (browser) await browser.close();
    fs.writeFileSync(path.join(out,'captures.json'),JSON.stringify(evidence,null,2));
  }
}
run().catch(error=>{console.error(error);process.exitCode=1;});
