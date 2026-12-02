/* Actual panel Help, rendered with isolated synthetic HA state. */
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {profiles,origin,mount,component,tag}=require('../fpa_dev63/test_ui.cjs');
const {captureHtml,restingCapture,scenario:reviewScenario}=require('./capture_state.cjs');
const html=captureHtml(tag);
const sha=bytes=>crypto.createHash('sha256').update(bytes).digest('hex');

module.exports=async function captureHelp(browser,out){
 const items={},limitations=[];
 const textOnly=process.env.FPA_HELP_TEXT_ONLY==='1';
 const selected=process.env.FPA_HELP_ITEMS?.split(',');
 const current=fs.existsSync(path.join(component,'provider_onboarding.json'));
 fs.mkdirSync(path.join(out,'help-images'),{recursive:true});
 for(const profile of profiles){
  const context=await browser.newContext({viewport:{width:profile.width,height:profile.height},locale:'en-AU',timezoneId:'Australia/Sydney',colorScheme:'dark',deviceScaleFactor:1,serviceWorkers:'block'});
  try{
   await context.route('**/*',route=>{
    const url=new URL(route.request().url());
    if(url.origin===origin&&url.pathname==='/fpa-fuelcheck-review')return route.fulfill({contentType:'text/html; charset=utf-8',body:html});
    if(url.origin===origin&&url.pathname.endsWith('.png'))return route.fulfill({path:path.join(component,'brand/icon@2x.png')});
    return route.abort();
   });
   const page=await context.newPage();page.setDefaultTimeout(5000);
   await page.clock.setFixedTime(new Date('2026-12-01T09:07:35Z'));
   await mount(page,{scenario:reviewScenario});
   // Synthetic HA Options API responses exercise shipped dialog/Help rendering.
   // Help prose is always read from the mounted implementation, never copied here.
   const policyFile=path.join(component,'provider_compliance.json');
   const policies=fs.existsSync(policyFile)?JSON.parse(fs.readFileSync(policyFile,'utf8')).policies:{};
   if(current){
    const config=JSON.parse(require('node:child_process').execFileSync(process.env.FPA_PYTHON||'python',['-X','utf8','-B',path.join(__dirname,'../fpa_dev75/fixture.py'),component],{encoding:'utf8',maxBuffer:2000000}));
    await page.evaluate(require('../fpa_dev75/review_fixture.cjs'),config);
   }else await page.evaluate(policies=>{
    const call=hass.callApi.bind(hass);
    panel.catalog.provider_entries=['NSW','TAS','QLD','VIC','WA','NT'].map(provider=>({provider,entry_id:provider}));
    let provider;
    hass.callApi=async(method,endpoint,body)=>{
     if(!endpoint.startsWith('config/config_entries/options/flow'))return call(method,endpoint,body);
     if(method==='DELETE')return {};
     if(endpoint.endsWith('/flow')){provider=body.handler;return {type:'menu',flow_id:'help-fixture',menu_options:['routine_updates','provider_details']};}
     if(body.next_step_id==='routine_updates')return {type:'form',flow_id:'help-fixture',step_id:'routine_updates',data_schema:[
      {name:'enabled',type:'boolean',default:false},{name:'price_minutes',type:'integer',default:60},
      {name:'catalogue_hours',type:'integer',default:24},{name:'rolling_limit',type:'integer',default:32},
      {name:'resume_after_review',type:'boolean',default:false}],errors:{}};
     const policy=Object.values(policies).find(p=>p.source&&({QLD:'Queensland',VIC:'Victoria',NT:'MyFuel NT'}[provider])&&p.source.includes({QLD:'Queensland',VIC:'Victoria',NT:'MyFuel NT'}[provider]));
     return {type:'form',flow_id:'help-fixture',step_id:policy?'provider_use':'provider_details',
      data_schema:policy?[{name:'acknowledge',type:'boolean',default:false}]:[],errors:{},
      description_placeholders:policy?{provider:policy.source,conditions:policy.acknowledgement.text,licence_url:policy.licence_url}:{}};
    };
   },policies);
   const scenarios=await page.evaluate(()=>[
    ...Object.keys(panel.pages).filter(id=>id!=='sources').map(id=>({id:'screen.'+id,title:id,section:id})),
    {id:'screen.home',title:'Fuel overview',section:'home'},
    ...[...panel.pages.settings.querySelectorAll('.settings-category')].map((category,index)=>({
     id:'settings.'+category.querySelector('summary').textContent.trim().toLowerCase().replace(/[^a-z0-9]+/g,'-'),
     title:category.querySelector('summary').textContent.trim(),section:'settings',category:index})),
    {id:'dialog.issues',title:'Operational issues',action:'issues'},
    {id:'dialog.test-location',title:'Add/Edit test location',action:'test-location'},
    {id:'dialog.temporary-point',title:'Temporary map point',action:'temporary-point'},
    {id:'dialog.area-monitor',title:'Add/Edit area price monitor',action:'area-monitor'},
    {id:'dialog.favourite',title:'Add/Edit favourite',action:'favourite'},
    {id:'dialog.remove-favourite',title:'Remove favourite',action:'remove-favourite'},
    ...['NSW','TAS','QLD','VIC','WA','NT'].flatMap(provider=>[
     {id:'provider.'+provider,title:provider+' Update management',provider},
     {id:'provider.'+provider+'.routine',title:provider+' Routine updates',provider,step:'routine_updates'},
     {id:'provider.'+provider+'.conditions',title:provider+' Connection and source use',provider,step:'provider_details'}]),
    ...(panel.openProviderSetup?[
     {id:'onboarding.country',title:'Add provider country',action:'onboarding',stage:'country'},
     {id:'onboarding.providers',title:'Add provider selection',action:'onboarding',stage:'provider'},
     {id:'onboarding.manage',title:'Manage configured providers',action:'onboarding',stage:'manage'},
     ...(panel.catalog.provider_setup||[]).map(p=>({id:'onboarding.'+p.provider,title:p.title+' setup',action:'onboarding',stage:'guide',setup:p}))]:[])
   ]);
   for(const scenario of scenarios.filter(s=>!selected||selected.includes(s.id))){
    try{
     const value=await page.evaluate(async scenario=>{
      panel.closePlaceEditor(false);
      let container;
      if(scenario.provider){
       await panel.openProviderOptions(scenario.provider);
       if(scenario.step){
        if(!panel.placeEditor?.flow)throw Error('Conditional native form unavailable in this synthetic scenario');
        await panel.submitPlaceStep(panel.placeEditor,{next_step_id:scenario.step});
       }
       container=panel.placeEditor?.dialog;
       if(!container)throw Error('Provider dialog unavailable');
       const guide=container.querySelector('.provider-dialog-help');if(guide)guide.hidden=false;
      }else if(scenario.action){
       if(scenario.action==='onboarding')panel.openProviderSetup(scenario.stage,scenario.stage==='provider'?'AU':scenario.setup?{...scenario.setup,country:scenario.setup.countries[0]}:null);
       else if(scenario.action==='issues'){
        if(!panel.openIssues)throw Error('Operational issue Help is new in Dev73');
        await panel.openIssues();
       }else if(scenario.action==='test-location')panel.editTestLocation();
       else if(scenario.action==='temporary-point')panel.temporaryPoint();
       else if(scenario.action==='area-monitor')panel.editMonitor();
       else if(scenario.action==='favourite')panel.editFavourite(null,panel.rows[0]);
       else panel.confirmMonitorDelete('favourite_delete',{id:'authored-favourite',name:'Authored favourite'});
       container=panel.placeEditor?.dialog;
       if(!container)throw Error('Dialog unavailable');
       for(const help of container.querySelectorAll('.category-help'))help.open=true;
      }else{
       panel.showSection(scenario.section);
       container=scenario.section==='home'?panel.overview:panel.pages[scenario.section];
       if(scenario.category!==undefined){
        container=panel.pages.settings.querySelectorAll('.settings-category')[scenario.category];container.open=true;
       }
       for(const help of container.querySelectorAll('.context-help,.category-help'))help.open=true;
       for(const prose of container.querySelectorAll('.order-help'))prose.hidden=false;
      }
      const nodes=[...container.querySelectorAll('.order-help,.provider-dialog-help,.category-help,.category-help-text')];
      const text=nodes.map(n=>n.innerText||n.textContent).map(t=>t.trim()).filter(Boolean).join('\n\n');
      return {text:text||null,missing:!text};
     },scenario);
     const item=items[scenario.id]||(items[scenario.id]={...scenario,text:value.text,captures:{}});
     if(value.text!==item.text)limitations.push(scenario.id+' varies by viewport; inspect rendered previews.');
     if(textOnly)continue;
     const relative='help-images/'+scenario.id+'.'+profile.name+'.png';
     const capture_state=await restingCapture(page);
     const bytes=await page.screenshot({path:path.join(out,relative),fullPage:true});
     item.captures[profile.name]={path:relative,sha256:sha(bytes),capture_state};
     if(value.missing)limitations.push(scenario.id+' has no captured contextual Help.');
    }catch(error){
     items[scenario.id] ||= {...scenario,text:null,captures:{}};
     limitations.push(scenario.id+' '+profile.name+': '+error.message.split('\n')[0]);
    }
   }
  }finally{await context.close();}
 }
 limitations.push('Provider forms use synthetic HA Options API schemas to render actual shipped contextual Help. They do not establish provider-specific native schema defaults or every credential/failure/recovery variant. Physical HA and screen-reader acceptance are pending.');
 if(textOnly)limitations.push('Text-only inventory requested; no screenshots generated.');
 fs.writeFileSync(path.join(out,'help.json'),JSON.stringify({items,limitations:[...new Set(limitations)]},null,2));
};
