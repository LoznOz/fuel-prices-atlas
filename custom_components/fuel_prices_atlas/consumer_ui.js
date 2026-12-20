/* Consumer presentation and native HA management. No provider acquisition API. */
function fpaInstallConsumerUx(Panel){Object.assign(Panel.prototype,{
 renderPriceStatus(){
  if(!this.priceStatus)return;this.priceStatus.replaceChildren();
  const seen=new Set(),messages=[];
  for(const [code,d]of Object.entries(this.data?.domains||{})){
   let message;const label=this.catalog.provider_labels?.[code]||code;
   if(d.automatic_updates_configured===false||d.recovery?.state==='operator_disabled')message='Automatic price updates are OFF';
   else if(d.refreshing_operation)message='Getting prices…';
   else if(d.recovery?.affected_members?.length)message=this.updateExplanation(d);
   else if(d.acquisition_enabled===false&&d.automatic_updates_configured===true)message='Automatic updates need attention';
   if(message){const key=JSON.stringify([d.recovery?.source||code,message]);if(!seen.has(key)){seen.add(key);messages.push(label+': '+message);}}
  }
  if(messages.length){this.el('span',messages.join(' · '),this.priceStatus);this.button('Update details',this.priceStatus,()=>this.showSection('sources'));}
  this.priceStatus.hidden=!messages.length;
 },
 updateExplanation(d){
  const r=d.recovery;if(!r)return 'Prices are unavailable';
  if(r.state==='operator_disabled')return 'Automatic price updates are OFF';
  if(['retry_limit_reached','repeated_validation_failure','processing_review_required'].includes(r.state))return 'Automatic attempts have stopped. Please check update details.';
  if(r.next_permitted_attempt)return 'Next update check: '+this.presentation().instant(r.next_permitted_attempt);
  return 'Automatic updates need attention';
 },
 isDelayed(row){return row.freshness?.publication_delayed===true||row.interpretation==='delayed';},
 delayedIndicator(parent,row){
  const details=this.el('details','',parent);details.className='delayed-indicator';
  const summary=this.el('summary','',details);this.icon('clock',summary);this.el('span','Delayed',summary);
  this.el('p','This price was published after a delay and may have changed. Live pump price & availability are not confirmed.',details);return details;
 },
 providerExplanation(d){
  if(d.automatic_updates_configured===false||d.recovery?.state==='operator_disabled')return {label:'Updates OFF',text:'Automatic price updates are OFF. Eligible saved prices can still be shown.'};
  if(d.refreshing_operation)return {label:'Getting prices',text:'An automatic update is in progress. Saved prices remain until an accepted replacement is available.'};
  if(d.recovery?.affected_members?.length)return {label:'Waiting for prices',text:this.updateExplanation(d)};
  if(d.credential_status==='invalid'||d.fetch_status==='invalid_auth')return {label:'Access needs attention',text:'The source rejected the access details. Ask an administrator to check them.'};
  if(d.requires_review||d.hold||d.budget_blocked)return {label:'Updates need attention',text:'An automatic update is paused. View update details or ask an administrator to check the connection.'};
  if(d.compliance_status&&d.compliance_status!=='reviewed_private_use_conditions')return {label:'Source use needs review',text:'Permission to use this source needs review before prices can be shown.'};
  if(d.cache_state==='missing'||d.cache_state==='expired')return {label:'Prices unavailable',text:'No eligible saved prices are available from this source.'};
  if(!d.cache_state)return {label:'Status unavailable',text:'The update state could not be established.'};
  return {label:'Saved prices available',text:'Source information and download times are shown in the price details.'};
 },
 emptyOverviewExplanation(data){
  if(data.search_state==='partial_coverage')return 'No matching saved prices. Geographic completeness of the saved FuelWatch responses is unverified.';
  if(data.search_state==='prices_unavailable')return 'Prices for this area are not available yet. View update details for the relevant sources.';
  return 'No matching stations in the saved prices for this fuel and area. Change the location, fuel or search radius.';
 },
 buildSettings(){
  const page=this.pages.settings;this.el('h2','Settings & Help',page);
  const card=this.el('article','',page);card.className='section-card';this.el('h3','Search preferences',card);
  this.el('p','Choose the search preferences for this browser and HA user.',card);
  const fuelLabel=this.el('label','Fuel type',card),fuel=this.el('select','',fuelLabel);
  for(const p of this.catalog.products)this.option(fuel,p.code,p.label);fuel.value=this.fuel.value;
  const radiusLabel=this.el('label','Within (km) radius',card),radius=this.el('input','',radiusLabel);radius.type='number';radius.min='.001';radius.max='500';radius.step='any';radius.value=this.radius.value;
  const status=this.el('p','',card);status.setAttribute('role','status');
  this.button('Save search preferences',card,()=>{if(this.searchFallback){status.textContent='Choose a location in Find fuel before saving search preferences.';return;}const n=Number(radius.value);if(!radius.value||!Number.isFinite(n)||n<=0||n>500){status.textContent='Choose a distance greater than zero and no more than 500 km.';return;}this.fuel.value=fuel.value;this.radius.value=radius.value;this.invalidate();this.saveSearch();status.textContent=this.searchStatus.textContent||'Search preferences saved.';});
  const nav=this.el('div','',page);this.buildNavigationSettings(nav);
  const updates=this.el('article','',page);updates.className='section-card';this.el('h3','Automatic price updates',updates);this.el('p','Each source has its own update controls. Turning updates on does not remove a request limit or a waiting time.',updates);this.sectionLink('View update settings and status','sources',updates);
  const advanced=this.el('details','',page);advanced.className='section-card';this.el('summary','Advanced: diagnostics and build',advanced);this.el('p','Version '+(this.catalog.integration_version||'Unavailable'),advanced);
  if(this._hass?.user?.is_admin){this.link('FPA integration settings','/config/integrations/integration/fuel_prices_atlas',advanced);this.link('Home Assistant logs','/config/logs',advanced);}
  else this.el('p','Ask an administrator to review diagnostics or provider settings.',advanced);
  this.homeAssistantExit(page);
 },
 installContextHelp(){
  const topics={find:'Choose a location, fuel and distance. Find fuel reads saved prices; it never requests provider data. Eligible delayed prices are included and marked Delayed. Distances are straight-line distances, not driving distances.',locations:'Add, name or edit a fixed place here. Home stays fixed. Device location requires your permission and is temporary. No general address lookup or background tracking is used.',sources:'See which sources have saved prices, whether automatic updates are OFF and when another update can be checked. Open Advanced for request accounting and technical evidence.',settings:'Search and navigation preferences belong to this HA user and server in this browser. Provider update controls belong to your Home Assistant administrator.'};
  for(const [id,page]of Object.entries(this.pages)){if(page.querySelector('.context-help'))continue;const help=this.el('details','',page);help.className='context-help';this.el('summary','Help',help);this.el('p',topics[id],help);page.prepend(help);}
  if(!this.shadowRoot.querySelector('style[data-consumer-ux]'))this.el('style',`.notice:empty,.error:empty,.detail:empty{display:none}.context-help{margin:8px 0}.context-help summary{cursor:pointer;min-height:44px;display:flex;align-items:center}.delayed-indicator{font-size:.85rem}.delayed-indicator summary{color:var(--ink);display:flex;gap:5px;align-items:center;cursor:pointer;min-height:44px;font-weight:700}.delayed-indicator summary svg{width:16px;height:16px;color:#b71c1c}.delayed-indicator p{color:var(--ink);max-width:38ch}.place-editor{width:min(640px,calc(100vw - 32px));max-height:85vh;overflow:auto}.place-editor label{display:block;margin:10px 0}.place-editor input,.place-editor select{box-sizing:border-box;width:100%}.native-map{display:block;height:300px}.place-actions{display:flex;gap:8px;flex-wrap:wrap}.price-status:empty{display:none!important}@media(forced-colors:active){.delayed-indicator summary,.delayed-indicator summary svg{color:CanvasText}}`).dataset.consumerUx='true';
 },
 cancelEditorFlow(editor){
  const flow=editor.flow;editor.flow=null;
  if(flow?.flow_id&&!['create_entry','abort'].includes(flow.type)&&this._hass?.connected!==false
     &&this._hass?.user?.id===editor.user&&(this._hass?.hassUrl?.('/')||location.origin)===editor.server)
   return this._hass.callApi('DELETE',editor.endpoint+'/'+flow.flow_id).catch(()=>{});
 },
 closePlaceEditor(restore=true){
  const editor=this.placeEditor;if(!editor)return;
  if(restore&&editor.busy)return;
  if(restore&&editor.unconfirmed&&editor.dirty?.()){
   if(editor.leavePrompt)return;
   const prompt=editor.leavePrompt=this.el('section','',editor.dialog);prompt.className='unsaved-changes';prompt.setAttribute('role','group');prompt.setAttribute('aria-label','Unconfirmed changes');
   this.el('p','The saved outcome is unknown. Close and review the saved state before trying again. Unsaved input in this dialog will be lost.',prompt);
   this.button('Close and review',prompt,()=>{const trigger=editor.trigger;this.closePlaceEditor(false);if(trigger?.isConnected)trigger.focus();});
   const keep=this.button('Continue editing',prompt,()=>{prompt.remove();editor.leavePrompt=null;editor.dialog.querySelector('input,select,button')?.focus();});keep.focus();return;
  }
  if(restore&&editor.dirty?.()){
   if(editor.leavePrompt)return;
   const prompt=editor.leavePrompt=this.el('section','',editor.dialog);prompt.className='unsaved-changes';prompt.setAttribute('role','group');prompt.setAttribute('aria-label','Unsaved changes');
   this.el('p','Save your changes before leaving?',prompt);
   const continueEditing=()=>{prompt.remove();editor.leavePrompt=null;editor.dialog.querySelector('input,select,button')?.focus();};
   this.button('Save changes',prompt,()=>{continueEditing();editor.save?.();});
   this.button('Discard changes',prompt,()=>{const trigger=editor.trigger;this.closePlaceEditor(false);if(trigger?.isConnected)trigger.focus();});
   const keep=this.button('Continue editing',prompt,continueEditing);keep.focus();return;
  }
  this.placeEditor=null;editor.cancelled=true;
  editor.dialog.close();editor.dialog.remove();
  this.cancelEditorFlow(editor);
  if(restore&&editor.trigger?.isConnected)editor.trigger.focus();
 },
 async managePlace(action,point){
  if(!this._hass?.user?.is_admin||!this.catalog.location_management?.owner_entry_id)return;
  this.closePlaceEditor(false);
  const dialog=this.el('dialog','');dialog.className='navigation-dialog place-editor';
  const editor=this.placeEditor={dialog,user:this.userId,server:this.server,trigger:this.shadowRoot.activeElement,action,point,cancelled:false,flow:null,busy:false};
  dialog.addEventListener('cancel',event=>{event.preventDefault();this.closePlaceEditor();});
  const title=this.el('h2',({add:'Add place',edit:'Edit place',home:'Edit Home',rename:'Rename place',delete:'Delete place'})[action],dialog);title.id='fpa-place-editor-title';dialog.setAttribute('aria-labelledby',title.id);
  editor.body=this.el('div','',dialog);editor.message=this.el('p','',dialog);editor.message.setAttribute('role','status');
  this.button('Cancel',dialog,()=>this.closePlaceEditor());dialog.showModal();
  const owner=this.catalog.location_management.owner_entry_id;editor.owner=owner;
  try{
   if(action==='home'){
    editor.endpoint='config/config_entries/options/flow';editor.flow=await this._hass.callApi('POST',editor.endpoint,{handler:owner});
    if(!this.currentEditor(editor)){this.cancelEditorFlow(editor);return;}
    if(editor.flow.type!=='menu'||!editor.flow.menu_options.includes('home_only'))throw Error('unsupported_home_flow');
    const form=await this._hass.callApi('POST',editor.endpoint+'/'+editor.flow.flow_id,{next_step_id:'home_only'});
    if(!this.currentEditor(editor))return;
    editor.flow=form;
   }else{
    if(action!=='add'){
     const entries=await this._hass.callWS({type:'config_entries/subentries/list',entry_id:owner});
     if(!this.currentEditor(editor))return;
     const selected=entries.find(e=>e.subentry_type==='saved_location'&&e.unique_id===point?.id?.replace(/^saved:/,''));
     if(!selected)throw Error('place_removed');editor.subentry=selected.subentry_id;
    }
    if(action==='delete'||action==='rename'){this.renderPlaceMutation(editor);return;}
    editor.endpoint='config/config_entries/subentries/flow';editor.flow=await this._hass.callApi('POST',editor.endpoint,{handler:[owner,'saved_location'],...(editor.subentry?{subentry_id:editor.subentry}:{})});
    if(!this.currentEditor(editor)){this.cancelEditorFlow(editor);return;}
   }
   if(this.currentEditor(editor))this.renderPlaceFlow(editor);
  }catch{if(this.currentEditor(editor))editor.message.textContent='This place could not be opened. Your saved places are unchanged. Try again or use FPA integration settings.';}
 },
 currentEditor(editor){return this.placeEditor===editor&&!editor.cancelled&&editor.user===this.userId&&editor.server===this.server;},
 renderPlaceMutation(editor){
  const body=editor.body;body.replaceChildren();
  this.el('p',editor.action==='delete'?'Delete “'+editor.point.label+'”? Other places and Home will stay unchanged.':'Choose a name for this place.',body);
  let input;if(editor.action==='rename'){const label=this.el('label','Name',body);input=this.el('input','',label);input.value=editor.point.label;input.maxLength=120;input.required=true;}
  const save=this.button(editor.action==='delete'?'Delete place':'Save name',body,async()=>{
   if(editor.busy||!this.currentEditor(editor))return;
   if(input&&!input.value.trim()){editor.message.textContent='Place NOT saved — please enter a place name before saving.';editor.message.className='error';input.setAttribute('aria-invalid','true');input.focus();return;}
   editor.busy=true;save.disabled=true;
   try{await this._hass.callWS({type:'config_entries/subentries/'+(input?'update':'delete'),entry_id:editor.owner,subentry_id:editor.subentry,...(input?{title:input.value.trim()}: {})});if(!this.currentEditor(editor))return;this.closePlaceEditor(false);await this.refreshLocations();this.locationsStatus.textContent=input?'Place renamed.':'Place deleted.';if(this.savedPlacesManagerStatus?.isConnected)this.savedPlacesManagerStatus.textContent=this.locationsStatus.textContent;}
   catch{if(this.currentEditor(editor)){editor.unconfirmed=true;editor.message.textContent='The change could not be confirmed. Reopen Settings and refresh places before trying again.';editor.busy=false;}}
  });if(input){editor.dirty=()=>input.value.trim()!==editor.point.label.trim();editor.save=()=>save.click();}input?.focus();
 },
 async submitPlaceStep(editor,value){
  if(editor.busy||!this.currentEditor(editor))return;editor.busy=true;
  for(const b of editor.body.querySelectorAll('button'))b.disabled=true;
  try{const result=await this._hass.callApi('POST',editor.endpoint+'/'+editor.flow.flow_id,value);if(!this.currentEditor(editor))return;editor.flow=result;this.renderPlaceFlow(editor);}
  catch{if(this.currentEditor(editor)){
   editor.unconfirmed=true;if(editor.back)editor.back.disabled=true;
   editor.message.textContent=editor.action==='provider'
    ?'FPA could not verify the change. Reopen Manage updates to check the saved settings before retrying.'
    :'The change could not be confirmed. Reopen Settings and refresh places before trying again.';
  }}
  finally{editor.busy=false;}
 },
 renderPlaceFlow(editor){
  if(!this.currentEditor(editor))return;const body=editor.body,flow=editor.flow;body.replaceChildren();
  if(flow.type==='create_entry'||flow.type==='abort'&&flow.reason==='reconfigure_successful'){
   editor.flow=null;this.closePlaceEditor(false);this.refreshLocations().then(()=>{this.locationsStatus.textContent='Place saved.';if(this.savedPlacesManagerStatus?.isConnected)this.savedPlacesManagerStatus.textContent='Place saved.';});return;
  }
  if(flow.type==='abort'){editor.message.textContent='The place was not changed. Refresh places or use FPA integration settings.';return;}
  if(flow.type==='menu'){
   this.el('p','Choose where to find the place.',body);
   for(const id of flow.menu_options.filter(id=>id!=='manual')){const labels={map:'Choose on map',manual:'Enter coordinates',home:'Copy Home Assistant Home',zone:'Copy a Home Assistant zone'};this.button(labels[id]||id,body,()=>this.submitPlaceStep(editor,{next_step_id:id}));}return;
  }
  if(flow.type!=='form'){editor.message.textContent='Use FPA integration settings to continue this native flow.';return;}
  const values={},fields=flow.data_schema||[];
  if(Object.keys(flow.errors||{}).length)editor.message.textContent='Check the selected point and name, then save again.';
  else editor.message.textContent='';
  for(const field of fields)values[field.name]=field.default??field.description?.suggested_value;
  for(const field of fields){
   if(field.name==='point'||field.name==='home'){this.placePointEditor(editor,field.name,values,body);continue;}
   const holder=field.name==='emit_status'?this.el('details','',body):body;
   if(field.name==='emit_status')this.el('summary','Advanced',holder);
   const label=this.el('label',({name:'Name',zone:'Home Assistant zone',emit_status:'Create a location status entity'})[field.name]||field.name,holder);
   if(field.name==='zone'){
    const select=this.el('select','',label);this.option(select,'','Choose a Zone');
    for(const [id,state]of Object.entries(this._hass.states||{}))if(id.startsWith('zone.'))this.option(select,id,state.attributes?.friendly_name||id);
    select.value=values.zone||'';select.addEventListener('change',()=>values.zone=select.value);
   }else{const input=this.el('input','',label);input.name=field.name;input.type=field.name==='emit_status'?'checkbox':'text';input.required=field.required===true;if(input.type==='checkbox'){input.checked=values[field.name]===true;input.addEventListener('change',()=>values[field.name]=input.checked);}else{input.value=values[field.name]||'';input.maxLength=120;input.addEventListener('input',()=>{values[field.name]=input.value;if(input.value.trim()){editor.message.textContent='';input.removeAttribute('aria-invalid');}});}}
  }
  const initial=JSON.stringify(values);editor.dirty=()=>JSON.stringify(values)!==initial;
  const save=this.button('Save place',body,()=>{
   editor.message.className='error';
   if(fields.some(f=>f.name==='name')&&!String(values.name||'').trim()){
    editor.message.textContent='Place NOT saved — please enter a place name before saving.';
    const name=body.querySelector('input[name=name]');name?.setAttribute('aria-invalid','true');name?.focus();return;
   }
   for(const key of ['point','home'])if(fields.some(f=>f.name===key)){
    const p=values[key];if(!p||![p.latitude,p.longitude].every(Number.isFinite)||Math.abs(p.latitude)>90||Math.abs(p.longitude)>180){editor.message.textContent='Place NOT saved — choose valid latitude (−90 to 90) and longitude (−180 to 180).';return;}
   }
   if(fields.some(f=>f.required&&(values[f.name]===undefined||values[f.name]===''))){editor.message.textContent='Place NOT saved — complete the required fields.';return;}
   this.submitPlaceStep(editor,{...values,...('name' in values?{name:values.name.trim()}:{})});
  });
  editor.save=()=>save.click();
  body.querySelector('input,select,button')?.focus();
 },
 placePointEditor(editor,key,values,parent){
  let point=values[key],draft={...point};const preview=this.el('p',point?'Selected point ready.':'Choose a point before saving.',parent);preview.setAttribute('role','status');
  const setPoint=p=>{if(!this.currentEditor(editor))return;if(!p||![p.latitude,p.longitude].every(Number.isFinite)||Math.abs(p.latitude)>90||Math.abs(p.longitude)>180){delete values[key];preview.textContent='Choose valid coordinates before saving.';return;}draft={...p};values[key]={latitude:p.latitude,longitude:p.longitude};preview.textContent='Selected point ready.';};
  const mapBox=this.el('div','',parent);mapBox.className='temporary-map';
  const load=async()=>{
   mapBox.replaceChildren();
   try{await this.loadTemporaryMap(editor,mapBox,values[key]||{latitude:this._hass.config.latitude,longitude:this._hass.config.longitude},p=>setPoint({latitude:p[0],longitude:p[1]}));}
   catch{if(this.currentEditor(editor)){mapBox.replaceChildren();preview.textContent='The Home Assistant map could not load. Retry or select Home. Your unsaved form is preserved.';this.button('Retry map',mapBox,load);}}
  };load();
  this.button('Use Home Assistant Home',parent,()=>setPoint({latitude:this._hass.config.latitude,longitude:this._hass.config.longitude}));

 }
});}
