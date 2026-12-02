/* Read every actual Help panel without generating a screenshot matrix. */
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {playwright}=require('../fpa_dev63/test_ui.cjs');
(async()=>{
 const out=process.argv[2];fs.mkdirSync(out,{recursive:true});process.env.FPA_HELP_TEXT_ONLY='1';
 const browser=await playwright.chromium.launch({headless:true});
 try{await require('../visual_review/capture_help.cjs')(browser,out);}finally{await browser.close();}
 const report=JSON.parse(fs.readFileSync(path.join(out,'help.json'))),text=id=>report.items[id]?.text||'';
 assert(Object.keys(report.items).length>=48);assert(Object.values(report.items).every(item=>item.text));
 for(const [id,patterns]of Object.entries({
  'dialog.area-monitor':[/fuel type/,/distance radius/,/locally saved/,/does not request new prices/,/Cancel/,/Recorder/],
  'dialog.favourite':[/independently/,/station continuity/,/settings backups/,/price history/,/Recorder/],
  'dialog.remove-favourite':[/settings backups/,/price history/,/Recorder/],
  'dialog.issues':[/zero/,/acknowledgement/,/HTTP response alone/,/WA FuelWatch/,/permissions/],
  'dialog.temporary-point':[/tapping/,/dragging/,/suburb/,/GPS hardware.*not required/,/Use this location/,/Cancel/],
  'dialog.test-location':[/overlapping/,/examples/,/server and user/,/Save/,/Back/],
  'settings.api-request-limits':[/API and RSS/,/not represent/,/accounting/,/recovery/],
  'settings.appearance-display':[/orange/,/green/,/red/,/purple/,/fallback|fall back/],
  'settings.api-credentials-provider-setup':[/Add a provider/,/Manage configured providers/,/FuelWatch RSS does not/,/Never share/],
  'screen.settings':[/condition of use/,/API credentials & provider setup/],
 })){for(const pattern of patterns)assert.match(text(id),pattern,id);}
 assert.notEqual(text('provider.QLD'),text('provider.QLD.routine'));assert.notEqual(text('provider.WA.routine'),text('provider.WA.conditions'));
 assert(report.limitations.every(line=>!line.includes('no captured contextual Help')&&!line.includes('unavailable')));
 console.log(JSON.stringify({items:Object.keys(report.items).length,screenshots:0,outcome:'PASS'}));
})().catch(e=>{console.error(e);process.exitCode=1;});
