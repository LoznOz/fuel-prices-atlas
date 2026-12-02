const assert=require('node:assert/strict');
const {playwright,profiles,origin,html,mount}=require('../fpa_dev63/test_ui.cjs');
(async()=>{
 for(const engine of ['chromium','webkit']){
  const browser=await playwright[engine].launch({headless:true});
  try{
   for(const profile of profiles){
    const context=await browser.newContext({viewport:{width:profile.width,height:profile.height}});
    await context.route('**/*',route=>route.request().url()===origin+'/fpa-fuelcheck-review'
     ?route.fulfill({contentType:'text/html',body:html}):route.abort());
    const page=await context.newPage();
    const root=await mount(page);
    await root.getByRole('button',{name:'Edit search',exact:true}).click();
    const result=await page.evaluate(()=>{
     panel.showSection('settings');
     const help=panel.pages.settings.querySelector('.context-help');
     help.open=true;
     panel.showSection('find');
     const closed=!help.open;
     panel.showSection('settings');
     panel.catalog.test_locations=[{id:'authored-test',label:'Authored location',latitude:-33,longitude:151}];
     panel.renderTestLocations();
     return {closed,closedOnReturn:!help.open,
      choose:[...panel.shadowRoot.querySelectorAll('.test-location-select option')].some(o=>o.textContent==='Choose location'),
      purple:panel.pricePeriodColours(true).tomorrow,
      buttonColour:panel.periodButtons.tomorrow.style.color};
    });
    assert(result.closed&&result.closedOnReturn&&result.choose);
    assert.equal(result.purple,'#d5b4ff');
    assert.equal(result.buttonColour,'var(--tomorrow-ink)');
    await page.evaluate(()=>panel.editTestLocation());
    const editor=root.getByRole('dialog',{name:'Add test location',exact:true});
    assert.equal(await editor.getByLabel('Latitude',{exact:true}).count(),0);
    assert.equal(await editor.getByLabel('Longitude',{exact:true}).count(),0);
    await editor.getByLabel('Name',{exact:true}).fill('Authored map location');
    await editor.getByRole('button',{name:'Move synthetic map pin'}).evaluate(button=>button.type='button');
    await editor.getByRole('button',{name:'Move synthetic map pin'}).click();
    await editor.getByRole('button',{name:'Save',exact:true}).click();
    const saved=await page.evaluate(()=>panel.readTestLocations().find(p=>p.label==='Authored map location'));
    assert(saved&&saved.latitude===-36.12&&saved.longitude===146.78);
    await page.evaluate(()=>panel.editTestLocation(panel.readTestLocations().find(p=>p.label==='Authored map location')));
    await root.getByRole('dialog',{name:'Edit test location',exact:true}).getByRole('button',{name:'Cancel',exact:true}).click();
    assert.equal(await page.evaluate(()=>panel.readTestLocations().filter(p=>p.label==='Authored map location').length),1);
    // Address/suburb lookup uses the eligible catalogue and a real production editor.
    await page.evaluate(()=>panel.editTestLocation());
    let current=root.getByRole('dialog',{name:'Add test location',exact:true});
    await current.getByLabel('Name',{exact:true}).fill('Saved address point');
    await current.getByLabel('Address, suburb or station in saved records').fill('Authored suburb');
    await current.getByRole('button',{name:'Search saved addresses',exact:true}).click();
    await current.getByRole('button',{name:'Authored suburb station',exact:true}).click();
    await current.getByRole('button',{name:'Save',exact:true}).click();
    assert.equal(await page.evaluate(()=>panel.readTestLocations().find(p=>p.label==='Saved address point').latitude),-36.12);
    // A synthetic secure-context geolocation source exercises permission callbacks,
    // accuracy/staleness checks and cancellation without requesting a device fix.
    await page.evaluate(()=>{
     Object.defineProperty(window,'isSecureContext',{configurable:true,value:true});
     Object.defineProperty(navigator,'geolocation',{configurable:true,value:{getCurrentPosition:(ok,fail)=>{window.geoOK=ok;window.geoFail=fail;}}});
     panel.editTestLocation();
    });
    current=root.getByRole('dialog',{name:'Add test location',exact:true});
    await current.getByLabel('Name',{exact:true}).fill('Device point');
    await current.getByRole('button',{name:'Use current device location',exact:true}).click();
    await page.evaluate(()=>geoFail({code:1}));
    assert.match(await current.innerText(),/denied or unavailable/);
    await page.evaluate(()=>geoOK({timestamp:Date.now()-120000,coords:{latitude:-35,longitude:149,accuracy:10}}));
    assert.match(await current.innerText(),/too old or imprecise/);
    await page.evaluate(()=>geoOK({timestamp:Date.now(),coords:{latitude:-35,longitude:149,accuracy:10}}));
    await current.getByRole('button',{name:'Save',exact:true}).click();
    assert.equal(await page.evaluate(()=>panel.readTestLocations().find(p=>p.label==='Device point').longitude),149);
    await page.evaluate(()=>{panel.editTestLocation();window.oldGeoOK=geoOK;});
    await root.getByRole('dialog').getByRole('button',{name:'Cancel',exact:true}).click();
    await page.evaluate(()=>oldGeoOK({timestamp:Date.now(),coords:{latitude:0,longitude:0,accuracy:1}}));
    assert.equal(await root.getByRole('dialog').count(),0);
    // Existing provider faults stay correlated and only affect relevant results.
    await page.evaluate(()=>{
     window.issueFixture={issues:[{id:'VIC:repeated_validation_failure',provider:'VIC',severity:'error',title:'Response validation needs review',cause:'Retained response failed validation.',impact:'VIC prices paused.',remedy:'Review retained evidence.',target:'update_management'}],preferences:{notifications:true,reminder_minutes:0}};
     panel.issuesLoadedAt=0;
    });
    await page.evaluate(()=>panel.loadIssues());
    assert.equal(await root.getByRole('button',{name:'1 unresolved FPA issues',exact:true}).count(),1);
    await page.evaluate(()=>panel.openIssues());
    assert.match(await root.getByRole('dialog',{name:'FPA issues',exact:true}).innerText(),/Retained response failed validation/);
    await root.getByRole('dialog').getByRole('button',{name:'Close',exact:true}).click();
    await page.setViewportSize({width:profile.height,height:profile.width});
    await page.evaluate(()=>panel.showSection('home'));
    await page.waitForFunction(()=>!panel.busy);
    assert.equal(await page.evaluate(()=>panel.shadowRoot.querySelector('main').scrollWidth<=panel.shadowRoot.querySelector('main').clientWidth+1),true);
    await context.close();
   }
   console.log('PASS '+engine+' recovered navigation, Help, terminology and Tomorrow settings at three widths');
  }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1});
