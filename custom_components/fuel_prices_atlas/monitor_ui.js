/* Persistent installation monitors. Interactive search remains device-local. */
const FPA_MONITOR_READ_FAILED='Saved favourites and area price monitors could not be read.';
function fpaInstallMonitorUx(Panel){
 const clear=Panel.prototype.clear,initialise=Panel.prototype.initialize,restore=Panel.prototype.restoreSearch,save=Panel.prototype.saveSearch;
 Object.assign(Panel.prototype,{
 clear(){this.monitorData=null;this.monitorReadUnavailable=false;this.statisticsPreview=null;this.statsNotices=null;this.monitorRequest=null;this.monitorBoxes=null;return clear.call(this);},
 restoreSearch(){
  // Preserve an old copied Home selection through the one-time HA Home
  // compatibility change; future explicit Home selection uses HA Home.
  const alias=this.catalog.legacy_home_preset;
  if(alias)try{const raw=localStorage.getItem(this.searchKey()),value=raw?JSON.parse(raw):null;
   if([1,2].includes(value?.version)&&value.location?.kind==='preset'&&value.location.id==='home'){
    value.location={kind:'preset',id:alias,source:'saved'};value.version=3;delete value.includeDelayedVictoria;localStorage.setItem(this.searchKey(),JSON.stringify(value));
   }
  }catch{}
  return restore.call(this);
 },
 saveSearch(){
  save.call(this);if(!this.userId||this.searchFallback||this.automaticLocalHome||this.temporaryMapOrigin&&this.origin.value==='coordinates')return;
  try{const raw=localStorage.getItem(this.searchKey());if(!raw)return;const value=JSON.parse(raw);value.version=3;delete value.includeDelayedVictoria;const text=JSON.stringify(value);localStorage.setItem(this.searchKey(),text);if(localStorage.getItem(this.searchKey())!==text)throw Error();}
  catch{this.searchStatus.textContent='Search preferences could not be saved. This selection lasts for this session only.';}
 },
 validSearchState(v){
  if(!v||![1,2,3].includes(v.version)||!['nearest','cheapest'].includes(v.rank)||!this.catalog.products.some(p=>p.code===v.fuel)||!Number.isFinite(v.radius)||v.radius<=0||v.radius>500)return false;
  const o=v.location;if(!o||typeof o!=='object')return false;
  if(o.kind==='device')return Object.keys(o).length===1;
  if(o.kind==='coordinates')return Object.keys(o).length===3&&[o.latitude,o.longitude].every(Number.isFinite)&&Math.abs(o.latitude)<=90&&Math.abs(o.longitude)<=180;
  if(o.kind==='lookup')return typeof o.place==='string'&&o.place.length>0&&o.place.length<=256;
  return o.kind==='preset'&&typeof o.id==='string'&&typeof o.source==='string';
 },
 async initialize(){
  const generation=this.navGeneration;
  await initialise.call(this);if(!this.ready||generation!==this.navGeneration)return;
  if(this._hass?.connection?.subscribeMessage){
   try{const unsubscribe=await this._hass.connection.subscribeMessage(events=>{
    if(generation!==this.navGeneration||!this.ready)return;
    if(!Array.isArray(events)||!events.some(e=>e.entry?.domain==='fuel_prices_atlas'))return;
    this.invalidate();
    clearTimeout(this.placeRefreshTimer);this.placeRefreshTimer=setTimeout(()=>this.refreshLocations({changed:true}),150);
   },{type:'config_entries/subscribe'});
   if(generation===this.navGeneration)this.placeSubscription=unsubscribe;else unsubscribe();
   }catch{/* Non-admin clients still reconverge on focus and navigation. */}
  }
  if(!this.ready||generation!==this.navGeneration)return;
  this.onAtlasFocus=()=>{if(this.ready){
   this.expireDisplayedPrices();this.refreshLocations();
   if(this.origin.value==='device')this.requestDeviceLocation(true);
   else if(this.section==='home'||this.section==='find')this.search(false,{refresh:true});
  }};
  window.addEventListener('focus',this.onAtlasFocus);this.atlasFocusCleanup=()=>window.removeEventListener('focus',this.onAtlasFocus);
  if(this.origin.value==='device')this.requestDeviceLocation(true);
 },
 buildStats(){
  const page=this.pages.stats;this.el('h2','Stats',page);
  this.statsStatus=this.el('p','',page);this.statsStatus.setAttribute('role','status');
  const section=(title,open)=>{
   const parent=this.el('details','',page);parent.className='stats-section';parent.open=open;this.el('summary',title,parent);
   return this.el('div','',parent);
  };
  this.statsFavourites=section('Favourites',true);
  this.statsFavourites.parentElement.classList.add('stats-favourites-section');
  this.statsMonitors=section('Price monitor',true);
  this.statsHistory=section('Favourite price history',false);
  this.statsPrices=section('Fuel price extremes',false);
  const storage=section('FPA storage',false);
  this.buildStorageStatistics(storage);
  this.renderUsageSection(page);
  this.statsHistory.parentElement.addEventListener('toggle',()=>{if(this.statsHistory.parentElement.open)this.renderHistory();});
  this.statsPrices.parentElement.addEventListener('toggle',()=>{if(this.statsPrices.parentElement.open&&!this.statsPrices.childElementCount)this.renderStatistics(this.statsPrices);});
  this.favouriteStatus=this.el('p','',this.favouriteSearch);this.favouriteStatus.setAttribute('role','status');
  this.favouriteResults=this.el('div','',this.favouriteSearch);
  this.monitorStatus=this.el('p','',this.favouriteSettings);this.monitorStatus.setAttribute('role','status');
  this.favouriteManagement=this.el('div','',this.favouriteSettings);
 },
 buildStorageStatistics(parent){
  this.el('p','Measure FPA data in known Home Assistant storage locations, including inactive providers. Home Assistant Recorder is separate and excluded.',parent);
  this.el('p','Housekeeping status is shown only when previously reviewed in this session. For current status, use Settings → Diagnostics & support → Storage checkpoint review.',parent);
  const help=this.el('div','',parent);help.className='category-help-toolbar';
  this.settingHelp(help,parent,'Measure storage scans the known FPA routine, legacy, managed legacy and validation directories, their nested journals and FPA-specific Home Assistant stores. It includes inactive providers.\n\n- Logical bytes are file sizes. Allocated bytes use filesystem-reported blocks and can include shared or deduplicated blocks.\n- Custom legacy directories outside these locations, hard links, symbolic links, other-device filesystems, backups, integration code, shared Home Assistant configuration, browser data and Recorder are excluded. Unknown locations cannot be counted. Same-device bind mounts, if present, may be included.\n- The scan is not an atomic snapshot. A partial result is not a total.\n\nMeasurement does not remove files or contact providers.','DIAGNOSTICS_AND_SUPPORT.md');
  if(!this._hass?.user?.is_admin){this.el('p','Ask a Home Assistant administrator to measure storage.',parent);return;}
  const status=this.el('p','No measurement yet.',parent);status.setAttribute('role','status');
  const output=this.el('div','',parent);let busy=false;
  const button=this.button('Measure storage',parent,async()=>{
   if(busy)return;busy=true;button.disabled=true;status.textContent='Measuring…';
   const user=this.userId,server=this.server;
   try{
    const response=await this._hass.callApi('POST','fuel_prices_atlas/request_safety',{operation:'storage_statistics'});
    if(!parent.isConnected||user!==this.userId||server!==this.server||!this._hass?.user?.is_admin)return;
    const data=response?.storage_statistics;if(!data||!Array.isArray(data.providers)||!data.measured_at)throw Error('measurement unavailable');
    output.replaceChildren();
    const inventory=data.inventory;
    if(!inventory||!inventory.measured_at||!Array.isArray(inventory.categories)||!['complete','partial'].includes(inventory.coverage))throw Error('inventory unavailable');
    status.textContent=(inventory.files===null?'Measurement attempted ':'Measured ')+this.presentation().instant(inventory.measured_at)+'.';
    const number=value=>Number.isSafeInteger(value)&&value>=0?new Intl.NumberFormat(this.presentation().locale).format(value):'unavailable';
    const size=value=>{
     if(!Number.isSafeInteger(value)||value<0)return 'unavailable';
     const units=['bytes','kB','MB','GB','TB'];let scaled=value,unit=0;
     while(scaled>=1000&&unit<units.length-1){scaled/=1000;unit++;}
     return unit?new Intl.NumberFormat(this.presentation().locale,{maximumFractionDigits:2}).format(scaled)+' '+units[unit]+' ('+number(value)+' bytes)':number(value)+' bytes';
    };
    this.el('p',(inventory.coverage==='partial'?'Partial measurement, not a total: ':'Complete scan of known FPA storage locations: ')+number(inventory.files)+' files; '+size(inventory.logical_bytes)+' logical; '+size(inventory.allocated_bytes)+' allocated.',output);
    this.el('p','Measurement finished '+this.presentation().instant(inventory.measured_at)+'. Files can change during measurement; this is not a snapshot. Custom legacy directories outside these locations, shared HA configuration, Recorder, backups, integration code, browser data and unknown locations are excluded.',output);
    if(inventory.coverage==='partial')this.el('p','Incomplete because: '+(inventory.issues||[]).join(', ')+'.',output);
    for(const category of inventory.categories)this.el('p',category.category+': '+number(category.files)+' files; '+size(category.logical_bytes)+' logical; '+size(category.allocated_bytes)+' allocated.',output);
    this.el('p','Loaded-provider top-level observations below overlap the inventory and should not be added to it. Scopes and measurement times may differ.',output);
    if(!data.providers.length)this.el('p','No loaded routine provider stores were sampled.',output);
    for(const row of data.providers){
     if(!['complete','partial','unavailable','not_measured'].includes(row.coverage))throw Error('invalid coverage');
     const label=row.provider==='NSW'?'NSW / ACT / TAS (shared)':row.provider;
     const review=row.last_marker_review;
     if(review&&typeof review.legacy_retirement_marker==='boolean'&&typeof review.recurring_body_marker==='boolean'&&review.reviewed_at){
      this.el('p',label+' marker review at '+this.presentation().instant(review.reviewed_at)+': recurring-body marker '+(review.recurring_body_marker?'present':'absent')+'; legacy retirement marker '+(review.legacy_retirement_marker?'present (legacy retirement held; journal compaction controlled separately)':'absent')+'. This is the last review, not a live status.',output);
     }else this.el('p',label+': housekeeping marker status unknown; review the checkpoint for current status.',output);
     if(row.coverage==='unavailable'||row.coverage==='not_measured'){this.el('p',label+': '+(row.coverage==='not_measured'?'not measured in this bounded scan':'measurement unavailable')+'.',output);continue;}
     this.el('p',label+' source-body files: '+(row.coverage==='partial'?'Partial scan; observed ':'')+number(row.files)+' files, '+size(row.logical_bytes)+' logical; '+size(row.allocated_bytes)+' allocated.',output);
     this.el('p',label+' other top-level files: '+number(row.other_files)+' files, '+size(row.other_logical_bytes)+' logical; '+size(row.other_allocated_bytes)+' allocated.',output);
    }
   }catch{if(parent.isConnected&&user===this.userId&&server===this.server){output.replaceChildren();status.textContent='Storage measurement unavailable.';}}
   finally{busy=false;if(parent.isConnected)button.disabled=false;}
  });
 },
 selectFavourites(selected){
  this.favouritesSelected=selected;
  if(!this.favouritesButton)return;
  this.favouritesButton.setAttribute('aria-pressed',String(selected));
  this.favouriteSearch.hidden=!selected;
  if(this.overviewFavouritesButton){this.overviewFavouritesButton.setAttribute('aria-pressed',String(selected));this.overviewLocation.hidden=selected;this.overviewFreshness.hidden=selected;this.overviewFavouriteResults.hidden=!selected;this.overviewResults.hidden=selected;this.overviewNotices.hidden=selected;this.overviewMore.hidden=selected;for(const [key,b]of Object.entries(this.overviewButtons))b.setAttribute('aria-pressed',String(!selected&&key===this.rank));}
  for(const node of this.searchViewNodes)node.classList.toggle('favourite-view-hidden',selected);
  for(const [key,button] of Object.entries(this.rankButtons))button.setAttribute('aria-pressed',String(!selected&&key===this.rank));
  this.updatePeriod(this.data);
  if(selected)this.refreshMonitors();
 },
 monitorMessage(text){
  for(const status of [this.statsStatus,this.favouriteStatus,this.monitorStatus,this.monitorSettingsStatus])
   if(status)status.textContent=text;
 },
 async refreshMonitors(){
  if(this.monitorRequest)return this.monitorRequest;
  const request=this.readMonitors();this.monitorRequest=request;
  try{return await request;}finally{if(this.monitorRequest===request)this.monitorRequest=null;}
 },
 async readMonitors(){
  const token=this.monitorRead=(this.monitorRead||0)+1,user=this.userId,server=this.server;
  try{
   const data=await this.api('monitors');
   if(token!==this.monitorRead||user!==this.userId||server!==this.server||!this.statsStatus?.isConnected)return;
   if(!Array.isArray(data?.favourites))throw Error('Saved favourites unavailable');
   const origin=this.searchKeyForResults();
   this.monitorReadUnavailable=false;
   if(JSON.stringify(data)!==JSON.stringify(this.monitorData)||origin!==this.monitorOrigin){this.monitorOrigin=origin;this.monitorData=data;this.renderMonitors();}
   const actions=this.statsFavourites.querySelector('.stats-favourite-actions');
   if(actions)actions.hidden=false;
   for(const status of [this.statsStatus,this.favouriteStatus,this.monitorStatus,this.monitorSettingsStatus]){
    if(status?.textContent===FPA_MONITOR_READ_FAILED)status.textContent='';
   }
  }catch{if(token===this.monitorRead){
   this.monitorReadUnavailable=true;
   const actions=this.statsFavourites.querySelector('.stats-favourite-actions');
   if(actions)actions.hidden=true;
   this.monitorMessage(FPA_MONITOR_READ_FAILED);
  }}
 },
 async reviewStationAssociations(){
  if(!this._hass?.user?.is_admin)return;
  const generation=this.navGeneration,user=this.userId,editor=this.monitorDialog('Review station associations'),dialog=editor.dialog;
  this.el('p','Favourites and historical streams are retained. Confirm only associations supported by the displayed records. No provider request is made.',dialog);
  const search=this.monitorInput(dialog,'Find current station by name or address',''),body=this.el('div','',dialog),status=this.el('p','Reading local evidence…',dialog);status.setAttribute('role','status');
  const current=()=>generation===this.navGeneration&&user===this.userId&&this.currentEditor(editor);
  const submit=async(data,key,action,target,confirm,referenceId)=>{
   if(!current())return;status.textContent='Saving association…';
   try{await this.api('identity_review',{revision:data.revision,key,action,target,confirm_location_change:confirm,...(referenceId?{reference_id:referenceId}:{})});if(current()){status.textContent='Association saved. Historical streams were retained.';await this.refreshMonitors();await load();}}
   catch(error){if(current())status.textContent=error.message==='identity_episode_requires_new_favourite'?'This favourite belongs to an ended station episode. Its history is retained. Save the new outlet as a separate favourite.':'The evidence changed or confirmation is incomplete. Refresh and review the current station and location before confirming.';}
  };
  const load=async()=>{
   try{
    const data=await this.api('identity_options',{text:search.value.trim()});if(!current())return;body.replaceChildren();
    for(const item of data.items){
     const section=this.el('section','',body);this.el('h3',item.name,section);this.el('p',item.address,section);
     this.el('p','These records need a station continuity decision.',section);
     const select=this.el('select','',this.el('label','Association decision',section));this.option(select,'','Choose a decision');
     for(const c of item.candidates)this.option(select,c.uid,c.name+' — '+c.address);
     this.option(select,'separate','Keep as a separate station / new continuity episode');
     const label=this.el('label','I confirm the same continuing outlet despite a changed location or address.',section),check=this.el('input','',label);check.type='checkbox';
     this.button('Confirm association',section,()=>{if(select.value)submit(data,item.key,select.value==='separate'?'separate':'link',select.value==='separate'?null:select.value,check.checked);});
    }
    if(data.unresolved_favourites.length){
     this.el('h3','Reconnect a saved favourite',body);
     this.el('p','Choose its current station explicitly. The existing favourite ID and historical stream will be preserved.',body);
     const favourite=this.el('select','',this.el('label','Saved favourite',body));this.option(favourite,'','Choose a favourite');
     for(const f of data.unresolved_favourites){const saved=this.monitorData?.favourites.find(v=>v.id===f.id);this.option(favourite,f.id,saved?.name||'Saved station');}
     const station=this.el('select','',this.el('label','Current station',body));this.option(station,'','Choose a current station');
     data.search_matches.forEach((c,i)=>{if(c.uid)this.option(station,String(i),c.name+' — '+c.address);});
     this.el('p','Up to 20 current records are shown. Refine the station name or address above.',body).className='detail';
     const label=this.el('label','I confirm this is the station associated with the selected favourite.',body),check=this.el('input','',label);check.type='checkbox';
     this.button('Reconnect favourite',body,()=>{const c=data.search_matches[Number(station.value)];if(check.checked&&favourite.value&&station.value!==''&&c?.uid)submit(data,c.key,'link',c.uid,false,favourite.value);});
    }
    if(data.retirement?.records.length)this.button('Retire '+data.retirement.records.length+' ended, unreferenced station records',body,async()=>{try{await this.api('identity_retire',{digest:data.retirement.digest});if(current())await load();}catch{if(current())status.textContent='The retirement plan changed. Refresh local records before retrying.';}});
    if(data.rollback_available){const label=this.el('label','I understand rollback changes association mappings and retains saved history.',body),check=this.el('input','',label);check.type='checkbox';this.button('Roll back previous identity generation',body,async()=>{if(!check.checked||!current())return;try{await this.api('identity_rollback',{revision:data.revision});if(current()){await this.refreshMonitors();await load();status.textContent='Previous identity generation restored. Favourites and history were retained.';}}catch{if(current())status.textContent='Rollback cannot safely preserve a newer saved station reference. Keep the current registry and review the affected association.';}});}
    status.textContent=data.items.length||data.unresolved_favourites.length?'Review only the affected association. Other eligible prices remain usable.':'No unresolved saved station associations.';
   }catch{if(current())status.textContent='The local identity registry could not be read. Saved favourites and history remain retained. Check FPA Support diagnostics.';}
  };
  this.button('Search local records',dialog,load);await load();
 },
 async changeMonitor(operation,value){
  if(!this._hass?.user?.is_admin||!this.monitorData)throw Error('local_request_failed');
  const generation=this.navGeneration,revision=this.monitorData.revision;
  let data;
  try{data=await this.api(operation,{revision,value});}
  catch(error){if(generation===this.navGeneration)await this.refreshMonitors();throw error;}
  if(generation!==this.navGeneration)return false;
  this.monitorRead++;this.monitorReadUnavailable=false;this.monitorData=data;
  // A rendering problem cannot change the result of a confirmed storage write.
  try{this.renderMonitors();}catch{this.monitorMessage('Saved changes are available after reopening this page.');}
  return true;
 },
 async applyMonitorChange(operation,value,message=this.monitorSettingsStatus){
  try{return await this.changeMonitor(operation,value);}
  catch{if(message?.isConnected)message.textContent='The change could not be confirmed. Reopen Settings to review the saved configuration.';return false;}
 },
 fuelLabel(code){return this.catalog.products.find(p=>p.code===code)?.label||code;},
 addFavouriteAction(parent){
  if(!this._hass?.user?.is_admin)return;
  this.button('Add favourite',parent,()=>{
   this.selectFavourites(false);this.showSection('find');
   this.message.textContent='Open a station card and choose Add favourite.';
  });
 },
 savedPriceGrid(parent,items,id){
  const grid=this.el('div','',parent);grid.className='results';
  const notices=this.el('div','',parent);
  const initial=this.stationLayout(grid).initial;
  let shown=Math.max(initial,this.savedGridLimits.get(id)||0);
  const render=()=>{
   grid.replaceChildren();notices.replaceChildren();
   const rows=[];
   for(const {row,label,status} of items.slice(0,shown)){
    const entry=this.el('div','',grid);entry.className='station-grid-entry';
    if(label)this.el('p',label,entry).className='station-grid-label';
    if(row&&this.isDisplayEligible(row)){this.compactCard(entry,row);rows.push(row);}
    else this.el('p',status==='fuel_reported_unavailable'?'Fuel reported unavailable':status==='station_association_needs_review'?'Station association needs review. Your favourite and saved history are retained.':'No eligible saved price',entry).className='detail';
   }
   if(!id.startsWith('stats-')&&!id.startsWith('monitor-'))this.collectionNotices(notices,rows,id);more.hidden=shown>=items.length;
  };
  const more=this.button('More stations',parent,()=>{
   shown+=this.stationLayout(grid).more;this.savedGridLimits.set(id,shown);render();
  });
  render();
 },
 renderFavouriteCards(parent,id){
  const data=this.monitorData;parent.replaceChildren();
  if(!data.favourites.length)this.el('p','No favourites yet. Add a station and fuel from station details.',parent);
  this.savedPriceGrid(parent,data.favourites.map(item=>({
   row:this.favouriteDistance(data.values.favourites?.[item.id]?.current),label:(data.values.favourites?.[item.id]?.current&&this.isDisplayEligible(data.values.favourites[item.id].current)?'':item.name+' · ')+this.fuelLabel(item.identity[4]),
   status:data.values.favourites?.[item.id]?.status
  })),id);
  const actions=id==='stats-favourite'?this.el('div','',parent):parent;
  if(id==='stats-favourite'){
   actions.className='stats-favourite-actions';actions.hidden=this.monitorReadUnavailable;
  }
  if(data.favourites.length<data.max_favourites)this.addFavouriteAction(actions);
  if(id==='stats-favourite'&&data.favourites.length)this.button('Manage favourites',actions,()=>{this.showSection('settings');this.editLocations.open=true;this.favouriteSettings.open=true;});
 },
 renderMonitors(){
  this.locationFavourites=null;this.favouriteLocationsRead=(this.favouriteLocationsRead||0)+1;this.favouriteLocationsRequest=null;
  const data=this.monitorData;if(!data||!this.statsPrices?.isConnected)return;
  const admin=this._hass?.user?.is_admin===true;
  for(const parent of [this.monitorSettingsList,this.statsMonitors,this.favouriteManagement])parent.replaceChildren();
  this.renderFavouriteCards(this.favouriteResults,'find-favourite');
  this.renderFavouriteCards(this.overviewFavouriteResults,'overview-favourite');
  this.renderFavouriteCards(this.statsFavourites,'stats-favourite');
  if(admin)this.button('Add area price monitor',this.monitorSettingsList,()=>this.editMonitor());
  for(const item of data.monitors){
   const origin=this.catalog.presets.find(p=>p.id===item.origin)?.label||'Location unavailable';
   const radius=new Intl.NumberFormat(this.presentation().locale).format(item.radius);
   const card=this.el('article','',this.statsMonitors);card.className='monitor-group';
   const heading=this.el('h4',origin+' · '+this.fuelLabel(item.fuel)+' · ',card);
   this.el('span',this.distance(radius,3,0),heading).className='distance-colour';
   const value=data.values.monitors?.[item.id];
   this.savedPriceGrid(card,[{row:value?.cheapest,label:'Cheapest'},{row:value?.nearest,label:'Nearest'}],'monitor-'+item.id);

   const manage=this.el('div','',this.monitorSettingsList);manage.className='location-management-row';
   const text=this.el('div','',manage);this.el('h4',item.name,text);
   const summary=this.el('p',origin+' · '+this.fuelLabel(item.fuel)+' · ',text);
   this.el('span',this.distance(radius,3,0),summary).className='distance-colour';
   if(admin){const actions=this.el('div','',manage);actions.className='place-actions';
    for(const [label,action]of [['Edit',()=>this.editMonitor(item)],['Delete',()=>this.confirmMonitorDelete('monitor_delete',item)]]){
     const control=this.button(label,actions,action);control.setAttribute('aria-label',label+' monitor '+item.name);
    }}
  }
  if(!data.monitors.length)this.el('p','No area price monitors configured.',this.statsMonitors);
  const heading=this.el('div','',this.favouriteManagement);heading.className='fpa-toolbar';
  this.el('h3','Favourites',heading);this.el('span',data.favourites.length+' of '+data.max_favourites,heading);
  if(data.favourites.length<data.max_favourites)this.addFavouriteAction(heading);
  if(data.identity_registry?.actionable_issues){this.el('p',data.identity_registry.message||'Station association needs review. Saved history is retained.',this.favouriteManagement).setAttribute('role','status');}
  if(admin)this.button('Review station associations',this.favouriteManagement,()=>this.reviewStationAssociations());
  for(const item of data.favourites){
   const manage=this.el('div','',this.favouriteManagement);manage.className='favourite-setting-row location-management-row';
   const text=this.el('div','',manage);this.el('h4',item.name+' · '+this.fuelLabel(item.identity[4]),text);
   this.el('span',item.retention_days+'-day history',text);
   if(admin){const actions=this.el('div','',manage);actions.className='place-actions';
    for(const [label,action]of [['Edit',()=>this.editFavourite(item)],['Delete',()=>this.confirmMonitorDelete('favourite_delete',item)]]){
     const control=this.button(label,actions,action);control.setAttribute('aria-label',label+' favourite '+item.name);
    }}
  }
  this.renderStatisticsSettings();
  this.renderStatsNotices();
  if(this.section==='locations')this.buildLocations();
  const fingerprint=JSON.stringify([data.revision,Object.entries(data.values.favourites||{}).map(([id,v])=>[id,v.current?.acquired_utc,v.history_revision,v.status])]);
  if(fingerprint!==this.historyFingerprint){
   this.historyFingerprint=fingerprint;this.historyData=null;this.monitorHistoryRead=(this.monitorHistoryRead||0)+1;
   this.statsHistory.replaceChildren();this.el('p','Preparing observed history.',this.statsHistory);
   clearTimeout(this.historyPrepareTimer);this.historyPrepareTimer=setTimeout(()=>this.prepareHistory(),0);
   this.statsPrices.replaceChildren();if(this.statsPrices.parentElement.open)this.renderStatistics(this.statsPrices);
  }
 },
 renderStatsNotices(){
  const data=this.monitorData;if(!data)return;
  const groups=[...Object.values(data.values.statistics?.temporal_groups||{}),...Object.values(this.statisticsPreview?.temporal_groups||{})];
  const rows=[...Object.values(data.values.favourites||{}).map(v=>v.current),...Object.values(data.values.monitors||{}).flatMap(v=>[v.cheapest,v.nearest]),...groups.flatMap(v=>[v.lowest,v.highest])].filter(r=>r&&this.isDisplayEligible(r));
  if(!this.statsNotices?.isConnected)this.statsNotices=this.el('div','',this.pages.stats);
  this.statsNotices.replaceChildren();this.collectionNotices(this.statsNotices,rows,'stats-all');
 },
 favouriteDistance(row){
  if(!row)return null;
  let point;
  try{
   const origin=this.context().origin;
   if(Number.isFinite(origin.latitude)&&Number.isFinite(origin.longitude))point=origin;
   else if(origin.preset==='home')point=this.catalog.location_management?.fixed_home;
   else if(this.appliedKey===this.searchKeyForResults())point=this.data?.origin_point;
  }catch{}
  // Device fixes and temporary map selections are never persisted by this read.
  const destination=row.directions;
  let distance=null;
  if(point&&destination&&[point.latitude,point.longitude,destination.latitude,destination.longitude].every(Number.isFinite)){
   const rad=x=>x*Math.PI/180,dlat=rad(destination.latitude-point.latitude),dlon=rad(destination.longitude-point.longitude);
   const a=Math.sin(dlat/2)**2+Math.cos(rad(point.latitude))*Math.cos(rad(destination.latitude))*Math.sin(dlon/2)**2;
   distance=6371.0088*2*Math.atan2(Math.sqrt(a),Math.sqrt(Math.max(0,1-a)));
  }
  return {...row,distance_km:distance};
 },
 async prepareHistory(){
  const token=++this.monitorHistoryRead,fingerprint=this.historyFingerprint,generation=this.navGeneration;
  try{
   const data=await this.api('monitor_history');
   if(token!==this.monitorHistoryRead||fingerprint!==this.historyFingerprint||generation!==this.navGeneration||!this.ready)return;
   if(data.revision!==this.monitorData.revision)return;
   this.historyData=data;
   if(this.statsHistory.parentElement.open)this.renderHistory();
  }catch{if(token===this.monitorHistoryRead&&this.statsHistory?.isConnected){this.statsHistory.replaceChildren();this.el('p','Observed history could not load.',this.statsHistory);this.button('Retry history',this.statsHistory,()=>this.prepareHistory());}}
 },
 renderHistory(){
  const data=this.historyData;if(!data)return;
  const parent=this.statsHistory;parent.replaceChildren();
  const choices=this.el('div','',parent);choices.className='history-choices';
  const graph=this.el('div','',parent);graph.className='history-graph';const selected=new Set();
  for(const [index,item] of data.favourites.entries()){
   const check=this.el('input','',this.el('label',item.name+' · '+this.fuelLabel(item.identity[4]),choices));check.type='checkbox';check.checked=true;selected.add(item.id);
   check.parentElement.style.borderInlineStart='5px solid '+['#007cbe','#be4a00','#058261','#9660b4','#aa2472'][index%5];
   check.addEventListener('change',()=>{if(check.checked)selected.add(item.id);else selected.delete(item.id);this.drawHistory(graph,selected);});
  }
  this.drawHistory(graph,selected);
 },
 renderStatisticsSettings(){
  const parent=this.statisticsSettings;if(!parent)return;parent.replaceChildren();
  this.renderStatistics(parent,true);
 },
 monitorDialog(title,category){
  this.closePlaceEditor(false);const dialog=this.el('dialog','');dialog.className='place-editor navigation-dialog';const editor=this.placeEditor={dialog,user:this.userId,server:this.server,cancelled:false,trigger:this.shadowRoot.activeElement};
  const heading=this.el('h2',title,dialog);heading.id='fpa-monitor-title';dialog.setAttribute('aria-labelledby',heading.id);
  const toolbar=this.el('div','',dialog);toolbar.className='category-help-toolbar';
  const favourite=category==='favourite'||(!category&&/favourite/i.test(title));
  this.settingHelp(toolbar,dialog,favourite?
   '- A saved Favourite retains the selected station and fuel type independently of your active search. Name and history-retention changes apply when saved.\n- Persistent station continuity preserves associations through accepted metadata changes.\n- Removing a Favourite deletes its active FPA observations and sensor. Home Assistant Recorder data remains under HA control. FPA settings backups do not contain or retain recorded station price history. Cancel keeps the Favourite and its observations.':
   '- An area monitor uses Home or a saved place, a fuel type and a radius greater than zero and no more than 500 km.\n- Cheapest ranks price first and Nearest ranks distance first. Results come from eligible locally saved data; evaluating a monitor does not request new prices from providers.\n- Save applies the configuration. Cancel keeps the previous settings. Removing a monitor removes its active sensors. Home Assistant Recorder data remains under HA control.');
  this.button('Cancel',dialog,()=>this.closePlaceEditor());
  dialog.addEventListener('cancel',e=>{e.preventDefault();this.closePlaceEditor();});
  dialog.showModal();return editor;
 },
 monitorInput(parent,label,value,type='text'){
  const holder=this.el('label',label,parent),input=this.el('input','',holder);input.type=type;input.value=String(value??'');if(type==='text')input.maxLength=120;return input;
 },
 editMonitor(item){
  const editor=this.monitorDialog(item?'Edit area price monitor':'Add area price monitor'),dialog=editor.dialog;
  const name=this.monitorInput(dialog,'Name',item?.name||''),origin=this.el('select','',this.el('label','Location',dialog));
  for(const point of this.catalog.presets.filter(p=>p.id==='home'||p.kind==='saved'))this.option(origin,point.id,point.label);origin.value=item?.origin||'home';
  const fuel=this.el('select','',this.el('label','Fuel',dialog));for(const product of this.catalog.products)this.option(fuel,product.code,product.label);fuel.value=item?.fuel||this.fuel.value;
  const radius=this.monitorInput(dialog,'Radius (km)',item?.radius||this.radius.value,'number');radius.min='0';radius.max='500';radius.step='any';
  const snapshot=()=>JSON.stringify([name.value,origin.value,fuel.value,radius.value]);const initial=snapshot();
  editor.dirty=()=>snapshot()!==initial;
  const message=this.el('p','',dialog);message.setAttribute('role','status');
  const save=this.button('Save monitor',dialog,async()=>{if(editor.busy)return;if(!name.value.trim()){message.textContent='Enter a name.';return;}if(!radius.value||!Number.isFinite(Number(radius.value))||Number(radius.value)<=0||Number(radius.value)>500){message.textContent='Enter a radius greater than zero and no more than 500 km.';return;}
   const value={name:name.value.trim(),origin:origin.value,fuel:fuel.value,radius:Number(radius.value),...(item?{id:item.id}:{})};
   editor.busy=true;save.disabled=true;for(const input of [name,origin,fuel,radius])input.disabled=true;
   try{if(await this.applyMonitorChange('monitor_save',value,message)&&this.currentEditor(editor)){const trigger=editor.trigger;this.closePlaceEditor(false);if(trigger?.isConnected)trigger.focus();}}
   finally{if(this.currentEditor(editor)){editor.busy=false;save.disabled=false;for(const input of [name,origin,fuel,radius])input.disabled=false;}}
  });editor.save=()=>save.click();name.focus();
 },
 async saveFavourite(row){
  this.editFavourite(null,row);
  if(!this.monitorData)await this.refreshMonitors();
 },
 editFavourite(item,row){
  const editor=this.monitorDialog(item?'Edit favourite':'Add favourite'),dialog=editor.dialog;
  const name=this.monitorInput(dialog,'Name',item?.name||row?.station_name||''),retention=this.el('select','',this.el('label','History retention',dialog));
  for(const days of [28,90])this.option(retention,String(days),days+' days');retention.value=String(item?.retention_days||28);
  const identity=item?.identity||row?.consumer_identity||['provider','source_domain','station_code','native_fuel','canonical_fuel'].map(k=>row[k]);
  const snapshot=()=>JSON.stringify([name.value,retention.value]);let initial=snapshot(),completed=false;
  editor.dirty=()=>snapshot()!==initial;
  this.el('p',this.fuelLabel(identity[4]),dialog);
  const message=this.el('p','',dialog);message.setAttribute('role','status');
  const save=this.button('Save favourite',dialog,async()=>{
   if(editor.busy)return;editor.busy=true;save.disabled=true;name.disabled=true;retention.disabled=true;message.textContent='Saving favourite…';
   const value={name:name.value.trim(),identity,retention_days:Number(retention.value),...(item?{id:item.id}:{})};
   try{
    if(await this.changeMonitor('favourite_save',value)&&this.currentEditor(editor)){
     message.textContent='Favourite saved.';
     initial=snapshot();completed=true;
     this.monitorMessage('Favourite saved.');
     if(this.message)this.message.textContent='Favourite saved. Open Favourites to view it.';
     save.hidden=true;
    }
   }catch(error){
    if(this.currentEditor(editor))message.textContent={
     favourite_duplicate:'Already in Favourites.',
     favourite_limit:'Maximum of '+this.monitorData?.max_favourites+' Favourites reached.',
    }[error.message]||'Save failed. Review the name, eligible price and saved configuration before retrying.';
   }finally{if(this.currentEditor(editor)){editor.busy=false;save.disabled=false;name.disabled=completed;retention.disabled=completed;}}
  });
  editor.save=()=>save.click();name.focus();
 },
 confirmMonitorDelete(operation,item){
  const editor=this.monitorDialog('Remove '+item.name+'?',operation==='favourite_delete'?'favourite':'monitor'),dialog=editor.dialog;
  this.el('p',operation==='favourite_delete'?'Confirm removal of this Favourite, its active FPA observations and price sensor. Home Assistant Recorder history is preserved. Cancel keeps the Favourite and observations.':'Removing this Area Price monitor removes its Cheapest and Nearest sensors. Recorder history is preserved.',dialog);
  const message=this.el('p','',dialog);message.setAttribute('role','status');
  const remove=this.button('Remove',dialog,async()=>{
   if(editor.busy)return;
   editor.busy=true;remove.disabled=true;message.textContent='Removing…';let unconfirmed=false;
   try{
    if(await this.applyMonitorChange(operation,{id:item.id},message)&&this.currentEditor(editor)){
     editor.busy=false;this.closePlaceEditor();
    }else if(this.currentEditor(editor)){
     unconfirmed=true;
     if(message.textContent==='Removing…')message.textContent='Removal could not be confirmed. Reopen Settings to review the saved configuration.';
    }
   }catch{
    unconfirmed=true;
    if(this.currentEditor(editor))message.textContent='Removal could not be confirmed. Reopen Settings to review the saved configuration.';
   }finally{if(this.currentEditor(editor)){editor.busy=false;remove.disabled=unconfirmed;}}
  });
 },
 renderStatistics(parent,configure=false){
  const data=this.monitorData;this.el('p',configure?'Create two combined HA price sensors for the selected fuel and area, using the same eligible saved observations as Stats. These may include daily prices and 24-hour delayed prices. Earlier temporal sensor IDs and their history are retained disabled; the new combined IDs start separate measurement histories.':'Lowest and highest eligible prices across current, daily and delayed observations in configured coverage. Delayed observations do not confirm the pump price now.',parent);
  const filters=this.el('div','',parent);filters.className='stats-filters';
  const fuel=this.el('select','',this.el('label','Fuel:',filters));for(const p of this.catalog.products)this.option(fuel,p.code,p.label);fuel.value=data.statistics?.fuel||this.fuel.value;
  const state=this.el('select','',this.el('label','Area:',filters));for(const code of ['AU','NSW','ACT','TAS','QLD','VIC','WA','SA','NT'])this.option(state,code,code==='AU'?'Australia · configured coverage':code);state.value=data.statistics?.jurisdiction||'AU';
  const status=this.el('p','',parent);status.setAttribute('role','status');
  const results=this.el('div','',parent);
  if(configure){
   const sensors=this.el('input','',this.el('label','Create HA statistics sensors',filters));sensors.type='checkbox';sensors.checked=data.statistics?.sensors===true;
   if(this._hass?.user?.is_admin)this.button('Save statistics selection',parent,async()=>{
    if(await this.applyMonitorChange('statistics_save',{fuel:fuel.value,jurisdiction:state.value,sensors:sensors.checked},status))status.textContent='Statistics selection saved.';
   });else sensors.disabled=true;
   return;
  }
  let revision=0;
  for(const field of [fuel,state])field.addEventListener('change',()=>{
   revision++;status.textContent='';results.replaceChildren();
   this.statisticsPreview=null;this.renderStatsNotices();
   this.el('p','Select Show prices to apply the new selection.',results);
  });
  const show=async(snapshot)=>{
   const token=++revision,selection={fuel:fuel.value,jurisdiction:state.value};
   status.textContent='Reading eligible saved prices…';
   try{
    // Refresh the existing read-only monitor snapshot, then reuse its selected
    // extrema when equivalent. A different preview still uses the cached API.
    snapshot??=await this.api('monitors');
    const existing=snapshot?.values?.statistics;
    const stats=existing?.selection?.fuel===selection.fuel&&existing.selection.jurisdiction===selection.jurisdiction?
      existing:await this.api('statistics_preview',selection);
    if(token!==revision||!results.isConnected)return;
    status.textContent='';this.renderStatisticsGroups(results,stats);
   }catch{if(token===revision&&results.isConnected)status.textContent='Saved statistics could not be read.';}
  };
  results.className='extrema-results';
  this.button('Show prices',parent,()=>show()).className='extrema-show-prices';
  if(['AU','WA'].includes(state.value)&&data.preview_only_providers?.includes('WA')){
   this.el('p','Reading eligible saved prices…',results);
   void show(data);
  }else if(data.values.statistics)this.renderStatisticsGroups(results,data.values.statistics);
  else this.el('p','Choose a fuel and area, then select Show prices.',results);
 },
 renderStatisticsGroups(parent,stats){
  this.statisticsPreview=stats;this.renderStatsNotices();
  parent.replaceChildren();
  this.el('p',this.fuelLabel(stats.selection.fuel)+' · '+stats.selection.jurisdiction+' · '+(stats.jurisdictions.join(', ')||'No represented jurisdictions'),parent);
  if(stats.partial_sources?.includes('WA'))this.el('p',stats.scope,parent).className='detail';
  if(!Object.keys(stats.temporal_groups).length)this.el('p','No eligible saved prices for this selection.',parent);
  this.el('p','Most current available prices, including any published with a 24-hour delay. Keep that delay in mind when comparing prices.',parent).className='detail';
  const cached=stats.combined&&(!stats.combined_until||Date.parse(stats.combined_until)>Date.now());
  const groups=cached?[stats.combined]:Object.values(stats.temporal_groups);
  const eligible=role=>groups.map(group=>group[role]).filter(row=>row?.price_basis==='AUD/L'&&this.isDisplayEligible(row)&&typeof row.price_exact==='string'&&/^\d+(?:\.\d+)?$/.test(row.price_exact));
  const comparePrice=(a,b)=>{
   const [left,lf='']=a.price_exact.split('.'),[right,rf='']=b.price_exact.split('.');
   const x=BigInt(left),y=BigInt(right),width=Math.max(lf.length,rf.length);
   if(x!==y)return x<y?-1:1;
   const l=lf.padEnd(width,'0'),r=rf.padEnd(width,'0');
   return l===r?0:l<r?-1:1;
  };
  const lows=eligible('lowest').sort(comparePrice);
  const highs=eligible('highest').sort((a,b)=>comparePrice(b,a));
  if(lows.length||highs.length)this.savedPriceGrid(parent,[{row:lows[0],label:'Lowest'},{row:highs[0],label:'Highest'}],'stats-combined');

 },
 drawHistory(parent,selected){
  parent.replaceChildren();const display=this.presentation();
  const data=this.historyData||this.monitorData,favourites=data.favourites.filter(f=>selected.has(f.id));
  const series=favourites.map(f=>({name:f.name+' · '+this.fuelLabel(f.identity[4]),points:data.values.favourites?.[f.id]?.points||[]}));
  for(const alias of data.favourite_history_aliases||[]){
   const primary=favourites.find(f=>f.id===alias.primary);
   if(primary)series.push({name:alias.name+' · '+this.fuelLabel(primary.identity[4])+' (earlier record)',points:alias.points});
  }
  for(const item of series)item.points=item.points.slice(-256);
  const points=series.flatMap(s=>s.points.filter(p=>p.price!==null));if(!points.length){this.el('p','No observed price changes available to graph.',parent);return;}
  const ns='http://www.w3.org/2000/svg';
  const node=(tag,attrs,parent)=>{
   const child=document.createElementNS(ns,tag);for(const [key,value] of Object.entries(attrs))child.setAttribute(key,value);
   parent.append(child);return child;
  };
  const svg=node('svg',{viewBox:'0 0 720 285',role:'img','aria-label':'Favourite prices in AUD per litre. Observed dots are connected between recorded gaps.'},parent);
  const times=series.flatMap(s=>s.points.map(p=>Date.parse(p.at))),prices=points.map(p=>Number(p.price));
  const low=Math.min(...prices),high=Math.max(...prices),first=Math.min(...times),last=Math.max(...times);
  const x=t=>100+(last===first?.5:(Date.parse(t)-first)/(last-first))*578;
  const y=p=>220-(high===low?.5:(Number(p)-low)/(high-low))*190;
  node('path',{d:'M100 20 V230 H682',stroke:'currentColor',fill:'none'},svg);
  for(const price of new Set([low,(low+high)/2,high])){
   node('path',{d:`M100 ${y(price)} H682`,stroke:'#888',opacity:'.18',class:'history-grid'},svg);
   node('text',{x:94,y:y(price)+4,'text-anchor':'end',fill:'currentColor'},svg).textContent=display.number(price,3);}
  node('text',{x:14,y:130,transform:'rotate(-90 14 130)','text-anchor':'middle',fill:'currentColor'},svg).textContent='Price (AUD/L)';
  const tickCount=parent.clientWidth<500?2:3;
  for(let i=0;i<tickCount;i++){
   const instant=first+(last-first)*i/(tickCount-1),px=100+578*i/(tickCount-1);
   node('path',{d:`M${px}20 V230`,stroke:'currentColor',opacity:'.15'},svg);
   const label=node('text',{x:px,y:250,'text-anchor':i===0?'start':i===tickCount-1?'end':'middle',fill:'currentColor'},svg);
   const zone=display.time_zone,year=new Intl.DateTimeFormat(display.locale,{timeZone:zone,year:'numeric'});
   const crossesYear=year.format(new Date(first))!==year.format(new Date(last));
   label.textContent=new Intl.DateTimeFormat(display.locale,{timeZone:zone,day:'numeric',month:'short',...(crossesYear?{year:'numeric'}:{})}).format(new Date(instant));
  }
  const details=this.el('details','',parent);details.className='history-details';this.el('summary','Details',details);
  this.el('p','History window: '+[...new Set(favourites.map(f=>f.retention_days))].join(' / ')+' days. Only recorded observations are shown.',details).className='detail';
  const tooltipBox=this.el('p','Select an observation to read its recorded price and time.',details);tooltipBox.className='history-tooltip';tooltipBox.setAttribute('role','status');
  const observation=this.el('select','',this.el('label','Observation details',details));observation.setAttribute('aria-label','Observation details');this.option(observation,'','Choose an observation');
  observation.addEventListener('change',()=>{if(observation.value)tooltipBox.textContent=observation.value;});
  const colours=['#007cbe','#be4a00','#058261','#9660b4','#aa2472'];
  series.forEach((s,i)=>{
   const colour=colours[i%colours.length];
   if(s.points.some(p=>p.temporal_class==='delayed_24h'))this.delayedIndicator(details,{freshness:{publication_delayed:true},temporal:{publication_delay_hours:24}});
   let previous=null,path='';
   for(const p of s.points){
    if(p.price===null){previous=null;continue;}
    path+=(previous?' L':' M')+x(p.at)+','+y(p.price);
    previous=true;
   }
   if(path)node('path',{d:path,stroke:colour,'stroke-width':2,fill:'none',class:'history-series'},svg);
   for(const p of s.points){
    const px=x(p.at);
    const mark=p.price===null
     ?node('path',{d:`M${px-4},220 l8,8 m-8,0 l8,-8`,stroke:colour,fill:'none',class:'history-gap'},svg)
     :node('circle',{cx:px,cy:y(p.price),r:4,fill:colour},svg);
    mark.setAttribute('tabindex','0');
    const tooltip=s.name+' · '+display.instant(p.at)+' · '+(p.price===null?'Recorded gap — original cause not established':p.price+' AUD/L');
    this.option(observation,tooltip,tooltip);
    mark.dataset.originalTimestamp=p.at;
    mark.setAttribute('role','button');
    const reveal=()=>{details.open=true;tooltipBox.textContent=tooltip;tooltipBox.hidden=false;};
    mark.addEventListener('click',reveal);mark.addEventListener('focus',reveal);
    mark.addEventListener('keydown',event=>{if(['Enter',' '].includes(event.key)){event.preventDefault();reveal();}});
    mark.setAttribute('aria-label',tooltip);node('title',{},mark).textContent=tooltip;
   }
  });
 }
 });
 const previousClear=Panel.prototype.clear;Panel.prototype.clear=function(){this.atlasFocusCleanup?.();this.atlasFocusCleanup=null;clearTimeout(this.placeRefreshTimer);return previousClear.call(this);};
}
