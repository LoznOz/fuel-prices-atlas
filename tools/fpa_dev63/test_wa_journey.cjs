/* Runs the shipped Find fuel view with synthetic Home Assistant responses. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const playwright = require(process.env.FPA_PLAYWRIGHT || 'playwright');
const output = path.resolve(process.argv[2]);
const engine = process.env.FPA_ENGINE || 'chromium';
const component = path.resolve(process.env.FPA_COMPONENT || path.join(__dirname, '../../custom_components/fuel_prices_atlas'));
const fixture = require('../fpa_dev48_consolidated/verification/ui-fixture.json');
const assets = ['frontend_datetime.js', 'consumer_ui.js', 'atlas_ui.js', 'monitor_ui.js', 'fuelcheck_panel.js']
  .map(name => fs.readFileSync(path.join(component, name), 'utf8')).join('\n');
const origin = 'https://fpa.invalid';

async function run() {
  const scratch = path.join(output, 'isolated');
  fs.mkdirSync(scratch, { recursive: true });
  process.env.TEMP = scratch;
  process.env.TMP = scratch;
  const options = engine === 'chromium' ? { chromiumSandbox: true, args: [
    '--disable-gpu', '--disable-background-networking', '--disable-component-update',
    '--disable-sync', '--disable-extensions', '--host-resolver-rules=MAP * ~NOTFOUND',
  ] } : {};
  const browser = await playwright[engine].launch({ headless: true, ...options });
  const results = [];
  try {
    for (const [profile, width, height] of [['desktop', 1440, 1000], ['tablet', 768, 1024], ['mobile', 390, 844]]) {
      const external = [];
      const context = await browser.newContext({ viewport: { width, height }, serviceWorkers: 'block' });
      await context.route('**/*', route => {
        const url = new URL(route.request().url());
        if (url.origin === origin && url.pathname === '/') {
          return route.fulfill({ contentType: 'text/html', body: '<meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0;--primary-text-color:#202124;--primary-background-color:#fff;--card-background-color:#fff}</style><fuel-prices-atlas></fuel-prices-atlas>' });
        }
        if (url.origin === origin) {
          if (url.pathname.endsWith('icon.png')) return route.fulfill({ path: path.join(component, 'brand/icon.png') });
          return route.fulfill({ status: 404 });
        }
        external.push(url.origin);
        return route.abort();
      });
      const page = await context.newPage();
      page.on('pageerror', error => console.error('Page error:', error.message));
      await page.goto(origin);
      await page.clock.install({ time: new Date('2026-11-21T07:00:00Z') });
      await page.addScriptTag({ content: assets });
      await page.evaluate(({ fixture, version }) => {
        const now = new Date();
        const future = '2026-11-21T22:00:00Z';
        const displayUntil = new Date(+now + 3600 * 1000).toISOString();
        const domains = { ...fixture.nearest.domains, WA: {
          cache_state: 'acquired_cache', fetch_status: 'acquisition_disabled',
          credential_status: 'not_required', personal_use_status: 'personal_use_confirmed', coverage_status: 'metropolitan_only',
          automatic_updates_configured: false, acquisition_enabled: false,
        } };
        const sourceLicences = [{ source: 'FuelWatch, Government of Western Australia',
          licence_url: 'https://www.fuelwatch.wa.gov.au/', link_label: 'FuelWatch source',
          notices: [{ id: 'synthetic', text: 'Copyright 2025 FuelWatch. All Rights Reserved.' }] }];
        const station = {
          ...fixture.nearest.results[0],
          station_name: 'Example Fuel Perth', provider: 'WA', source_domain: 'fuelwatch-metro',
          geographical_jurisdiction: 'WA', availability: 'not_provided',
          native_fuel: '11', canonical_fuel: 'premium_diesel', source_fuel_name: 'Brand Diesel',
          acquired_utc: now.toISOString(), display_until: displayUntil,
          interpretation: 'current_effective_published', directions: null, compliance: sourceLicences[0],
        };
        window.queries = [];
        window.forceEmpty = false;
        window.unscheduled = false;
        window.panel = document.querySelector('fuel-prices-atlas');
        panel.hass = {
          connected: true, user: { id: 'synthetic-owner', is_admin: true }, states: {},
          config: { latitude: -31.95, longitude: 115.86, time_zone: 'Australia/Perth' },
          locale: { language: 'en-AU', time_zone: 'server' }, hassUrl: () => location.origin,
          async callApi(method, endpoint, { operation, payload }) {
            if (endpoint !== 'fuel_prices_atlas/fuelcheck_review') throw Error(endpoint);
            if (operation === 'catalog') return { ...fixture.catalog, integration_version: version, default_fuel: 'premium_diesel', source_licences: sourceLicences,
              location_management: { owner_entry_id: 'synthetic', fixed_home: { latitude: -31.95, longitude: 115.86 }, home_jurisdiction: 'WA' } };
            if (operation === 'status') return { domains };
            if (operation === 'api_usage') return { providers: [] };
            if (operation === 'monitors') return { favourites: [], monitors: [], values: {} };
            if (operation !== 'query') throw Error(operation);
            queries.push({ mode: payload.mode, ranking: payload.browse.ranking });
            if (window.nswOnly) {
              const current = {...fixture.nearest.results[0],display_until:displayUntil};
              return {...fixture.nearest,domains:fixture.nearest.domains,mode:payload.mode,
                results:payload.mode==='tomorrow'?[]:[current],
                page:{...payload.browse,total:payload.mode==='tomorrow'?0:1,revision:'nsw-only'}};
            }
            if (window.forceEmpty) {
              return { ...fixture.nearest, domains, source_licences: sourceLicences, mode: payload.mode,
                price_period: { future_supported: true, state: window.unscheduled ? 'not_yet_published' : 'no_eligible_saved_prices',expected_publication:'2026-11-21T06:30:00Z' },
                results: [], nearest: [], cheapest: [], search_state: 'partial_coverage',
                page: { ...payload.browse, total: 0, revision: 'partial-wa' } };
            }
            const tomorrow = payload.mode === 'tomorrow';
            const row = { ...station, price_exact: tomorrow ? '1.699' : '1.799',
              ...(tomorrow ? { effective_from: future, interpretation: 'tomorrow_effective_published' } : {}) };
            return { ...fixture.nearest, domains, source_licences: sourceLicences, mode: payload.mode, results: [row], nearest: [row], cheapest: [row],
              page: { ...payload.browse, total: 1, revision: payload.mode }, tomorrow_effective_from: future,price_period:{future_supported:true,state:'available'} };
          },
        };
      }, { fixture, version: require(path.join(component, 'manifest.json')).version });
      try {
        await page.waitForFunction(() => panel.ready && panel.data && !panel.busy, null, { timeout: 8000 });
      } catch (error) {
        console.error(await page.evaluate(() => ({ ready: panel.ready, queries, message: panel.message?.textContent,
          view: panel.shadowRoot?.textContent.slice(-430) })));
        throw error;
      }
      await page.evaluate(() => panel.showSection('find'));
      const view = page.locator('fuel-prices-atlas');
      const segments = view.locator('.period-group');
      const segmented = await segments.count() === 1;
      const button = segmented ? segments.getByRole('button', { name: 'Tomorrow' }) : view.locator('.period-toggle');
      const today = segmented ? segments.getByRole('button', { name: 'Today' }) : button;
      await button.waitFor();
      if (segmented) {
        const layout = await page.evaluate(() => {
          const row = panel.findOrderRow.getBoundingClientRect();
          const groups = [...panel.findOrderRow.querySelectorAll('.search-order')];
          return groups.every(group => {
            const bounds = group.getBoundingClientRect();
            return bounds.right <= row.right + 1 &&
              [...group.querySelectorAll('button')].every(item => item.scrollWidth <= item.clientWidth + 1);
          });
        });
        assert.equal(layout, true, 'Price period and ranking labels fit their controls');
      }
      await page.screenshot({ path: path.join(output, profile + '-today.png') });
      await button.click();
      await page.waitForFunction(() => panel.data?.mode === 'tomorrow' && !panel.busy);
      const tomorrowText = await view.locator('#find').innerText();
      assert.match(tomorrowText, /Prices effective/);
      assert.match(tomorrowText, /1[.]699/);
      assert.doesNotMatch(tomorrowText, /1[.]799/);
      if (segmented) {
        await page.waitForFunction(() => {
          const group = panel.periodGroup;
          const selected = panel.periodButtons.tomorrow;
          const outline = getComputedStyle(group, '::before').transform;
          return outline !== 'none' &&
            Math.abs(new DOMMatrix(outline).m41 - selected.offsetLeft) < 1;
        });
      }
      await page.screenshot({ path: path.join(output, profile + '-tomorrow.png') });
      const version = require(path.join(component, 'manifest.json')).version;
      const dev72 = version.includes('.dev72+');
      const ownerBuild = version.includes('+owner') || dev72;
      const dev71 = version.includes('.dev71+') || dev72;
      const dev70 = dev71 || version.includes('.dev70+');
      if (dev70) {
        await button.press('Tab');
        await page.keyboard.press('Shift+Tab');
        await page.waitForFunction(dev71 => {
          const button = panel.periodButtons.tomorrow;
          const selected = getComputedStyle(panel.periodGroup,'::before');
          const focus = getComputedStyle(button);
          if(!button.matches(':focus-visible')) return false;
          if(!dev71) return focus.outlineStyle === 'none' && selected.borderTopStyle === 'dashed';
          const rank = getComputedStyle(panel.rankButtons.nearest.parentElement,'::before');
          return selected.borderTopStyle === rank.borderTopStyle &&
            (focus.outlineStyle !== 'none' || focus.boxShadow !== 'none') &&
            panel.notice.classList.contains('effective-price-notice');
        },dev71);
        const attribution = await page.evaluate(dev72 => {
          const row = panel.rows[0];
          const repeated = {...row,station_code:'other fixture station'};
          const collection = document.createDocumentFragment();
          panel.collectionNotices(collection,[row,repeated]);
          return {
            notices: [...collection.querySelectorAll('.source-notice')].map(node=>node.textContent),
            links: [...collection.querySelectorAll(dev72?'a':'.source-terms-link')].map(node=>node.href),
            source: collection.querySelector('p').textContent,
            anchor: collection.querySelector('a').textContent,
          };
        },dev72);
        if(dev72){
          assert.equal(attribution.source,'Source: FuelWatch, Government of Western Australia');
          assert.equal(attribution.anchor,'FuelWatch');
        }
        assert.deepEqual(attribution.notices,['Copyright 2025 FuelWatch. All Rights Reserved.']);
        assert.deepEqual(attribution.links,['https://www.fuelwatch.wa.gov.au/']);
      }
      if (ownerBuild) {
        const badge = view.locator('.is-tomorrow').first();
        assert.equal(await badge.textContent(), 'Tomorrow');
        const contrast = await page.evaluate(async () => {
          const values = [];
          for (const [background,text] of [['#131313','#fff'],['#fff','#202124']]) {
            panel.style.backgroundColor = background;
            document.body.style.setProperty('--card-background-color',background);
            document.body.style.setProperty('--primary-text-color',text);
            panel.applyAppearance({});
            const badge = panel.shadowRoot.querySelector('#find .is-tomorrow');
            const colour = getComputedStyle(badge).color;
            const surface = getComputedStyle(badge.closest('.compact-station')).backgroundColor;
            // CSS color-mix is reported as color(srgb ...) by WebKit.
            const ctx = document.createElement('canvas').getContext('2d');
            ctx.fillStyle = surface;
            ctx.fillRect(0,0,1,1);
            const rgb = [...ctx.getImageData(0,0,1,1).data].slice(0,3).join(',');
            values.push({colour,ratio:panel.sourceContrast(colour,`rgb(${rgb})`)});
          }
          return values;
        });
        assert.notEqual(contrast[0].colour,contrast[1].colour);
        if(dev72){
          assert.deepEqual(contrast.map(entry=>entry.colour),['rgb(166, 217, 255)','rgb(23, 100, 146)']);
          const preferences=await page.evaluate(()=>{
            panel.applyAppearance({tomorrow:'#31577c',delayed:'#8b1e2d'});
            const badge=panel.shadowRoot.querySelector('#find .is-tomorrow');
            const delayed=panel.delayedIndicator(document.createDocumentFragment(),{temporal:{publication_delay_hours:24}});
            panel.shadowRoot.querySelector('#find').append(delayed);
            const result=[getComputedStyle(badge).color,getComputedStyle(delayed.querySelector('summary')).color];
            delayed.remove();panel.applyAppearance({});
            return result;
          });
          assert.deepEqual(preferences,['rgb(49, 87, 124)','rgb(139, 30, 45)']);
        }
        assert(contrast.every(entry => entry.ratio >= 4.5), JSON.stringify(contrast));
        const controls = await page.evaluate(() => {
          const nodes = [...panel.shadowRoot.querySelectorAll('header .nav-icon')]
            .filter(node => node.getClientRects().length);
          return nodes.map(node => {
            const box = node.getBoundingClientRect(), icon = getComputedStyle(node,'::before');
            return {width:box.width,height:box.height,border:getComputedStyle(node).borderTopWidth,
              background:icon.backgroundColor,name:node.getAttribute('aria-label')};
          });
        });
        assert.equal(controls.length,2);
        assert(controls.every(icon => icon.width >= 44 && icon.height >= 44 && icon.border === '0px' &&
          icon.background === 'rgb(0, 0, 0)' && icon.name));
        const layout = await page.evaluate(() => {
          const actions=panel.shadowRoot.querySelector('.search-actions');
          const status=panel.priceStatus;
          return !actions.parentElement.contains(status) &&
            status.getBoundingClientRect().top >= actions.getBoundingClientRect().bottom &&
            !panel.resultContext.textContent.endsWith('radius');
        });
        assert(layout);
      }
      await today.click();
      await page.waitForFunction(() => panel.data?.mode === 'unified' && !panel.busy);
      if(dev72)assert.equal(await view.locator('#find .card-delay:visible').filter({hasText:/^Daily$/}).count(),0);
      const queries = await page.evaluate(() => window.queries);
      const journey = queries.slice(-3);
      assert.deepEqual(journey.map(query => query.mode), ['unified', 'tomorrow', 'unified']);
      assert.equal(new Set(journey.map(query => query.ranking)).size, 1);
      assert.deepEqual(external, []);
      results.push({ engine, profile, width, height, journey, externalRequests: external.length });
      if (segmented || require(path.join(component, 'manifest.json')).version.endsWith('+wa4')) {
        await page.evaluate(async () => {
          window.forceEmpty = true;
          await panel.search(false, { refresh: true });
        });
        await view.getByText(dev71 ? /Geographic completeness of the saved FuelWatch responses is unverified/i : /Regional prices may be available from FuelWatch/).first().waitFor();
        await page.evaluate(async () => {
          window.forceEmpty = false;
        window.unscheduled = false;
          await panel.search(false, { refresh: true });
        });
        results.at(-1).partialCoverage = 'confirmed';
      }
      if (segmented) {
        await page.evaluate(() => { window.forceEmpty = true; window.unscheduled = true; });
        await button.focus();
        await button.press('Enter');
        await page.waitForFunction(mode => panel.data?.mode === mode && !panel.busy, dev70 ? 'unified' : 'tomorrow');
        await view.getByRole('status').getByText(dev72 ? /wa prices are expected to be issued after .*2:30.?pm Perth time/i : dev70 ? /expected after .*2:30 pm.*Publication has yet to be confirmed/i : /not published yet|expected from 2:30 pm/i).waitFor();
        if (dev70) assert.equal(await segments.isVisible(), false);
        await page.screenshot({ path: path.join(output, profile + '-before-publication.png') });
        await page.evaluate(async () => {
          window.unscheduled = false;
          await panel.search(false, { refresh: true });
        });
        assert.match(await view.locator('#find').innerText(), /No eligible saved prices for tomorrow/);
        if (dev70) {
          assert.equal(await segments.isVisible(), false);
          await page.evaluate(async () => { window.forceEmpty = false; await panel.search(false, { refresh: true }); });
          await button.waitFor();
          assert.equal(await segments.evaluate(node => getComputedStyle(node).borderTopColor),
            await view.locator('#find .search-order[aria-label="Order eligible results"]').first()
              .evaluate(node => getComputedStyle(node).borderTopColor));
        } else {
          assert.equal(await button.getAttribute('aria-pressed'), 'true');
          await today.click();
          await page.waitForFunction(() => panel.data?.mode === 'unified' && !panel.busy);
        }
        results.at(-1).periodStates = 'before publication and unavailable verified';
        if (ownerBuild) {
          await page.evaluate(async () => {window.nswOnly=true;panel.mode.value='tomorrow';await panel.search();});
          await page.waitForFunction(() => panel.data?.mode === 'unified' && !panel.busy);
          assert.equal(await segments.isVisible(),false);
          results.at(-1).ownerChecks = 'price-period contrast across themes, circular navigation, separate status and NSW fallback';
        }
      } else {
      await page.evaluate(() => {
        // A review mock-up only. The packaged view retains its original toggle.
        const control = panel.periodToggle;
        const group = panel.el('div', '');
        group.setAttribute('role', 'group');
        group.setAttribute('aria-label', 'FuelWatch prices');
        group.style.cssText = 'display:flex;flex-wrap:wrap;align-items:center;gap:.35rem;margin:.5rem 0';
        const source = panel.el('strong', 'FuelWatch prices', group);
        source.style.marginInlineEnd = '.25rem';
        const effective = panel.el('div', '');
        effective.style.cssText = 'font-size:.85rem;margin:0 0 .55rem';
        const render = () => {
          const following = panel.mode.value === 'tomorrow';
          current.setAttribute('aria-pressed', String(!following));
          tomorrow.setAttribute('aria-pressed', String(following));
          current.style.borderColor = following ? '' : '#13766a';
          tomorrow.style.borderColor = following ? '#13766a' : '';
          current.style.fontWeight = following ? '' : '700';
          tomorrow.style.fontWeight = following ? '700' : '';
          effective.textContent = following ? 'Published by FuelWatch. Effective 22 Nov 2026 from 6 am AWST.'
            : 'FuelWatch prices effective 21 Nov 2026 from 6 am AWST.';
        };
        const current = panel.button('Current', group, () => {
          if (panel.mode.value === 'tomorrow') control.click();
          render();
        });
        const tomorrow = panel.button('Tomorrow', group, () => {
          if (panel.mode.value !== 'tomorrow') control.click();
          render();
        });
        control.hidden = true;
        const syncPeriod = panel.updatePeriod.bind(panel);
        panel.updatePeriod = data => {
          syncPeriod(data);
          control.hidden = true;
          panel.notice.textContent = '';
          render();
        };
        panel.findOrderRow.after(group, effective);
        render();
      });
      await view.getByRole('group', { name: 'FuelWatch prices' }).getByRole('button', { name: 'Tomorrow' }).click();
      await page.waitForFunction(() => panel.data?.mode === 'tomorrow' && !panel.busy);
      assert.match(await view.locator('#find').innerText(), /Published by FuelWatch.*22 Nov 2026 from 6 am AWST/);
      await page.screenshot({ path: path.join(output, profile + '-proposal.png') });
      }
      await page.evaluate(() => panel.showSection('settings'));
      await view.locator('#settings summary').filter({ hasText: /^Manage sources$/ }).click();
      const waStatus = view.locator('#data-sources article').filter({ hasText: /Personal-use confirmation saved/ });
      await waStatus.waitFor();
      assert.match(await waStatus.innerText(), /Personal-use confirmation saved\. Updates are off\./);
      const terms = view.locator('#settings details.source-attribution');
      await terms.locator('summary').click();
      await terms.getByText('Copyright 2025 FuelWatch. All Rights Reserved.', { exact: true }).waitFor();
      results.at(-1).reviewAndAttribution = 'confirmed';
      assert.deepEqual(external, []);
      await context.close();
    }
    fs.writeFileSync(path.join(output, 'wa-browser.json'), JSON.stringify(results, null, 2) + '\n');
  } finally {
    await browser.close();
  }
}

run().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
