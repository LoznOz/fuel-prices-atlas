/* Optional review controls outside the shipped integration. No runtime overhead. */
function installJourneyPicker(config){
 const ready=()=>{
  if(!window.panel?.ready)return setTimeout(ready,30);
  const bar=document.createElement('div');bar.id='journey-review';bar.style.cssText='display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:6px';
  const label=document.createElement('label');label.textContent='Review journey ';const select=document.createElement('select');select.setAttribute('aria-label','Review journey');label.append(select);bar.append(label);
  const scenarios=new Map();
  const add=(id,label,run)=>{scenarios.set(id,{label,run});const option=document.createElement('option');option.value=id;option.textContent=label;select.append(option);};
  for(const [id,label]of [['home','Overview'],['find','Find fuel'],['locations','Locations'],['stats','Stats'],['settings','Settings']])add('screen.'+id,label,()=>panel.showSection(id));
  for(const category of panel.pages.settings.querySelectorAll('.settings-category')){
   const text=category.querySelector('summary').textContent.trim(),id='settings.'+text.toLowerCase().replace(/[^a-z0-9]+/g,'-');
   add(id,text,()=>{panel.showSection('settings');category.open=true;});
  }
  add('onboarding.country','Add provider · country',()=>panel.openProviderSetup());
  add('onboarding.providers','Add provider · provider selection',()=>panel.openProviderSetup('provider',config.providers[0]?.countries[0]));
  add('onboarding.manage','Manage configured providers',()=>panel.openProviderSetup('manage'));
  for(const p of config.providers){
   add('onboarding.'+p.provider,p.title+' · setup guide',()=>panel.openProviderSetup('guide',{...p,country:p.countries[0]}));
   add('provider.'+p.provider,p.title+' · update management',()=>panel.openProviderOptions(p.provider));
   for(const [step,label]of [['routine_updates','Routine updates'],['provider_details','Connection & source use']])add('provider.'+p.provider+'.'+step,p.title+' · '+label,async()=>{await panel.openProviderOptions(p.provider);if(panel.placeEditor?.flow)await panel.submitPlaceStep(panel.placeEditor,{next_step_id:step});});
  }
  for(const [id,label,run]of [
   ['issues','Operational issues',()=>panel.openIssues()],
   ['test-location','Add test location',()=>panel.editTestLocation()],
   ['temporary-point','Temporary map point',()=>panel.temporaryPoint()],
   ['area-monitor','Add area monitor',()=>panel.editMonitor()],
   ['favourite','Add favourite',()=>panel.editFavourite(null,panel.rows[0])],
   ['remove-favourite','Remove favourite',()=>panel.confirmMonitorDelete('favourite_delete',{id:'synthetic-favourite',name:'Synthetic favourite'})]
  ])add('dialog.'+id,label,run);
  const help=document.createElement('button');help.textContent='Show contextual Help';bar.append(help);
  help.onclick=()=>{
   const scope=panel.placeEditor?.dialog||panel.activeSettingsCategory||panel.pages[panel.section];
   for(const details of scope.querySelectorAll('.context-help,.category-help'))details.open=true;
   for(const prose of scope.querySelectorAll('.order-help,.category-help-text,.provider-dialog-help'))prose.hidden=false;
   panel.placeEditor?.help?.setAttribute('aria-expanded','true');
  };
  const mark=document.createElement('button');mark.textContent='Mark reviewed';bar.append(mark);
  const status=document.createElement('span');status.setAttribute('role','status');bar.append(status);
  const key='fpa.review.journeys.'+config.version;let reviewed=[];
  try{reviewed=JSON.parse(localStorage.getItem(key)||'[]');if(!Array.isArray(reviewed))reviewed=[];}catch{}
  const render=()=>{for(const option of select.options)option.textContent=scenarios.get(option.value).label+(reviewed.includes(option.value)?' · reviewed':'');status.textContent=reviewed.length+' of '+scenarios.size+' marked in this browser. Owner acceptance is separate.';};
  mark.onclick=()=>{if(!reviewed.includes(select.value))reviewed.push(select.value);try{localStorage.setItem(key,JSON.stringify(reviewed));}catch{}render();};
  select.onchange=async()=>{panel.closePlaceEditor(false);panel.closeStationDetails?.(false);await scenarios.get(select.value)?.run();history.replaceState(null,'','#journey='+encodeURIComponent(select.value));render();};
  const stateLabel=document.createElement('label');stateLabel.textContent=' Synthetic state ';const state=document.createElement('select');state.setAttribute('aria-label','Synthetic provider state');stateLabel.append(state);bar.append(stateLabel);
  for(const [id,label]of [['configured','Configured / saved prices'],['operational','Operational / automatic updates'],['empty','No configured providers'],['initial','Initial acquisition pending'],['publication','Validation / publication pending'],['failure','Connection failure'],['issues','Unresolved issue']]){const option=document.createElement('option');option.value=id;option.textContent=label;state.append(option);}
  state.onchange=async()=>{
   window.reviewProviderMode=state.value==='empty'?'empty':'configured';window.reviewProviderState=state.value;window.reviewFailure=state.value==='failure';
   panel.catalog.provider_entries=state.value==='empty'?[]:config.providers.map(p=>({provider:p.provider,entry_id:p.service}));
   panel.sourceDomains=window.reviewDomains();
   window.issueFixture={issues:state.value==='issues'?[{id:'synthetic-issue',provider:'QLD',severity:'error',title:'Synthetic validation hold',cause:'Authored invalid response',impact:'No new usable prices',remedy:'Review source details',target:'provider'}]:[],preferences:{notifications:true,reminder_minutes:0}};
   panel.issueData=window.issueFixture;panel.renderIssueIndicator();panel.discardCachedSearch();await panel.search(false,{refresh:true});await select.onchange();
   if(panel.activeSettingsCategory?.querySelector('.support-centre'))[...panel.activeSettingsCategory.querySelectorAll('button')].find(b=>b.textContent==='Measure cached-data performance')?.click();
  };
  const aside=document.querySelector('aside')||document.body;aside.append(bar);
  // Native <dialog> makes outside controls inert. Keep the same review toolbar
  // in the active top layer, then restore it when that dialog closes.
  const placeToolbar=()=>{const dialog=panel.placeEditor?.dialog;const target=dialog?.open?dialog:aside;if(bar.parentElement!==target)target.prepend(bar);};
  new MutationObserver(placeToolbar).observe(panel.shadowRoot,{childList:true,subtree:true});
  const note=document.createElement('p');note.textContent='Optional interactive coverage: use the actual controls after selecting a journey. Native flow responses are synthetic; native schemas are verified separately. HA maps, credential entry, permissions, physical devices and live provider access are not reproduced. Review marks are local to this browser/build; existing feedback exports remain on the Review feedback page.';note.style.margin='6px 0';aside.append(note);
  const wanted=new URLSearchParams(location.hash.slice(1)).get('journey');if(scenarios.has(wanted)){select.value=wanted;select.onchange();}render();
 };
 ready();
}
module.exports=installJourneyPicker;
