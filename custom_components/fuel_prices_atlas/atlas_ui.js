/* Consolidated Atlas consumer UX. All provider changes use HA's native flows. */
/* Shared portable Backup & Restore UI. User and server scope match the price panel. */
function fpaBackupServer(hass){
 return hass?.hassUrl?.('/')||location.origin;
}
function fpaBackupKeys(server,user){
 const scoped=(name,...tail)=>'fpa.'+name+'.'+JSON.stringify([server,user,...tail]);
 return {
  appearance:scoped('appearance.v1'), section_colours:scoped('sectionColours.v1'),
  navigation:scoped('navigation.v2'), search:scoped('search.v1'),
  station_change_days:scoped('station-change.v1'),
  help:page=>scoped('help.v1',page),
 };
}
function fpaReadBackupPreferences(key){
 const read=(name,fallback)=>JSON.parse(localStorage.getItem(key[name])??JSON.stringify(fallback));
 const help=Object.fromEntries(['home','find','locations','stats','settings'].map(page=>{
  const value=localStorage.getItem(key.help(page));
  if(value!==null&&value!=='true'&&value!=='false')throw Error('invalid_browser_preferences');
  return [page,value==='true'];
 }));
 const search=read('search',null);
 const origin=search?.location;
 let saved_search=null;
 if(search!==null){
  if(![1,2,3].includes(search.version)||!['preset','device','coordinates','lookup'].includes(origin?.kind)){
   throw Error('invalid_browser_preferences');
  }
  // Portable YAML deliberately excludes temporary, device and retained-station origins.
  if(origin.kind==='preset'){
   if(typeof origin.id!=='string')throw Error('invalid_browser_preferences');
   if(origin.id==='home'||/^saved:[a-f0-9]{32}$/.test(origin.id)){
    const {fuel,radius,rank}=search;
    if(typeof fuel!=='string'||!Number.isFinite(radius)||radius<=0||radius>500||!['nearest','cheapest'].includes(rank)){
     throw Error('invalid_browser_preferences');
    }
    saved_search={origin:origin.id,fuel,radius,rank};
   }
  }
 }
 return {
  navigation:read('navigation',{preferred:'google'}).preferred,
  appearance:read('appearance',{}),section_colours:read('section_colours',{}),
  station_change_days:read('station_change_days',30),help,saved_search,
 };
}
function fpaWriteBackupPreferences(key,value){
 const items=['appearance','section_colours'].map(name=>[key[name],JSON.stringify(value[name])]);
 items.push([key.navigation,JSON.stringify({preferred:value.navigation})]);
 for(const [page,open] of Object.entries(value.help))items.push([key.help(page),String(open)]);
 if(value.saved_search){
  const {origin,fuel,radius,rank}=value.saved_search;
  const location={kind:'preset',id:origin,source:origin==='home'?'home':'saved'};
  items.push([key.search,JSON.stringify({version:3,location,fuel,radius,rank})]);
 }
 if(Number.isInteger(value.station_change_days)){
  items.push([key.station_change_days,JSON.stringify(value.station_change_days)]);
 }
 const original=new Map(items.map(([name])=>[name,localStorage.getItem(name)]));
 const attempted=[];
 try{
  for(const [name,data] of items){
   if(original.get(name)===data)continue;
   attempted.push(name);
   localStorage.setItem(name,data);
   if(localStorage.getItem(name)!==data)throw Error('storage_verification_failed');
  }
 }catch(error){
  for(const name of attempted.reverse()){
   const data=original.get(name);
   try{if(data===null)localStorage.removeItem(name);else localStorage.setItem(name,data);}catch{}
  }
  throw error;
 }
}
function fpaBuildBackupRestore(section,getHass,afterRestore){
 const el=(tag,text='',parent=section)=>{
  const node=document.createElement(tag);
  node.textContent=text;
  parent.append(node);
  return node;
 };
 const button=(text,parent,listener)=>{
  const node=el('button',text,parent);
  node.type='button';
  node.addEventListener('click',listener);
  return node;
 };
  el('p','Portable YAML includes Saved places, Favourite identities and retention, Area Monitors, extrema selection, nonsecret provider scheduling and personal request safety limits, owner settings and browser preferences. It excludes credentials, activation grants, activation allowances, provider originals, journals, caches, FPA price history and Recorder data. For disaster recovery, verify these records are included in your full Home Assistant backup.',section);
  const backupArea=el('section','',section);el('h3','Backup',backupArea);
  const restoreArea=el('section','',section);el('h3','Restore',restoreArea);
  const status=el('p','',section);status.setAttribute('role','status');
  const details=el('ul','',section);details.className='restore-preview';details.hidden=true;
  const fileLabel=el('label','YAML settings file',restoreArea),file=el('input','',fileLabel);
  file.type='file';file.accept='.yaml,.yml,application/yaml,text/yaml';
  let busy=false,reviewed=null;
  const actions=el('div','',restoreArea);actions.className='backup-actions';
  const apply=button('Apply restore',actions,()=>{
   if(!reviewed||busy||!window.confirm('Apply restore? The reviewed changes can replace current FPA settings. Provider journals, accounting and recorded history are not restored from this file.'))return;
   request('apply',reviewed);
  });
  apply.disabled=true;apply.className='restore-apply';
  const cancel=button('Cancel restore',actions,()=>{
   if(busy)return;file.value='';resetPreview('Restore cancelled. No settings changed.');
  });cancel.disabled=true;
  const resetPreview=message=>{reviewed=null;apply.disabled=true;cancel.disabled=!file.files.length;details.hidden=true;details.replaceChildren();status.textContent=message;};
  file.addEventListener('change',()=>resetPreview(''));
  const request=async(operation,payload={})=>{
   if(busy)return;
   busy=true;reviewed=null;apply.disabled=true;file.disabled=true;
   status.textContent=operation==='apply'?'Applying reviewed settings…':'Reading settings…';
   details.hidden=true;details.textContent='';
   const hass=getHass(), user=hass?.user?.id, server=fpaBackupServer(hass);
   const active=()=>{const current=getHass();return section.isConnected
    &&current?.user?.is_admin===true&&current.connected!==false&&current.user.id===user
    &&current.connection===hass.connection&&fpaBackupServer(current)===server;};
   let sent=false;
   try{
    const {downloadName,...requestPayload}=payload;
    if(!active())return;
    const key=fpaBackupKeys(server,user);
    const browser=fpaReadBackupPreferences(key);
    sent=true;
    const result=await hass.callApi('POST','fuel_prices_atlas/settings_backup',{operation,browser,...requestPayload});
    if(!active())return;
    if(operation==='export'){
     const url=URL.createObjectURL(new Blob([result.yaml],{type:'application/yaml'}));
     try{const link=el('a','',section);link.href=url;link.download=downloadName;link.click();link.remove();}
     finally{URL.revokeObjectURL(url);}
     status.textContent='Settings YAML prepared.';
    }else if(operation==='preview'){
     const captions={saved_places:'Saved places',favourites:'Favourites',area_monitors:'Price monitors',provider_options:'Provider settings',extrema:'Extrema settings',owner_settings:'FPA settings',browser:'Browser preferences',settings:'Settings'};
     const describe=value=>value===null?'None':typeof value==='object'?Object.entries(value).map(([key,entry])=>`${key.replaceAll('_',' ')}: ${describe(entry)}`).join('; '):String(value);
     for(const change of result.changes){
      const heading=captions[change.category]||'Settings';
      const name=change.after?.name||change.before?.name||(['NSW','VIC','QLD','WA','NT'].includes(change.id)?change.id:'');
      const entry=el('li',`${heading}${name?' · '+name:''} · ${ {add:'Add',replace:'Replace',conflict:'Conflict'}[change.action]||change.action}`,details);
      if(change.dependency)el('p','Dependency: '+change.dependency.replaceAll('_',' '),entry);
      if(Object.hasOwn(change,'before'))el('p','Current: '+describe(change.before),entry);
      if(Object.hasOwn(change,'after'))el('p','Proposed: '+describe(change.after),entry);
     }
     details.hidden=!result.changes.length;
     if(result.can_apply&&result.changes.length){
      reviewed={yaml:payload.yaml,fingerprint:result.fingerprint};apply.disabled=false;
      status.textContent='Review the changes and confirm to apply.';
     }else status.textContent=result.can_apply?'No settings changes are needed.':'Resolve the listed conflicts or missing dependencies before restoration.';
    }else{
     try{
      if(JSON.stringify(fpaReadBackupPreferences(key))!==JSON.stringify(browser))throw Error('browser_changed');
      fpaWriteBackupPreferences(key,result.browser);
     }catch{
      status.textContent='Home Assistant settings were restored. Browser preferences could not be verified. Preview the same file again to review and retry the remaining changes.';
      return;
     }
     status.textContent='Home Assistant settings and browser preferences restored.';
     afterRestore?.(result.browser);
    }
   }catch(error){
    if(active()){
     const descriptions={malformed_yaml:'The file is not valid YAML.',unsupported_backup_version:'This backup version is unsupported.',invalid_backup_format:'This is not an FPA settings backup.',backup_too_large:'The YAML file exceeds 64 KiB.',invalid_backup_fields:'The file is incomplete or contains unsupported fields.',restore_preview_changed:'Settings or dependencies changed. Preview the file again.',restore_pending_recovery:'A staged restore is pending. Home Assistant must finish recovery before another restore.',restore_write_not_confirmed:'The restore could not confirm a settings write.'};
     status.textContent=(!sent
      ? 'Browser preferences could not be read. Check this browser’s storage and try again.'
      : descriptions[error?.body?.error]||(operation==='apply'
         ? 'The restore outcome could not be confirmed. Reconnect and preview the same file before retrying.'
         : 'Settings could not be read. Check the backup file and Home Assistant permissions.'));
    }
   }finally{busy=false;file.disabled=false;cancel.disabled=!file.files.length;}
  };
  button('Save FPA settings (YAML)',backupArea,()=>{const parts=new Intl.DateTimeFormat('en-AU',{timeZone:FpaDateTime.presentation(getHass()).zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(new Date());const p=Object.fromEntries(parts.map(part=>[part.type,part.value]));request('export',{downloadName:p.year+p.month+p.day+'_'+p.hour+p.minute+'_fpa_settings.yaml'});}).className='backup-save';
  const preview=button('Preview restore',actions,async()=>{
   const selected=file.files[0];
   if(!selected||selected.size>65536){status.textContent='Select a YAML settings file of at most 64 KiB.';return;}
   const session=getHass();
   try{const yaml=await selected.text();
    if(section.isConnected&&file.files[0]===selected&&getHass()?.user?.id===session?.user?.id
      &&getHass()?.connection===session?.connection&&fpaBackupServer(getHass())===fpaBackupServer(session)){
     await request('preview',{yaml});
    }
   }
   catch{status.textContent='The selected file could not be read.';}
  });actions.prepend(preview);
}

class FpaBackupSettingsPanel extends HTMLElement {
 constructor(){
  super();
  this.attachShadow({mode:'open'});
 }
 set hass(value){
  const previous=this._hass;
  this._hass=value;
  if(!this.shadowRoot.childElementCount||previous?.user?.id!==value?.user?.id
     ||previous?.user?.is_admin!==value?.user?.is_admin||previous?.connection!==value?.connection
     ||previous?.connected!==value?.connected||fpaBackupServer(previous)!==fpaBackupServer(value)){
   this.render();
  }
 }
 connectedCallback(){this.render();}
 render(){
  const root=this.shadowRoot;
  root.replaceChildren();
  const style=document.createElement('style');
  style.textContent=`
   :host{display:block;padding:clamp(12px,3vw,28px);color:var(--primary-text-color)}
   main{max-width:50rem;margin:auto;overflow-wrap:anywhere}
   a{color:var(--link-text-color,var(--primary-color))}
   button,input[type=file]{font:inherit;min-height:44px;max-width:100%}
   .backup-actions{margin-block:8px;display:flex;gap:8px;flex-wrap:wrap}
  `;
  const main=document.createElement('main'),back=document.createElement('a'),title=document.createElement('h1');
  back.href='/config/integrations/integration/fuel_prices_atlas';
  back.textContent='Back to FPA integration settings';
  title.textContent='Fuel Prices Atlas Backup & Restore';
  main.append(back,title);
  root.append(style,main);
  if(this._hass?.user?.is_admin!==true||this._hass.connected===false){
   const notice=document.createElement('p');
   notice.textContent='Connect to Home Assistant as an administrator to manage FPA backups.';
   main.append(notice);
   return;
  }
  fpaBuildBackupRestore(main,()=>this._hass);
 }
}
if(!customElements.get('fpa-settings-backup')){
 customElements.define('fpa-settings-backup',FpaBackupSettingsPanel);
}

function fpaInstallAtlasUx(Panel){
 const old={};for(const key of ['backSection','showSection','renderSection','saveSearch','buildSearch','stationDetails','directionsAction','renderPlaceFlow','clear','invalidate','expireDeviceFix'])old[key]=Panel.prototype[key];
 Object.assign(Panel.prototype,{
 backSection(){if(this.section==='settings'&&this.activeSettingsCategory){this.closeSettingsCategory();return;}return old.backSection.call(this);},
 closeSettingsCategory(){
  if(!this.activeSettingsCategory)return;
  const category=this.activeSettingsCategory;category.open=false;this.activeSettingsCategory=null;
  for(const node of this.pages.settings.children)node.hidden=node.classList.contains('order-help')&&!this.helpEnabled('settings');
  this.settingsReturn.hidden=true;category.querySelector('summary').focus();
 },
 showSection(id){
  if(id==='sources'){
   old.showSection.call(this,'settings');
   this.manageSources.open=true;
   return;
  }
  return old.showSection.call(this,id);
 },
 renderSection(id,...args){
  if(id!==this.section)this.closeScreenHelp();
  this.cancelCardPress();this.closeStationDetails(false);old.renderSection.call(this,id,...args);
  if(this.headerExit)this.headerExit.hidden=id!=='home';
  this.dataset.section=id==='home'?'find':id;this.applySectionColours?.();
  this.sectionName.hidden=['locations','stats','settings'].includes(id);
  if(this.ready&&(id==='home'||id==='find')){
   this.syncOverview();
   if(this.data&&this.searchKeyForResults()===this.appliedKey&&this.rank===this.appliedRank){
    this.expireDisplayedPrices();
    if(this.data)this.renderCachedSearch();
   }
   if(this.favouritesSelected)this.selectFavourites(true);
   if(!this.data&&!this.searchFallback&&!this.busy&&this.searchKeyForResults())this.search();
  }
  if(id==='locations'&&this.ready){this.refreshLocations();this.refreshFavouriteLocations();}
  if(this.ready&&(id==='stats'||id==='settings'||['home','find'].includes(id)&&this.favouritesSelected))this.refreshMonitors();
  if(id==='settings'&&this.ready&&this.manageSources.open)this.refreshSourceStatus();
 },
 clear(){
  this.selectionObserver?.disconnect();this.selectionResize?.disconnect();
  cancelAnimationFrame(this.selectionFrame||0);this.selectionFrame=null;
  this.favouriteLocationsRequest=null;this.locationFavourites=null;this.favouriteLocationsRead=(this.favouriteLocationsRead||0)+1;
  this.locationsRead=(this.locationsRead||0)+1;this.monitorRead=(this.monitorRead||0)+1;
  clearTimeout(this.placeRefreshTimer);this.atlasFocusCleanup?.();this.atlasFocusCleanup=null;
  this.placeSubscription?.();this.placeSubscription=null;this.sourceDomains=null;
  this.expandedPlace=null;this.automaticLocalHome=false;
  this.stationObserver?.disconnect();this.favouritesSelected=false;
  this.savedGridLimits=new Map();this.monitorHistoryRead=(this.monitorHistoryRead||0)+1;clearTimeout(this.historyPrepareTimer);this.historyData=null;this.historyFingerprint=null;this.activeSettingsCategory=null;this.sectionColours=null;
  this.appearance=null;this.periodGroup=null;this.periodButtons=null;this.locationsHeading=null;this.temporaryMapOrigin=false;
  this.issueBell?.remove();this.issueBell=null;this.issueData=null;this.issuesLoadedAt=0;
  this.discardCachedSearch();this.searchRequest=null;this.busy=false;
  return old.clear.call(this);
 },
 invalidate(){
  if(this.mode)this.mode.value='unified';
  this.discardCachedSearch();this.searchRequest=null;old.invalidate.call(this);
 },
 expireDeviceFix(){
  this.cancelCardPress();this.searchRequest=null;
  old.expireDeviceFix.call(this);this.appliedKey=null;this.expireDisplayedPrices();
 },
 discardCachedSearch(){
  clearTimeout(this.priceExpiryTimer);this.cancelCardPress();this.closeStationDetails(false);
  this.renderedGrids=null;
  this.data=null;this.applied=null;this.appliedKey=null;this.appliedRank=null;this.rows=[];this.revision=null;
  this.overviewData=null;this.overviewResults?.replaceChildren();this.overviewNotices?.replaceChildren();
  this.results?.replaceChildren();this.resultNotices?.replaceChildren();
  if(this.overviewMore)this.overviewMore.hidden=true;
  if(this.overviewFreshness)this.overviewFreshness.textContent='';
  if(this.periodGroup)this.periodGroup.hidden=true;
 },
 searchKeyForResults(){try{return JSON.stringify(this.context());}catch{return null;}},
 renderCachedSearch(){
  this.loadIssues?.();
  this.overviewData=this.data;
  if(this.section==='home'){
   this.results.replaceChildren();this.resultNotices.replaceChildren();this.renderedGrids?.delete(this.results);
   this.renderOverview();
  }else{
   this.overviewResults.replaceChildren();this.overviewNotices.replaceChildren();this.renderedGrids?.delete(this.overviewResults);
   this.renderResults();
  }
 },
 setSearchBusy(busy){
  this.busy=busy;this.submit.disabled=busy;
  this.results.setAttribute('aria-busy',String(busy));this.overviewResults.setAttribute('aria-busy',String(busy));
  for(const button of [this.more,this.overviewMore]){
   button.disabled=busy||this.deviceState==='stale'||this.rows.length>=(this.data?.page?.total||0);
   button.setAttribute('aria-disabled',String(button.disabled));
  }
 },
 expireDisplayedPrices(){
  clearTimeout(this.priceExpiryTimer);
  if(!this.data)return;
  this.updatePeriod(this.data);
  const now=Date.now(), retained=this.rows.filter(row=>this.isDisplayEligible(row));
  if(retained.length!==this.rows.length){
   this.closeStationDetails(false);this.cancelCardPress();
   this.rows=retained;this.revision=null;
   if(this.data)this.data={...this.data,page:undefined,search_state:undefined};
   this.renderCachedSearch();
   this.count.textContent=retained.length?'Some saved prices expired. Refresh to check eligibility.':'Saved prices expired. Refresh to check eligibility.';
   this.overviewFreshness.textContent=this.count.textContent;
  }
  const periodDeadline=Date.parse(this.data?.price_period?.available_until);
  if(periodDeadline<=now&&this.mode.value==='tomorrow'){
   const expired=this.data;
   queueMicrotask(()=>{
    if(this.data!==expired||this.mode.value!=='tomorrow'||this.busy||!this.ready)return;
    this.mode.value='unified';
    if(['home','find'].includes(this.section))this.search(false,{refresh:true});
   });
  }
  const next=Math.min(periodDeadline>now?periodDeadline:Infinity,
   ...retained.filter(row=>row.display_until).map(row=>Date.parse(row.display_until)));
  if(Number.isFinite(next))this.priceExpiryTimer=setTimeout(()=>this.expireDisplayedPrices(),Math.min(next-now,2147483647));
 },
 activeLocationLabel(){
  const id=this.origin?.value;
  if(this.searchFallback)return 'No search location selected';
  if(id==='device')return 'My current location';
  if(id==='coordinates')return this.favouriteOriginLabel||'Temporary location';
  if(id==='lookup')return this.place?this.addressMatches.selectedOptions[0]?.textContent||'Station location':'No search location selected';
  return id==='home'?'Home':this.catalog?.presets.find(p=>p.id===id)?.label||'Choose location';
 },
 searchCaption(parent){
  parent.replaceChildren();this.el('span','Search: ',parent);
  if(this.origin?.value!=='home'){const pin=this.el('span','',parent);pin.className='active-pin';pin.setAttribute('aria-label','Active non-Home location');this.icon('location',pin);}
  this.el('strong',this.activeLocationLabel(),parent).className='search-location-colour';this.el('span',' · ',parent);
  this.el('strong',this.catalog.products.find(p=>p.code===this.fuel?.value)?.label||'Fuel',parent).className='search-fuel-colour';
  this.el('span',' · ',parent);const radius=this.el('span','',parent);radius.className='search-radius-colour';
  this.el('strong',this.distance(Number(this.radius?.value),3,0),radius);
 },
 renderSearchSelection(){if(this.resultContext&&!this.searchFallback)this.searchCaption(this.resultContext);},
 useLocation(id,{point,manual=false,label=null}={}){
  this.favouriteOriginLabel=label;
  this.selectFavourites(false);
  this.temporaryMapOrigin=id==='coordinates'&&!!point&&!manual;
  const apply=id==='home'||id.startsWith('saved:')||Boolean(point);
  if(apply&&!point&&this.origin.value===id&&!this.searchFallback){
   this.automaticLocalHome=false;this.saveSearch();this.showSection('find');this.search(false,{refresh:true});return;
  }
  this.selectSearchOrigin(id);
  if(this.origin.value!==id)return;
  if(id==='coordinates'){
   this.manualCoordinates=manual;
   this.lat.value=point?.latitude??'';this.lon.value=point?.longitude??'';
  }
  if(id==='lookup'){this.address.value='';this.clearStationMatches();}
  this.origin.dispatchEvent(new Event('change'));this.saveSearch();
  this.editor.open=!apply;this.showSection('find');
  if(apply)this.search();
  else if(id==='lookup')this.address.focus();
  else if(manual)this.lat.focus();
 },
 useCurrentLocation(){this.useLocation('device');this.requestDeviceLocation(true);},
 buildSearch(parent){
  old.buildSearch.call(this,parent);
  const rank=this.rankButtons.nearest.parentElement;
  const row=this.el('div','');row.className='search-order-row';
  const choices=this.el('div','',row);choices.className='search-order';choices.setAttribute('role','group');choices.setAttribute('aria-label','Order eligible results');
  choices.append(this.rankButtons.cheapest,this.rankButtons.nearest);
  rank.before(row);this.findOrderRow=row;
  this.favouritesButton=this.button('Favourites',choices,()=>this.selectFavourites(true));
  this.favouritesButton.setAttribute('aria-pressed','false');
  this.periodGroup=this.el('div','',row);
  this.periodGroup.className='search-order period-group';
  this.periodGroup.setAttribute('role','group');
  this.periodGroup.setAttribute('aria-label','Price period');
  this.periodGroup.hidden=true;
  row.after(this.notice);
  this.periodButtons={};
  for(const [mode,label]of [['unified','Today'],['tomorrow','Tomorrow']]){
   this.periodButtons[mode]=this.button(label,this.periodGroup,()=>{
    if(this.mode.value===mode)return;
    this.mode.value=mode;
    this.updatePeriod(this.data);
    this.search();
   });
  }
  this.periodButtons.tomorrow.style.color='var(--tomorrow-ink)';
  for(const button of Object.values(this.rankButtons))button.addEventListener('click',()=>this.selectFavourites(false),true);
  this.more.textContent='More stations';
  this.searchViewNodes=[...parent.children].filter(node=>!node.contains(row))
   .concat([...row.parentElement.children].filter(node=>node!==row));
  this.favouriteSearch=this.el('section','',parent);this.favouriteSearch.hidden=true;
  rank.classList.add('search-tools');
  const shortcuts=this.el('div','',rank);shortcuts.className='location-shortcuts';
  this.useHomeButton.before(shortcuts);
  const action=this.button('Use current location',shortcuts,()=>this.useCurrentLocation());
  action.className='current-location-action';action.hidden=!this.deviceLocationOffered();
  const searchActions=this.el('div','',shortcuts);searchActions.className='search-order search-actions';
  const change=rank.querySelector('button.change-search[aria-controls]');
  this.findSearchChange=change;
  if(change)searchActions.append(change);
  searchActions.append(this.useHomeButton);
  const testLabel=this.el('label','');
  const testCaption=this.el('span','Test locations',testLabel);testCaption.id='fpa-test-location-label';
  const testLocation=this.el('select','',testLabel);
  testLocation.className='test-location-select';
  testLocation.setAttribute('aria-labelledby',testCaption.id);
  this.origin.parentElement.after(testLabel);
  testLocation.addEventListener('change',()=>{
   const point=this.readTestLocations().find(item=>item.id===testLocation.value);
   testLocation.value='';
   if(point)this.useLocation('coordinates',{point,label:point.label});
  });
  this.renderTestLocations();
 },
 syncOverview(){
  if(!this.overview)return;
  this.overviewRank=this.rank;this.searchCaption(this.overviewLocation);this.overviewContext=null;
  if(!this.searchFallback)try{this.overviewContext=this.context();}catch{}
  for(const [key,b]of Object.entries(this.overviewButtons))b.setAttribute('aria-pressed',String(!this.favouritesSelected&&key===this.rank));
  if(this.locationsHeading)this.locationsHeading.textContent='Current search location: '+this.activeLocationLabel();
 },
 saveSearch(){
  if(!(this.temporaryMapOrigin&&this.origin.value==='coordinates'))old.saveSearch.call(this);
  this.syncOverview();
 },
 overviewHeading(){return 'Fuel overview';},
 buildOverview(main){
  this.overview=this.el('section','',main);this.overview.id='overview';this.overview.setAttribute('aria-label','Fuel overview');main.insertBefore(this.overview,this.sectionNav);
  this.overviewTitle=this.el('h2','Fuel overview',this.overview);this.overviewTitle.className='overview-title';
  this.overviewLocation=this.el('p','',this.overview);this.overviewLocation.className='overview-location';
  this.overviewOrderRow=this.el('div','',this.overview);this.overviewOrderRow.className='search-order-row';
  const choices=this.el('div','',this.overviewOrderRow);choices.className='search-order overview-rank';choices.setAttribute('role','group');choices.setAttribute('aria-label','Overview station order');this.overviewButtons={};
  for(const [key,label]of [['cheapest','Cheapest'],['nearest','Nearest']])this.overviewButtons[key]=this.button(label,choices,()=>this.chooseOverviewRank(key));
  this.overviewFavouritesButton=this.button('Favourites',choices,()=>this.selectFavourites(true));this.overviewFavouritesButton.setAttribute('aria-pressed','false');
  this.button('Edit search',choices,()=>{
   this.selectFavourites(false);
   this.showSection('find');
   if(!this.editor.open)this.findSearchChange.click();
  });
  this.overviewFavouriteResults=this.el('section','',this.overview);this.overviewFavouriteResults.hidden=true;
  this.overviewFreshness=this.el('p','',this.overview);this.overviewFreshness.className='overview-freshness';this.overviewFreshness.setAttribute('role','status');
  this.overviewResults=this.el('div','',this.overview);this.overviewResults.className='overview-results';
  this.overviewNotices=this.el('div','',main);main.insertBefore(this.overviewNotices,this.backBar);this.overviewNotices.className='overview-notices';
  this.observeStationLayout(main);
  const actions=this.el('div','',this.overview);actions.className='overview-actions';
  this.overviewMore=this.button('More stations',actions,()=>this.search(true));this.overviewMore.hidden=true;
  if(this.deviceLocationOffered())this.button('Use current location',actions,()=>this.useCurrentLocation()).className='current-location-action';
  this.syncOverview();this.installHelp(this.overview,'home');
 },
 chooseOverviewRank(rank){
  this.selectFavourites(false);this.rank=rank;this.saveSearch();
  if(this.data&&this.appliedRank===rank&&this.appliedKey===this.searchKeyForResults()){
   this.expireDisplayedPrices();if(this.data)this.renderCachedSearch();return;
  }
  this.search();
 },
 findMoreOverview(){this.showSection('find');},
 searchOverview(){return this.search(false,{refresh:true});},
 stationLayout(grid=null){
  grid=grid||(this.section==='home'?this.overviewResults:this.results);
  const width=grid?.clientWidth||this.results?.clientWidth||this.overviewResults?.clientWidth||this.clientWidth;
  const phone=matchMedia('(max-width:700px)').matches;
  const style=grid?getComputedStyle(grid):null;
  const gap=parseFloat(style?.columnGap)||8;
  const minimum=parseFloat(style?.getPropertyValue('--station-min'))||(phone?154:230);
  const columns=Math.max(1,Math.floor((width+gap)/(minimum+gap)));
  return {columns,initial:columns*(phone?2:1),more:columns};
 },
 observeStationLayout(main){
  this.stationObserver=new ResizeObserver(()=>{
   if(!this.ready||this.busy||!this.data||!['home','find'].includes(this.section)||this.favouritesSelected)return;
   const {initial:expected}=this.stationLayout();
   if(this.rows.length<Math.min(expected,this.data.page?.total??0))this.search(true,{fill:expected-this.rows.length});
  });
  this.stationObserver.observe(main);
 },
 updatePeriod(data){
  const date=FpaDateTime.parse(data?.tomorrow_effective_from),period=data?.price_period;
  const tomorrow=this.mode.value==='tomorrow';
  for(const [mode,button]of Object.entries(this.periodButtons||{})){
   button.setAttribute('aria-pressed',String(mode===this.mode.value));
  }
  const deadline=FpaDateTime.parse(period?.available_until);
  const publication=FpaDateTime.parse(period?.expected_publication);
  const available=period?.state==='available'&&date&&(!deadline||deadline.getTime()>Date.now());
  this.periodGroup.hidden=!available||this.favouritesSelected;
  this.notice.classList.toggle('effective-price-notice',Boolean(tomorrow&&available));
  this.notice.textContent=data?.mode==='archive'?'Historical snapshot.':tomorrow&&date?
   (available?'Prices effective '+this.presentation().instant(data.tomorrow_effective_from)+'.':'Tomorrow’s saved prices expired. Refresh the search for Today.'):
   period?.state==='not_yet_published'&&publication?this.fuelWatchPublicationNotice(publication):
   period?.state==='no_eligible_saved_prices'?'No eligible saved prices for tomorrow in this search.':'';
 },
 fuelWatchPublicationNotice(date){
  const settings=this.presentation(),raw=date.toISOString();
  const perth=FpaDateTime.instant(raw,{...settings,time_zone:'Australia/Perth'});
  const local=FpaDateTime.instant(raw,settings);
  if(!settings.time_zone||settings.time_zone==='Australia/Perth')
   return 'Tomorrow’s WA prices are expected to be issued after '+perth+' Perth time.';
  return 'Tomorrow’s WA prices are expected to be issued after '+local+' in your time zone ('+perth+' Perth time).';
 },
 renderOverview(){
  if(!this.overview)return;
  const rows=this.rows, data=this.data;
  this.renderStationGrid(this.overviewResults,this.overviewNotices,true);
  this.overviewFreshness.textContent=rows.length?this.acquisitionSummary(data,rows):data?this.emptyOverviewExplanation(data):'';
  if(data?.mode==='tomorrow'&&data.tomorrow_effective_from)
   this.overviewFreshness.textContent+=' · Effective '+this.presentation().instant(data.tomorrow_effective_from);
  this.overviewMore.hidden=!this.catalog.paged_results||rows.length>=(data?.page?.total||0);
  this.overviewMore.disabled=this.busy||this.deviceState==='stale';
 },
 acquisitionSummary(data,rows){
  const values=rows.map(r=>r.acquired_utc);
  if(!values.length||values.some(t=>!FpaDateTime.parse(t)))return 'Saved prices · Acquisition time unavailable';
  const oldest=values.reduce((a,b)=>Date.parse(a)<Date.parse(b)?a:b),same=values.every(t=>t===oldest);
  const mixed=new Set(rows.map(r=>r.provider)).size>1;
  return 'Saved prices · '+(same&&!mixed?'Updated ':'Oldest displayed download ')+this.relativeTime(oldest);
 },
 delayedIndicator(parent,row){
  const details=this.el('details','',parent);details.className='delayed-indicator';const summary=this.el('summary','',details);
  this.icon('clock',summary);this.el('span',row.temporal?.publication_delay_hours===24?'24h delayed':'Delayed',summary);
  this.el('p','Published after a delay; the price may have changed. Live pump price & availability are not confirmed.',details);return details;
 },
 directionsAction(parent,row,icon=false){return old.directionsAction.call(this,parent,row,true,icon);},
 compactCard(parent,row,overview=false){
  const card=this.el('article','',parent);card.className=(overview?'overview-station':'result')+' compact-station';
  card.dataset.station=row.station_code;card.dataset.stationKey=this.stationKey(row);
  const jurisdiction=row.geographical_jurisdiction||row.source_state||row.provider;
  const border=this.appearance?.[jurisdiction];
  if(border)card.style.setProperty('--station-border',border);
  else if(this.appearance?.homeHighlight!==false&&jurisdiction===this.homeJurisdiction())card.classList.add('home-jurisdiction');
  const head=this.el('div','',card);head.className='atlas-card-heading';
  this.stationName('h3',row,head).className='station';
  const distance=this.distance(row.distance_km);
  if(Number.isFinite(row.distance_km)){const pin=this.el('span','',head);pin.className='station-distance';this.icon('location',pin);this.el('span',distance,pin);}
  const quote=this.el('div','',card);quote.className='atlas-quote';
  const price=this.price(row),amount=this.el('div',price.text,quote);
  if(row.price_quality){const warning=this.el('span','⚠ Unusual price',card);warning.className='price-anomaly';warning.title=row.price_quality.message;}
  amount.className='card-price';if(price.unit)this.el('small',price.unit,amount);else amount.classList.add('unavailable-price');
  let status='';
  if(this.isDelayed(row)){
   const hours=row.temporal?.publication_delay_hours;
   const delayed=this.el('span','',quote);delayed.className='card-delay is-delayed';this.icon('clock',delayed);
   this.el('span',hours>0?this.presentation().number(hours,0)+'h delayed':'Delayed',delayed);
   status=hours>0?'Published with a '+hours+'-hour delay':'Published with a delay';
  }else if(row.effective_from){
   const future=row.interpretation==='tomorrow_effective_published';
   status=future?'Tomorrow’s published price':'Current published daily price';
   if(future)this.el('span','Tomorrow',quote).className='card-delay is-tomorrow';
  }
  const action=this.el('button','',card);action.type='button';
  action.className='station-card-action';
  action.setAttribute('aria-label',['Station details for '+row.station_name,price.label,distance,status].filter(Boolean).join('. '));
  const directions=this.directionsAction(quote,row,true);
  this.bindStationCard(action,directions,row);
  return card;
 },
 cancelCardPress(suppress=true){
  if(!this.cardPress)return;
  if(suppress)this.cardPress.cancelClick();
  clearTimeout(this.cardPress.timer);this.cardPress.action.removeAttribute('data-hold');
  this.cardPress=null;
 },
 bindStationCard(action,directions,row){
  let suppressClick=false;
  for(const type of ['pointerdown','pointerup','click','dblclick'])directions.addEventListener(type,event=>event.stopPropagation());
  action.addEventListener('pointerdown',event=>{
   if(!event.isPrimary||event.button!==0){if(this.cardPress?.action===action){suppressClick=true;this.cancelCardPress();}return;}
   this.cancelCardPress();suppressClick=false;
   if(!directions.hasAttribute('href'))return;
   const press={action,id:event.pointerId,x:event.clientX,y:event.clientY,started:performance.now(),cancelClick:()=>{suppressClick=true;}};
   this.cardPress=press;
   action.setPointerCapture(event.pointerId);
   press.timer=setTimeout(()=>{if(this.cardPress===press)action.dataset.hold='ready';},500);
  });
  action.addEventListener('pointermove',event=>{
   const p=this.cardPress;
   if(p?.action===action&&p.id===event.pointerId&&Math.hypot(event.clientX-p.x,event.clientY-p.y)>10){
    suppressClick=true;this.cancelCardPress();
   }
  });
  for(const type of ['pointercancel','lostpointercapture'])action.addEventListener(type,event=>{
   if(this.cardPress?.action===action&&this.cardPress.id===event.pointerId){suppressClick=true;this.cancelCardPress();}
  });
  action.addEventListener('pointerup',event=>{
   const p=this.cardPress;if(p?.action!==action||p.id!==event.pointerId)return;
   this.cancelCardPress(false);
   if(Math.hypot(event.clientX-p.x,event.clientY-p.y)>10){suppressClick=true;return;}
   // Activate from the user's release so WebKit retains its gesture authority.
   if(performance.now()-p.started>=500){suppressClick=true;if(action.isConnected&&action.getClientRects().length)directions.click();}
  });
  action.addEventListener('contextmenu',event=>event.preventDefault());
  action.addEventListener('click',event=>{
   if(event.detail&&suppressClick){event.preventDefault();return;}
   this.openStationDetails(row,action);
  });
 },
 openStationDetails(row,trigger){
  if(!this.ready||!trigger.isConnected||!this.isDisplayEligible(row))return;
  this.closeStationDetails(false);
  const dialog=this.el('dialog','');dialog.className='navigation-dialog station-dialog';
  const headingRow=this.el('div','',dialog);headingRow.className='station-heading-row';
  const heading=this.stationName('h2',row,headingRow);heading.id='station-details-title';
  heading.tabIndex=-1;heading.setAttribute('autofocus','');
  const back=this.button('',headingRow,()=>this.closeStationDetails());
  back.className='station-back';this.decorateNavigation(back,'back','Back');
  dialog.setAttribute('aria-labelledby',heading.id);
  this.stationDialog={dialog,trigger,row};
  this.stationDetails(dialog,row);
  this.directionsAction(dialog,row);
  const existing=this.monitorData?.favourites.find(f=>this.stationKey(this.monitorData.values?.favourites?.[f.id]?.current||{})===this.stationKey(row)||[0,1,2,4].every((index,i)=>
   f.identity[index]===(row.consumer_identity||[row.provider,row.source_domain,row.station_code,row.native_fuel,row.canonical_fuel])[index]));
  if(this._hass?.user?.is_admin)this.button(existing?'Remove favourite':'Add favourite',dialog,()=>{
   this.closeStationDetails(false);
   if(existing)this.confirmMonitorDelete('favourite_delete',existing);else this.saveFavourite(row);
  });
  dialog.querySelector('.station-time')&&dialog.append(dialog.querySelector('.station-time'));
  const info=this.rowInformation(row);
  for(const notice of info.notices||[]){const p=this.el('p',notice.text,dialog);p.className='source-notice';p.dataset.notice=notice.id;}
  const advanced=this.el('details','',dialog);this.el('summary','Station source details & diagnostics',advanced);old.stationDetails.call(this,advanced,row);this.suppliedMetadata(advanced,row,'station-dialog-source');
  for(const duplicate of advanced.querySelectorAll('.source-url,.source-terms-link'))duplicate.remove();
  if(info.source_links?.length)this.sourceLinks(dialog,info.source_links);
  else if(info.licence_url&&!this.fuelWatchSource(info))this.link('Source terms',info.licence_url,dialog).className='source-terms-link';
  dialog.addEventListener('cancel',event=>{event.preventDefault();this.closeStationDetails();});
  // Keep a way back to results on touch screens with no Escape key. A drag
  // beginning inside the dialog or a click on dialog padding must not dismiss it.
  const onBackdrop=event=>{
   const bounds=dialog.getBoundingClientRect();
   return event.target===dialog&&(event.clientX<bounds.left||event.clientX>=bounds.right||
    event.clientY<bounds.top||event.clientY>=bounds.bottom);
  };
  let startedOutside=false;
  dialog.addEventListener('pointerdown',event=>{startedOutside=event.isPrimary&&onBackdrop(event);});
  dialog.addEventListener('pointercancel',()=>{startedOutside=false;});
  dialog.addEventListener('click',event=>{
   if(startedOutside&&onBackdrop(event))this.closeStationDetails();
   startedOutside=false;
  });
  dialog.showModal();
 },
 closeStationDetails(restore=true){
  const opened=this.stationDialog;this.stationDialog=null;
  if(!opened)return;
  opened.dialog.close();opened.dialog.remove();
  if(restore){
   const grid=this.section==='home'?this.overviewResults:this.results;
   const trigger=opened.trigger.isConnected?opened.trigger:[...grid.children].find(c=>c.dataset.stationKey===this.stationKey(opened.row))?.querySelector('.station-card-action');
   trigger?.focus({preventScroll:true});
  }
 },
 stationAddress(row){
  const address=typeof row.address==='string'?row.address.trim():'';
  if(!address)return 'Address not supplied';
  const states={NSW:'New South Wales',ACT:'Australian Capital Territory',TAS:'Tasmania',QLD:'Queensland',VIC:'Victoria',WA:'Western Australia',SA:'South Australia',NT:'Northern Territory'};
  // NSW and TAS source domains can contain interstate rows. Only use the
  // geographical classification or the address's own state, never the feed name.
  const state=row.geographical_jurisdiction||row.source_state;
  const tokens=Object.entries(states).flatMap(([code,name])=>[code,name]).join('|');
  const countryPattern=/\s*,?\s*\b(Australia|AU|AUS)\s*$/i;
  const country=address.match(countryPattern);
  const local=country?address.slice(0,country.index).trim():address;
  const hasState=new RegExp(`\\b(?:${tokens})\\b(?=\\s*(?:\\d{4}\\b|,|$))`,'i').test(local);
  const australian=Object.hasOwn(states,state)||hasState;
  return [local,!hasState&&Object.hasOwn(states,state)?state:null,country||australian?'Australia':null].filter(Boolean).join(', ');
 },
 stationDetails(parent,row){
  const p=this.presentation(),price=this.price(row);
  const address=this.stationAddress(row),line=this.el('p','',parent);line.className='station-address';
  const region=row.address_region||row.geographical_jurisdiction||row.source_state;
  const split=region?address.lastIndexOf(' '+region+' '):-1;
  if(split>0){
   line.append(document.createTextNode(address.slice(0,split)+' '));
   this.el('wbr','',line);this.el('span',address.slice(split+1),line).className='address-region';
  }else line.textContent=address;
  this.stationPhone(parent,row);
  this.el('p',this.fuelLabel(row.canonical_fuel)+' · '+price.text+' '+(price.unit||''),parent).className='station-detail-price';
  if(Number.isFinite(row.distance_km))this.el('p',this.distance(row.distance_km),parent).className='distance-colour';
  if(row.price_quality)this.el('p','⚠ '+row.price_quality.message,parent).className='price-anomaly';
  const stamp=row.source_instant;
  if(stamp)this.el('p','Prices '+p.instant(stamp),parent).className='station-time';
  else if(row.temporal?.class==='provider_current'&&row.acquired_utc)
   this.el('p','Retrieved '+p.instant(row.acquired_utc)+' · Source update time unavailable',parent).className='station-time';
  else if(row.source_update_original){
   const raw=row.source_update_original, friendly=p.wallClock(raw);
   const line=this.el('p','Prices '+friendly,parent);line.className='station-time';
   const inferred=row.source_timezone_interpretation?.status==='inferred'&&FpaDateTime.parse(row.inferred_source_instant);
   this.el('small',inferred?'Time zone inferred':'Source time · Time zone unverified',line);line.title=raw;
  }
  if(this.isDelayed(row))this.el('p','Delayed price · '+(row.temporal?.publication_delay_hours||'')+' hours',parent).className='card-delay';
  if(row.availability==='reported_unavailable')this.el('p','Fuel reported unavailable',parent).className='source-error';
 },
 collectionNotices(parent,rows){
  const infos=rows.map(row=>{
   const info=this.rowInformation(row);
   return info.notices?.length?info:{...info,source:this.sourcePresentation(row)?.label||info.source};
  });
  const groups=this.attributionGroups(infos);
  if(!groups.length)return;
  const required=this.el('div','',parent);required.className='required-result-notices';
  const attribution=this.el('details','',parent);attribution.className='source-attribution';this.el('summary','Attributions',attribution);
  for(const info of groups){
   const block=this.el('section','',info.notices.length?required:attribution);
   this.renderNotices(block,info);
   block.querySelector('.source-url')?.remove();
  }
  if(!required.children.length)required.remove();
  if(attribution.children.length===1)attribution.remove();
 },
 attributionGroups(infos){
  const groups=new Map();
  for(const info of infos){
   const key=JSON.stringify([info.source,info.licence_url]);
   if(!groups.has(key))groups.set(key,{...info,notices:new Map()});
   for(const notice of info.notices||[])groups.get(key).notices.set(notice.text,notice);
  }
  return [...groups.values()].map(info=>({...info,notices:[...info.notices.values()]}));
 },
 renderStationGrid(grid,noticeContainer,overview=false){
  // Equal projections keep focus, expanded attribution and card nodes intact.
  const fingerprint=JSON.stringify([this.rows,this.data?.search_state]);
  if(this.renderedGrids?.get(grid)===fingerprint)return;
  this.cancelCardPress();
  if(!this.renderedGrids)this.renderedGrids=new WeakMap();
  this.renderedGrids.set(grid,fingerprint);
  const cards=document.createDocumentFragment(), notices=document.createDocumentFragment();
  const active=this.shadowRoot.activeElement, focusedKey=active?.closest('.compact-station')?.dataset.stationKey;
  if(!overview&&!this.rows.length&&this.data)this.el('p',this.emptyOverviewExplanation(this.data),cards).className='empty';
  for(const row of this.rows)this.compactCard(cards,row,overview);
  const attributionOpen=noticeContainer.querySelector('.source-attribution')?.open;
  this.collectionNotices(notices,this.rows);
  const attribution=notices.querySelector('.source-attribution');
  if(attribution)attribution.open=Boolean(attributionOpen);
  grid.replaceChildren(cards);noticeContainer.replaceChildren(notices);
  if(focusedKey){
   const card=[...grid.children].find(el=>el.dataset.stationKey===focusedKey);
   card?.querySelector(active.matches('a')?'a[href]':'.station-card-action')?.focus({preventScroll:true});
  }
 },
 renderResults(){
  this.renderStationGrid(this.results,this.resultNotices);
  this.sourceSummary.replaceChildren();this.renderSearchSelection();this.renderPriceStatus();
  const total=this.data?.page?.total??this.data?.eligible??this.rows.length;
  this.count.textContent=total?total+' matching stations · '+this.rows.length+' of '+total+' stations':'';
  if(this.rows.length)this.el('span',this.acquisitionSummary(this.data,this.rows),this.sourceSummary);
  this.more.hidden=!this.catalog.paged_results||!total;this.more.disabled=this.rows.length>=total;this.more.setAttribute('aria-disabled',String(this.rows.length>=total));
  this.end.textContent=total&&this.rows.length>=total?'All matching stations shown.':'';this.renderSourceLegend();
 },
 renderPriceStatus(){
  if(!this.priceStatus)return;this.priceStatus.replaceChildren();const off=[],attention=[];const seen=new Set();
  for(const [code,d]of Object.entries(this.data?.domains||{})){const source=['NSW','ACT','TAS'].includes(code)?'OneGov':code;if(seen.has(source))continue;seen.add(source);
   if(d.automatic_updates_configured===false||d.recovery?.state==='operator_disabled')off.push(source);
   else if((d.requires_review||d.recovery?.affected_members?.length)&&!(this.issueData?.issues||[]).some(issue=>issue.provider===code||(source==='OneGov'&&['NSW','ACT','TAS'].includes(issue.provider))))attention.push(source);
  }
  if(off.length)this.el('span','Updates OFF: '+off.join(', ')+'. ',this.priceStatus);
  if(attention.length)this.el('span','Updates need attention: '+attention.join(', ')+'. ',this.priceStatus);
  const relevant=(this.issueData?.issues||[]).filter(issue=>Object.hasOwn(this.data?.domains||{},issue.provider));
  for(const issue of relevant){
   const warning=this.el('div','',this.priceStatus);warning.className='search-issue';warning.dataset.severity=issue.severity;
   this.el('strong',issue.provider+' · '+issue.title,warning);
   this.el('p',issue.cause+' '+issue.impact,warning);
   this.button('Review issue',warning,()=>this.openIssues());
  }
  this.priceStatus.hidden=!(off.length||attention.length||relevant.length);
 },
 helpKey(id){return 'fpa.help.v1.'+JSON.stringify([this.server,this.userId,id]);},
 closeScreenHelp(){
  for(const help of this.shadowRoot.querySelectorAll('.context-help,.category-help'))help.open=false;
  for(const prose of this.shadowRoot.querySelectorAll('.order-help'))prose.hidden=true;
  for(const page of Object.values(this.pages||{}))page.classList.remove('help-on');
 },
 helpEnabled(id){try{return localStorage.getItem(this.helpKey(id))==='true';}catch{return false;}},
 installHelp(page,id,content=null){
  if(page.querySelector('.context-help'))return;
  let order=id==='home'?this.overviewOrderRow:id==='find'?this.findOrderRow:id==='locations'?page.querySelector('.location-toolbar'):null;
  if(!order){order=this.el('div','',page);order.className='fpa-toolbar';const heading=page.querySelector('h2');if(heading){heading.before(order);order.append(heading);}else page.prepend(order);}
  const help=this.el('details','',order||page);help.className='context-help';help.open=false;
  const summary=this.el('summary','',help);this.icon('help',summary);this.el('span','Help',summary);
  summary.setAttribute('aria-label','Help for '+(page.getAttribute('aria-label')||id));
  const text={
   home:'Cheapest sorts by price, then distance. Nearest sorts by straight-line distance, then price. Initially two rows appear on phones and one row on larger screens. More stations adds one row at the current width.\n\nFind fuel keeps your search. Locations changes where you search, Stats shows saved stations and history, and Settings manages preferences and sources.',
   find:'Cheapest sorts by price, then distance. Nearest sorts by straight-line distance, then price. Favourites shows saved station and fuel combinations. Change search selects a location, fuel and radius.\n\nTap a card for details or use its arrow for directions. Today shows eligible saved prices. Tomorrow shows only eligible following-day prices and keeps your search.',
   locations:'Home uses Home Assistant’s fixed location. My location uses a permission-based device location fix over secure access; GPS hardware is not required. If unavailable, explicitly choose Home, a saved place or Choose on map.\n\nTap a saved place, Favourite station or test location to search there. A Favourite station changes the search origin without changing its fuel. To add a Favourite, open Station details and choose Add favourite.\n\nUse Edit Locations to manage saved places, favourites, area monitors and test locations. Map changes to a saved place take effect when you save the form.',
   settings:'Choose a section to manage your FPA settings.\n\n- Edit Locations manages saved places, favourites, area monitors and test locations.\n- Navigation preferences and Appearance & display apply to this user and browser.\n- Manage sources controls provider setup and updates.\n- Diagnostics & support helps you review issues. Administrators can also use Backup & restore for portable settings.\n\nUse Locations to change where you search.',
   stats:'Fuel Price Extremes and the two combined HA sensors compare the lowest and highest eligible saved prices for one fuel and area.\n\n- Daily FuelWatch and 24h delayed Victorian prices retain their source and publication labels.\n- Combined sensor IDs start new histories; earlier temporal sensors and their histories remain retained disabled.\n- Favourites track station and fuel combinations. History plots stored observations and breaks at recorded gaps.\n- Area price monitors track Cheapest and Nearest around a fixed location, fuel and radius. Their HA sensors can be used in automations.\n- FPA storage measures selected local files on request; its scope and exclusions are shown beside the result.',
  };
  const prose=this.el('div','',help);
  if(content)content(prose);else this.helpProse(prose,text[id]||'');
  const doc=({home:'FIND_FUEL.md',find:'FIND_FUEL.md',locations:'CONFIGURATION.md',
   settings:'CONFIGURATION.md',stats:'ENTITIES.md',sources:'PROVIDERS.md'})[id]||'CONFIGURATION.md';
  this.helpDocumentation(prose,doc,true);
  if(order){order.after(prose);prose.id='fpa-'+id+'-help';summary.setAttribute('aria-controls',prose.id);prose.className='order-help';prose.hidden=!help.open;}
  else page.prepend(help);
  page.classList.toggle('help-on',help.open);
  help.addEventListener('toggle',()=>{if(order)prose.hidden=!help.open;page.classList.toggle('help-on',help.open);try{localStorage.setItem(this.helpKey(id),String(help.open));}catch{}});
 },
 installContextHelp(){
  for(const [id,page]of Object.entries(this.pages))this.installHelp(page,id);
  if(!this.shadowRoot.querySelector('style[data-atlas]'))this.el('style',FPA_ATLAS_STYLE+FPA_DEV63_STYLE).dataset.atlas='true';

 },
 async loadIssues(){
  if(!this.ready||this.issuesLoading||Date.now()-(this.issuesLoadedAt||0)<1000)return;
  const user=this.userId,server=this.server;
  this.issuesLoading=true;
  try{
   const value=await this.api('issues');
   if(!this.ready||this.userId!==user||this.server!==server)return;
   this.issueData=value;this.issuesUnavailable=false;this.issuesLoadedAt=Date.now();this.renderIssueIndicator();
   const requested=new URL(location.href).searchParams.get('fpa_issue');
   if(requested&&!this.issueLinkHandled){this.issueLinkHandled=true;queueMicrotask(()=>this.openIssues());}
  }catch{if(this.ready&&this.userId===user&&this.server===server){this.issuesUnavailable=true;this.renderIssueIndicator();}}
  finally{this.issuesLoading=false;}
 },
 renderIssueIndicator(){
  if(!this.issueBell){
   this.issueBell=this.button('',this.shadowRoot.querySelector('header'),()=>this.openIssues());
   this.issueBell.className='issue-bell';
  }
  const issues=this.issueData?.issues||[];
  this.issueBell.hidden=issues.length===0;
  this.issueBell.textContent='🔔 '+(this.issuesUnavailable?'?':issues.length);
  this.issueBell.setAttribute('aria-label',this.issuesUnavailable?'FPA issue status needs review':issues.length+' unresolved FPA issues');
  this.issueBell.dataset.severity=issues.some(i=>i.severity==='error')?'error':issues.length||this.issuesUnavailable?'warning':'none';
  this.renderPriceStatus();
 },
 async openIssues(){
  this.issuesLoadedAt=0;await this.loadIssues();
  this.closePlaceEditor(false);
  const dialog=this.el('dialog','');dialog.className='place-editor navigation-dialog issue-dialog';
  const editor=this.placeEditor={dialog,user:this.userId,server:this.server,cancelled:false,trigger:this.shadowRoot.activeElement};
  const toolbar=this.el('div','',dialog);toolbar.className='category-help-toolbar';
  this.settingHelp(toolbar,dialog,'Each issue remains listed until its underlying cause is resolved. Other providers can continue to work.\n\n- Open diagnostics shows the recorded source state.\n- Review provider access opens settings for an access or authorisation issue.\n- Dismiss notification hides the current Home Assistant notification; it does not fix the issue.\n- Remind later hides it temporarily. The reminder uses your selected interval, or one hour when Only new faults is selected.\n\nNotification preferences affect Home Assistant notifications, not the underlying issue, provider safeguards or saved prices. Close returns to FPA.','DIAGNOSTICS_AND_SUPPORT.md');
  const title=this.el('h2','FPA issues',dialog);title.id='fpa-issues-title';dialog.setAttribute('aria-labelledby',title.id);
  this.el('p','Other eligible providers continue to work. Dismissing a notification keeps an unresolved issue in this list.',dialog);
  const content=this.el('div','',dialog),message=this.el('p','',dialog);message.setAttribute('role','status');
  const act=async payload=>{
   try{const result=await this.api('issue_action',payload);if(!this.currentEditor(editor))return;this.issueData=result;this.renderIssueIndicator();render();message.textContent='Issue preferences saved.';}
   catch{if(this.currentEditor(editor))message.textContent='The change could not be saved. Existing issue state is retained.';}
  };
  const render=()=>{
   content.replaceChildren();
   const issues=this.issueData?.issues||[];
   if(this.issueData?.recovery_outcomes_available===false)this.el('p','Recovery outcome notifications are unavailable. Review diagnostics; provider updates continue.',content);
   if(this.issuesUnavailable)this.el('p','The issue status could not be read. Provider searches continue. Review Advanced & diagnostics before assuming all issues are resolved.',content);
   else if(!issues.length){
    this.el('p','No unresolved operational issues.',content);
    for(const [name,domain]of Object.entries(this.data?.domains||{})){
     const recovery=domain.recovery,manual=recovery?.manual_recovery;
     if(manual?.state==='completed'&&manual.outcome==='published'&&recovery.price_state==='valid_current')
      this.el('p',name+': the last authorised recovery restored eligible prices.',content);
     if(manual?.state==='superseded'&&recovery.price_state==='valid_current')
      this.el('p',name+': eligible prices were restored before the authorised attempt was needed.',content);
    }
   }
   for(const issue of issues){
    const section=this.el('section','',content);section.className='operational-issue';section.dataset.severity=issue.severity;
    this.el('h3',issue.provider+' · '+issue.title,section);
    for(const text of [issue.cause,issue.impact,issue.remedy])this.el('p',text,section);
    if(issue.next_permitted_attempt)this.el('p','Next permitted attempt: '+this.presentation().instant(issue.next_permitted_attempt)+'. Provider restrictions are checked again before dispatch.',section);
    const accessIssue=/:((credential_review_required)|(authentication_failure)|(consent_expired))$/.test(issue.id||'');
    const review=this.button(issue.target==='station_associations'?'Review station associations':accessIssue?'Review provider access':'Open diagnostics',section,()=>{
     this.closePlaceEditor(false);
     if(issue.target==='station_associations'){this.showSection('settings');this.editLocations.open=true;this.favouriteSettings.open=true;this.favouriteSettings.querySelector('summary')?.focus();}
     else if(accessIssue&&this._hass?.user?.is_admin){this.showSection('sources');this.openProviderOptions(issue.provider);}
     else{this.showSection('settings');this.supportSettings.open=true;this.supportSettings.querySelector('summary')?.focus();}
    });
    if(this._hass?.user?.is_admin)for(const [action,label]of [['dismiss','Dismiss notification'],['remind','Remind later']])this.button(label,section,()=>act({id:issue.id,action}));
    else if(accessIssue)review.textContent='Open diagnostics';
    if(issue.dismissed)this.el('p','Notification dismissed. The issue is still unresolved.',section);
    if(issue.remind_at)this.el('p','Reminder after '+this.presentation().instant(issue.remind_at),section);
    const source=['NSW','ACT','TAS','QLD','VIC','WA','NT','Station'].includes(issue.provider)?issue.provider:null;
    if(source){
     if(this._hass?.user?.is_admin&&[':retry_limit_reached',':repeated_validation_failure',':deterministic_validation_review',':authentication_failure',':credential_review_required',':processing_review_required'].some(s=>issue.id.endsWith(s))&&!issue.manual_recovery_pending&&(issue.manual_recovery_available===true||issue.manual_validation_review_available||issue.manual_authentication_review_available||issue.manual_combined_review_available||issue.manual_review_categories?.length)){
      const recovery=this.el('div','',section);
      this.button('Review a recovery attempt',recovery,()=>{
       recovery.replaceChildren();
       const review=issue.manual_recovery_available===false&&(issue.manual_validation_review_available||issue.manual_combined_review_available||issue.manual_review_categories?.includes('validation'));
       const auth=issue.manual_recovery_available===false&&(issue.manual_authentication_review_available||issue.manual_combined_review_available||issue.manual_review_categories?.includes('authentication'));
       const processing=issue.manual_recovery_available===false&&issue.manual_review_categories?.includes('processing');
       if(review)this.el('p','A response failed validation. Review the diagnostic report and address the identified problem before continuing. Your confirmation records your review; FPA will validate the next response and cannot verify that the problem is corrected in advance.',recovery);
       if(auth)this.el('p','The provider rejected access. Review and correct the connection credentials or provider access conditions before continuing. Your confirmation records your review; only the provider can confirm access has been restored.',recovery);
       if(processing)this.el('p','A provider response, processing or publication failed. Review the diagnostic report and address its cause before continuing. Your confirmation records your review; FPA cannot confirm the problem is corrected in advance.',recovery);
       if(!review&&!auth&&!processing)this.el('p','FPA has stopped its automatic attempts. You may authorise one further attempt after the recovery cooldown and all provider restrictions. Each request remains counted; a failed attempt will not repeat automatically.',recovery);
       this.button(review||auth||processing?'I reviewed the failure; authorise one attempt':'Authorise one attempt',recovery,async()=>{
        recovery.replaceChildren();
        const progress=this.el('p','Action received. FPA is checking the recorded recovery state and saving your authorisation. Please wait.',recovery);
        progress.setAttribute('role','status');
        try{
         const result=await this.api('recovery_authorise',{provider:['ACT','TAS'].includes(source)?'NSW':source,...(review?{validation_reviewed:true}:{}),...(auth?{authentication_reviewed:true}:{}),...(processing?{processing_reviewed:true}:{})});
         if(!this.currentEditor(editor))return;
         recovery.replaceChildren();
         const when=result.next_permitted_attempt?this.presentation().instant(result.next_permitted_attempt):null;
         const text=result.accepted?(result.action!=='ready'&&result.action!=='wait'?(result.explanation||'Authorisation recorded; another restriction still prevents an attempt.'):(when?'Recovery authorised. The next attempt is permitted no earlier than '+when+'. Existing restrictions will be checked again before dispatch.':'Recovery authorised. FPA will check the next scheduler opportunity; existing restrictions still apply.')):
          (result.explanation||'Recovery is still blocked. Review the provider status before trying again.');
         this.el('p',text+' Authorisation does not mean prices have been acquired or published. Check FPA issues for the recovery outcome.',recovery).setAttribute('role','status');
        }catch{if(this.currentEditor(editor)){recovery.replaceChildren();this.el('p','The recovery result could not be confirmed. Refresh the issue status before trying again; an attempt may already have been authorised.',recovery);}}
       });
       this.button('Cancel',recovery,()=>render());
      });
     }
     this.el('p',this._hass?.user?.is_admin?'Need help? Download the sanitised report, review it, then attach it to a new issue. FPA does not send it automatically. Do not include credentials or private provider responses.':'Need help? Ask a Home Assistant administrator to download the sanitised issue report. Review it before attaching it to an issue. FPA does not send it automatically.',section);
     if(this._hass?.user?.is_admin)this.button('Download issue report',section,async()=>{
      try{
       const value=await this.api('support',{profile:false});if(!this.currentEditor(editor))return;
       const account=['ACT','TAS'].includes(source)?'NSW':source;
       const report={schema:'fpa.issue.support.v1',generated_utc:value.generated_utc,provider:source,
        versions:value.health_performance?.versions||{},
        acquisition:value.provider_api_activity?.[account]||null,
        availability:value.cache_data_quality?.[source]||null,
        recovery:value.background_updates_recovery?.[source]||null,
        station_identity:source==='Station'?value.integration_environment?.station_identity||null:undefined};
       const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
       const link=this.link('Download issue report',url,section);link.download='fpa-issue-'+source.toLowerCase()+'.json';link.click();link.remove();
       setTimeout(()=>URL.revokeObjectURL(url),1000);message.textContent='Report downloaded. Review it before attaching it to an issue.';
      }catch{if(this.currentEditor(editor))message.textContent='The report could not be prepared. Existing provider settings are unchanged.';}
     });
     const reportLink=this.link('Open GitHub issue form','https://github.com/LoznOz/fuel-prices-atlas/issues/new?title='+encodeURIComponent('FPA '+source+' issue'),this.el('p','',section));
     reportLink.target='_blank';reportLink.rel='noopener noreferrer';
     const guide=this.link('Reporting instructions','https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/DIAGNOSTICS_AND_SUPPORT.md',this.el('p','',section));
     guide.target='_blank';guide.rel='noopener noreferrer';
    }
   }
  };
  render();
  this.button('Close',dialog,()=>this.closePlaceEditor());
  dialog.addEventListener('cancel',event=>{event.preventDefault();this.closePlaceEditor();});dialog.showModal();
 },
 settingsCategory(parent,title){
  const category=this.el('details','',parent);category.className='settings-category';
  this.el('summary',title,category);
  queueMicrotask(()=>{
   if(!category.isConnected||category.querySelector(':scope > .category-help-toolbar .category-help, :scope > .category-toolbar .category-help, :scope > .context-help'))return;
   const guidance={
    'Edit Locations':'Manage saved places, favourite stations, area price monitors and test locations here. Selecting a location changes the search origin without changing Home.\n\n- Saved places, favourites and monitors belong to the installation.\n- Test locations belong to this Home Assistant user and browser.\n\nWhen prompted about unsaved changes, choose whether to save, discard or continue editing.',
    'Saved places':'Administrators can add, edit or delete shared saved places. Choose a name and map point, then save. Selecting a saved place as a search origin does not move Home.\n\nDeleting a place requires confirmation. If it was active, choose another search origin.',
    'Favourite stations':'Favourites retain a station and fuel combination independently of the current search. Manage history retention here.\n\nStation association review preserves saved history while you check an ambiguous or moved station. Normal station name changes use the informational N indicator.',
    'Appearance & display':'Appearance settings apply to this HA user and browser. By default, distance text is orange, fuel text green, delayed labels red and Tomorrow text purple.\n\nLow-contrast choices fall back to readable colours. These choices only change FPA presentation and do not change prices, eligibility or provider requests.',
    'Area price monitors':'A monitor compares eligible saved prices around Home or a saved place for a selected fuel and radius in kilometres.\n\n- Cheapest ranks price first.\n- Nearest ranks distance first.\n\nSaving a monitor does not request provider data. An unavailable source leaves independently eligible sources usable.',
    'Attributions':'Source names, linked conditions, copyright and required notices accompany the data. Provider conditions take precedence over cosmetic collapse preferences.\n\nFPA is for personal, non-commercial use in your own installation. Software licensing is separate from provider data rights.',
    'Fuel price extremes sensors':'Choose the fuel and geographic scope for eligible lowest and highest prices. Two combined HA sensors may include current and delayed prices, which remain identifiable.\n\nEarlier temporal sensors and their history remain retained disabled; the combined sensors start new histories. Tomorrow prices retain their following-day meaning and do not become current extrema.',
    'API request limits':'These are FPA local rolling-window request safeguards for applicable API and RSS acquisition. They do not represent the provider account quota.\n\nLowering a limit restricts subsequent dispatch without erasing existing request accounting or resetting recovery state. Provider permissions, consent, request spacing and server holds continue to apply.',
    'API credentials & provider setup':'Select Add a provider to choose a country and an available provider, read its setup instructions and continue in Home Assistant. Manage configured providers goes directly to existing connections.\n\nSome providers require individual credentials; FuelWatch RSS does not. Saving a connection, validating access, accepting conditions, authorising acquisition, enabling updates and publishing usable prices are separate steps.\n\nNever share personal credentials in review feedback, diagnostics or exported support messages.',
    'Diagnostics & support':'Read the source or issue guidance first.\n\n- Review sanitised operational state, request accounting and completed processing stages.\n- Copy or download a support summary when needed.\n- Handle private journals and original provider responses separately; they can contain sensitive information.',
   }[title];
   if(!guidance)return;
   const toolbar=this.el('div','',category);toolbar.className='category-help-toolbar';
   const guide=title==='Diagnostics & support'?'DIAGNOSTICS_AND_SUPPORT.md':title==='Attributions'?'PROVIDERS.md':'CONFIGURATION.md';
   category.querySelector(':scope>summary').after(toolbar);this.settingHelp(toolbar,category,guidance,guide);
  });
  if(parent===this.pages.settings)category.addEventListener('toggle',()=>{
   if(!category.open){if(this.activeSettingsCategory===category)this.closeSettingsCategory();return;}
   this.closeScreenHelp();
   if(this.activeSettingsCategory&&this.activeSettingsCategory!==category)this.activeSettingsCategory.open=false;
   this.activeSettingsCategory=category;
   for(const node of parent.children)node.hidden=node!==category&&node!==this.settingsReturn;
   this.settingsReturn.hidden=true;
  });
  return category;
 },
 buildSettings(){
  const page=this.pages.settings;this.el('h2','Settings',page);
  this.settingsReturn=this.button('Back',page,()=>this.closeSettingsCategory());this.settingsReturn.setAttribute('aria-label','Back');this.settingsReturn.className='settings-return';this.settingsReturn.hidden=true;this.settingsReturn.style.display='none';
  this.editLocations=this.settingsCategory(page,'Edit Locations');
  this.editLocations.classList.add('location-management');
  this.el('p','Manage saved places, favourite stations, area price monitors and test locations.',this.editLocations);
  const saved=this.settingsCategory(this.editLocations,'Saved places');
  this.savedPlacesManagerStatus=this.el('p','',saved);this.savedPlacesManagerStatus.setAttribute('role','status');
  this.savedPlacesManager=this.el('div','',saved);this.renderSavedPlacesManager();
  this.favouriteSettings=this.settingsCategory(this.editLocations,'Favourite stations');this.favouriteSettings.classList.add('favourite-settings');
  this.monitorSettings=this.settingsCategory(this.editLocations,'Area price monitors');
  this.el('p','Track Cheapest and Nearest for a fixed location, fuel and radius.',this.monitorSettings);
  this.monitorSettingsStatus=this.el('p','',this.monitorSettings);this.monitorSettingsStatus.setAttribute('role','status');
  this.monitorSettingsList=this.el('div','',this.monitorSettings);
  this.buildTestLocations(this.editLocations,true);
  const navigation=this.settingsCategory(page,'Navigation preferences');
  const navHeader=this.el('div','',navigation);navHeader.className='category-toolbar fpa-toolbar';
  this.el('h3','Navigation preferences',navHeader);
  this.settingHelp(navHeader,navigation,'Choose your preferred directions app and save it. A supported HTTPS link opens the app, or its website where available if the app is not installed on your device. Use Directions preferences in Find fuel to choose another app when needed.');
  navigation.classList.add('navigation-category');
  this.navSettings=this.el('div','',navigation);this.navSettings.className='navigation-form';this.navigationPreferences();this.renderNavigationSettings();
  const appearance=this.settingsCategory(page,'Appearance & display');this.buildAppearance(appearance);this.buildSectionColours(appearance);
  this.manageSources=this.settingsCategory(page,'Manage sources');
  this.manageSources.classList.add('manage-sources');
  this.sources=this.el('div','',this.manageSources);this.sources.id='data-sources';
  this.manageSources.addEventListener('toggle',()=>{if(this.ready&&this.manageSources.open)this.refreshSourceStatus();});
  this.sourceAttributions=this.settingsCategory(this.manageSources,'Attributions');
  this.sourceAttributions.classList.add('source-attribution');
  this.sourceAttributionContent=this.el('div','',this.sourceAttributions);
  const extrema=this.settingsCategory(this.manageSources,'Fuel price extremes sensors');
  this.statisticsSettings=this.el('div','',extrema);
  if(this._hass?.user?.is_admin)this.buildRequestSafety(this.manageSources);
  const credentials=this.settingsCategory(this.manageSources,'API credentials & provider setup');
  if(this._hass?.user?.is_admin){
   this.rowAction('Add a provider',credentials,()=>this.openProviderSetup());
   this.rowAction('Manage configured providers',credentials,()=>this.openProviderSetup('manage'));
  }else this.el('p','Ask a Home Assistant administrator to configure or reconnect a provider.',credentials);
  if(this._hass?.user?.is_admin)this.buildBackupSettings(page);
  const advanced=this.supportSettings=this.settingsCategory(page,'Diagnostics & support');
  this.buildSupportCentre(advanced);
 },
 buildRequestSafety(parent){
  const section=this.settingsCategory(parent,'API request limits');section.classList.add('request-safety');
  this.el('p','Personal limits can restrict FPA requests within its hard safety ceilings. Provider account quota is unknown; a local slot never overrides provider rules, activation, spacing or a hold.',section);
  const status=this.el('p','Open to read saved usage.',section);status.setAttribute('role','status');
  const body=this.el('div','',section);let busy=false;
  const request=async(payload)=>{
   if(busy)return;busy=true;const user=this.userId,server=this.server;
   try{
    const result=await this._hass.callApi('POST','fuel_prices_atlas/request_safety',payload);
    if(user!==this.userId||server!==this.server||!body.isConnected)return;
    body.replaceChildren();status.textContent=result.providers.length?'Local rolling 31-day limits. Counts include reservations with uncertain HTTP outcomes.':'No configured routine request journal is available.';
    for(const item of result.providers){
     const card=this.el('section','',body);card.className='section-card';this.el('h4',item.provider==='NSW'?'NSW / ACT / TAS — shared requests':item.provider,card);
     this.el('p',item.used+' reserved in the last 31 days · '+item.remaining+' remaining · effective ceiling '+item.effective_limit+' · '+item.level,card);
     this.el('p','FPA hard ceiling '+item.fpa_ceiling+'; original authorised ceiling '+item.original_ceiling+'. Provider quota: unknown.',card).className='detail';
     const fields={};
     for(const [key,label,min,max] of [['limit','Personal request limit',1,Math.min(item.fpa_ceiling,item.original_ceiling)],['warning_percent','Warning (%)',1,98],['critical_percent','Critical (%)',2,99]]){
      const input=this.el('input','',this.el('label',label,card));input.type='number';input.min=min;input.max=max;input.step=1;input.value=item.settings[key];fields[key]=input;
     }
     this.button('Save request limits',card,()=>{
      const value={version:1,...Object.fromEntries(Object.entries(fields).map(([k,n])=>[k,Number(n.value)]))};
      if(Object.values(fields).some(n=>!n.checkValidity())||value.warning_percent>=value.critical_percent){status.textContent='Enter a whole-number limit within the displayed bounds and a warning below the critical percentage.';return;}
      request({operation:'save',provider:item.provider,settings:value});
     });
    }
   }catch{status.textContent='Request limits could not be read or saved. Existing safeguards remain active.';}
   finally{busy=false;}
  };
  section.addEventListener('toggle',()=>{if(section.open)request({operation:'read'});});
 },
 settingHelp(toolbar,parent,message,doc='CONFIGURATION.md'){
  const help=this.el('details','',toolbar);help.className='category-help';
  const summary=this.el('summary','',help);this.icon('help',summary);this.el('span','Help',summary);
  const note=this.el('div','',parent);this.helpProse(note,message);this.helpDocumentation(note,doc,true);note.hidden=true;note.className='category-help-text';
  note.id='fpa-help-'+String(this.helpSerial=(this.helpSerial||0)+1);summary.setAttribute('aria-controls',note.id);
  help.addEventListener('toggle',()=>{note.hidden=!help.open;});
 },
 helpDocumentation(parent,doc,block){
  const line=block?this.el('p','',parent):this.el('span',' ',parent);
  this.el('strong','Further assistance: ',line);
  const link=this.link('Fuel Prices Atlas — Help and documentation','https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/'+doc,line);
  link.target='_blank';link.rel='noopener noreferrer';
 },
 helpProse(parent,message){
  for(const paragraph of message.split('\n\n')){
   if(paragraph.startsWith('- ')){const list=this.el('ul','',parent);for(const line of paragraph.split('\n'))this.el('li',line.replace(/^- /,''),list);}
   else if(/^1\. /.test(paragraph)){const list=this.el('ol','',parent);for(const line of paragraph.split('\n'))this.el('li',line.replace(/^\d+\. /,''),list);}
   else this.el('p',paragraph,parent);
  }
 },
 buildBackupSettings(parent){
  const section=this.settingsCategory(parent,'Backup & restore');section.classList.add('backup-settings');
  const header=this.el('div','',section);header.className='category-toolbar fpa-toolbar';
  this.el('h3','Backup & restore',header);
  this.settingHelp(header,section,'Save a portable YAML backup before restoring settings.\n\n1. Choose a backup file.\n2. Preview the changes and review any conflicts.\n3. Apply the changes or cancel.\n\nApplying can replace existing settings listed in the preview.','SETTINGS_BACKUP.md');
  fpaBuildBackupRestore(section,()=>this._hass,value=>{
   if(Number.isInteger(value.station_change_days)){
    this.stationChangeDays();
    this.stationChangePreference.days=value.station_change_days;
   }
   this.navPrefs={preferred:value.navigation};
   this.navSaved=true;
   this.navStorage=true;
   this.updateDirectionLinks();
   this.renderNavigationSettings();
   this.sectionColours=value.section_colours;
   this.applySectionColours();
   this.applyAppearance(value.appearance);
  });
 },
 sectionColourKey(){return 'fpa.sectionColours.v1.'+JSON.stringify([this.server,this.userId]);},
 sectionColourDefaults(){
  const surface=getComputedStyle(this).backgroundColor;
  const dark=this.sourceContrast('rgb(255,255,255)',surface)>this.sourceContrast('rgb(0,0,0)',surface);
  return dark?{find:'#42c5e8',locations:'#c397ef',stats:'#56cba6',settings:'#f5b65c'}:{find:'#006a85',locations:'#74449d',stats:'#006d56',settings:'#8b5200'};
 },
 applySectionColours(){
  if(!this.sectionColours){try{this.sectionColours=JSON.parse(localStorage.getItem(this.sectionColourKey())||'null');}catch{} }
  const colours={...this.sectionColourDefaults(),...this.sectionColours};
  for(const id of ['find','locations','stats','settings']){
   let colour=colours[id];if(!/^#[0-9a-f]{6}$/i.test(colour))colour=this.sectionColourDefaults()[id];
   const surface=getComputedStyle(this).backgroundColor;
   if(this.sourceContrast('rgb('+colour.slice(1).match(/../g).map(c=>parseInt(c,16)).join(',')+')',surface)<4.5)colour=this.sectionColourDefaults()[id];
   this.style.setProperty('--section-'+id,colour);
   this.sectionLinks?.[id]?.style.setProperty('--section-accent',colour);
  }
  this.style.setProperty('--section-accent',this.style.getPropertyValue('--section-'+(this.dataset.section||'find')));
 },
 buildSectionColours(parent){
  const box=this.el('details','',parent);this.el('summary','Section colours',box);
  const status=this.el('p','',box);status.setAttribute('role','status');const inputs={};const fields=this.el('div','',box);fields.className='appearance-fields section-colour-fields';
  this.applySectionColours();
  for(const [id,title]of [['find','Find fuel'],['locations','Locations'],['stats','Stats'],['settings','Settings']]){
   const row=this.el('label',title,fields);const input=this.el('input','',row);input.setAttribute('aria-label',title+' colour');
   const reset=this.button('Default',row,()=>{input.value=this.sectionColourDefaults()[id];this.sectionColours={...this.sectionColours,[id]:input.value};save();});reset.setAttribute('aria-label','Default '+title+' colour');input.type='color';if(input.type!=='color'){input.type='text';input.maxLength=7;input.pattern='#[0-9a-fA-F]{6}';input.classList.add('hex-colour-input');}input.value=this.sectionColours?.[id]||this.sectionColourDefaults()[id];inputs[id]=input;
   input.addEventListener('change',()=>{
    const colour=input.value,surface=getComputedStyle(this).backgroundColor;
    if(!/^#[0-9a-f]{6}$/i.test(colour)){status.textContent='Enter a colour in #RRGGBB format.';return;}
    if(this.sourceContrast('rgb('+colour.slice(1).match(/../g).map(c=>parseInt(c,16)).join(',')+')',surface)<4.5){status.textContent='Choose a colour with stronger contrast.';return;}
    this.sectionColours={...this.sectionColours,[id]:colour};save();
   });
  }
  const save=()=>{try{localStorage.setItem(this.sectionColourKey(),JSON.stringify(this.sectionColours));status.textContent='Section colours saved for this user and browser.';}catch{status.textContent='Colours apply for this session; storage unavailable.';}this.applySectionColours();};
  this.button('Reset section colours',box,()=>{this.sectionColours=this.sectionColourDefaults();for(const [id,input]of Object.entries(inputs))input.value=this.sectionColours[id];save();});
 },
 homeJurisdiction(){return this.catalog?.location_management?.home_jurisdiction;},
 appearanceKey(){return 'fpa.appearance.v1.'+JSON.stringify([this.server,this.userId]);},
 applyAppearance(value){
  this.appearance=value;
  const surface=getComputedStyle(this).backgroundColor;
  const dark=this.sourceContrast('rgb(255,255,255)',surface)>this.sourceContrast('rgb(0,0,0)',surface);
  this.style.colorScheme=dark?'dark':'light';
  this.style.setProperty('--backup-save-ink',dark?'#ffe16b':'#735200');
  this.style.setProperty('--restore-apply-ink',dark?'#ff9b90':'#a42720');
  this.style.setProperty('--provider-name-colour',dark?'#ffe16b':'#795700');
  const periods=this.pricePeriodColours(dark);
  const defaults=dark?{fuel:'#a7edac',station_name:'#f5f5f5',price:'#ffe16b',distance:'#ffb36b',border:'#82a8b0'}:{fuel:'#266638',station_name:'#202020',price:'#795700',distance:'#9b4705',border:'#52717a'};
  const contrast=hex=>this.sourceContrast('rgb('+hex.slice(1).match(/../g).map(c=>parseInt(c,16)).join(',')+')',surface);
  for(const [key,property] of Object.entries({station_name:'--station-name-colour',price:'--station-price-colour',distance:'--station-distance-colour',border:'--station-border'})){
   const preferred=key==='distance'?value.distance??value.radius:value[key];
   const colour=/^#[0-9a-f]{6}$/i.test(preferred||'')&&contrast(preferred)>=(key==='border'?3:4.5)?preferred:defaults[key];
   this.style.setProperty(property,colour);
  }
  for(const [key,property] of [['tomorrow','--tomorrow-ink'],['delayed','--delayed-price-ink']]){
   const preferred=value[key];
   this.style.setProperty(property,/^#[0-9a-f]{6}$/i.test(preferred||'')&&contrast(preferred)>=4.5?preferred:periods[key]);
  }
  this.style.setProperty('--station-address-colour',dark?'#a7edac':'#276b31');
  this.style.setProperty('--delayed-warning',dark?'#ffb04a':'#864400');
  for(const key of ['location','fuel']){
   const property='--custom-search-'+key;
   const colour=value[key]&&contrast(value[key])>=4.5?value[key]:defaults[key];
   if(colour)this.style.setProperty(property,colour);else this.style.removeProperty(property);
  }
  this.renderedGrids=null;
  if(this.ready&&this.data)this.renderCachedSearch();
  if(this.monitorData)this.renderMonitors();
 },
 pricePeriodColours(dark){
  return dark?{tomorrow:'#d5b4ff',delayed:'#ff827c'}:{tomorrow:'#7030a0',delayed:'#a12927'};
 },
 buildAppearance(parent){
  const surface=getComputedStyle(this).backgroundColor;
  const light=this.sourceContrast('rgb(0,0,0)',surface)>this.sourceContrast('rgb(255,255,255)',surface);
  const defaults={location:'#f8fafc',fuel:'#a7edac',station_name:'#f5f5f5',price:'#ffe16b',distance:light?'#9b4705':'#ffb36b',border:'#82a8b0',...this.pricePeriodColours(!light)};
  const jurisdictions=['ACT','NSW','QLD','SA','TAS','VIC','WA','NT'];
  const labels={location:'Search location',fuel:'Selected fuel',station_name:'Station name',price:'Fuel price',distance:'Distance',border:'Station border',tomorrow:'Tomorrow price label',delayed:'Delayed price label'};
  const keys=[...Object.keys(defaults),...jurisdictions],value={};
  try{
   const stored=JSON.parse(localStorage.getItem(this.appearanceKey())||'{}');
   for(const key of keys)if(/^#[0-9a-f]{6}$/i.test(stored[key]))value[key]=stored[key];
   if(!value.distance&&/^#[0-9a-f]{6}$/i.test(stored.radius))value.distance=stored.radius;
   if(stored.homeHighlight===false)value.homeHighlight=false;
  }catch{}
  this.applyAppearance(value);
  this.el('p','Choose colours for this browser. Distance covers station distances and search radii. Colours that are too faint use a readable default.',parent);
  const fields=this.el('div','',parent);fields.className='appearance-fields';
  const regions=this.el('details','',parent);this.el('summary','Station borders by jurisdiction',regions);
  const regionFields=this.el('div','',regions);regionFields.className='appearance-fields';
  const draft={...value},inputs={};
  for(const key of keys){
   const label=this.el('label',labels[key]||key+' station border',jurisdictions.includes(key)?regionFields:fields);
   const input=inputs[key]=this.el('input','',label);input.type='color';if(input.type!=='color'){input.type='text';input.maxLength=7;input.pattern='#[0-9a-fA-F]{6}';input.classList.add('hex-colour-input');}input.value=value[key]||defaults[key]||'#669da2';
   input.setAttribute('aria-label',labels[key]||key+' station border');
   input.addEventListener('input',()=>{draft[key]=input.value;});
   this.button('Default',label,()=>{delete draft[key];input.value=defaults[key]||'#669da2';})
    .setAttribute('aria-label','Default '+(labels[key]||key+' border')+' colour');
  }
  const homeLabel=this.el('label','',parent);homeLabel.className='home-highlight-setting';
  const home=this.el('input','',homeLabel);this.el('span','Highlight stations in my Home jurisdiction',homeLabel);
  home.type='checkbox';home.checked=value.homeHighlight!==false;
  const status=this.el('p','',parent);status.setAttribute('role','status');
  const persist=(settings,reset=false)=>{
   try{
    if(reset)localStorage.removeItem(this.appearanceKey());else localStorage.setItem(this.appearanceKey(),JSON.stringify(settings));
    status.textContent=reset?'Default appearance restored.':'Appearance saved.';
   }catch{status.textContent='Appearance changed for this session. Browser storage is unavailable.';}
   this.applyAppearance(settings);
  };
  this.button('Save appearance',parent,()=>{
   if(Object.values(draft).some(value=>typeof value==='string'&&!/^#[0-9a-f]{6}$/i.test(value))){status.textContent='Enter colours in #RRGGBB format.';return;}
   persist({...draft,homeHighlight:home.checked});
  });
  this.button('Reset to defaults',parent,()=>{
   for(const key of keys){delete draft[key];inputs[key].value=defaults[key]||'#669da2';}
   home.checked=true;persist({},true);
  });
 },
 buildNavigationSettings(parent){
  const card=this.el('details','',parent);card.className='directions-preferences';this.el('summary','Directions preferences',card);
  this.navSettings=this.el('div','',card);this.navigationPreferences();this.renderNavigationSettings();
 },
 async refreshLocations({changed=false}={}){
  if(!this.ready)return;
  if(changed)this.invalidate();
  const token=this.locationsRead=(this.locationsRead||0)+1,generation=this.navGeneration,selected=this.origin.value;
  try{
   const catalog=await this.api('catalog');
   if(token!==this.locationsRead||generation!==this.navGeneration||!this.ready)return;
   const active=this.origin.value;
   const placesChanged=JSON.stringify(catalog.presets)!==JSON.stringify(this.catalog.presets);
   const homeChanged=JSON.stringify(catalog.location_management?.fixed_home)!==JSON.stringify(this.catalog.location_management?.fixed_home);
   this.catalog={...this.catalog,...catalog};this.populateOrigins();
   this.updateUseHome();
   if(this.origin.value!==active){
    this.origin.value='';this.unavailableSearch('The active place was removed. Choose Home or another location.');
   }
   else if(selected===active&&(changed||active==='home'&&homeChanged)){
    if(!changed)this.invalidate();
    this.saveSearch();
    if(this.section==='home'||this.section==='find')this.search(false,{refresh:true});
   }
   if(placesChanged)this.buildLocations();
   this.syncOverview();this.locationsStatus.textContent='';
  }catch{if(token===this.locationsRead&&this.ready)this.locationsStatus.textContent='Places could not be refreshed. Reopen Locations to retry.';}
 },
 async refreshFavouriteLocations(){
  if(this.favouriteLocationsRequest)return this.favouriteLocationsRequest;
  const token=this.favouriteLocationsRead=(this.favouriteLocationsRead||0)+1,user=this.userId,server=this.server;
  const request=(async()=>{try{
   const data=await this.api('monitors',{locations_only:true});
   if(token!==this.favouriteLocationsRead||user!==this.userId||server!==this.server||!this.ready)return;
   this.locationFavourites=data;if(this.section==='locations')this.buildLocations();
  }catch{if(token===this.favouriteLocationsRead&&this.section==='locations')this.locationsStatus.textContent='Favourite stations could not be loaded. Reopen Locations to retry.';}})();
  this.favouriteLocationsRequest=request;try{await request;}finally{if(this.favouriteLocationsRequest===request)this.favouriteLocationsRequest=null;}
 },
 buildLocations(){
  const page=this.pages.locations;page.replaceChildren();
  const toolbar=this.el('div','',page);toolbar.className='location-toolbar';this.el('h2','Locations',toolbar);
  this.button('Edit Locations',toolbar,()=>{this.showSection('settings');this.editLocations.open=true;});
  this.locationsHeading=this.el('p','Current search location: '+this.activeLocationLabel(),page);
  this.locationsStatus=this.el('p','',page);this.locationsStatus.setAttribute('role','status');
  const primary=this.el('div','',page);primary.className='location-choices';
  const home=this.button('Home',primary,()=>this.useSearchHome());home.disabled=!this.defaultSearchHome();
  this.button('My location',primary,()=>{if(this.deviceLocationOffered())this.useCurrentLocation();else this.locationsStatus.textContent='Device GPS is unavailable. Open Home Assistant over HTTPS, or choose Home, a saved place or Choose on map.';}).className='current-location-action';
  this.button('Choose on map',primary,()=>this.temporaryPoint());
  home.setAttribute('aria-pressed',String(this.origin.value==='home'&&!this.searchFallback));
  primary.querySelector('.current-location-action').setAttribute('aria-pressed',String(this.origin.value==='device'&&!this.searchFallback));
  const places=this.catalog.presets.filter(p=>p.kind==='saved');
  const saved=this.el('section','',page);saved.className='section-card saved-places';
  const heading=this.el('div','',saved);heading.className='saved-places-heading';
  this.el('h3','Saved places ('+places.length+')',heading);
  if(!places.length)this.el('p','No saved places yet.',saved);
  const list=this.el('div','',saved);list.className='saved-place-list';
  for(const point of places){
   const row=this.el('div','',list);row.className='saved-place-item';
   const button=this.rowAction(point.label,row,()=>this.useLocation(point.id));
   button.classList.add('saved-place-name');button.title=point.label;
   button.setAttribute('aria-pressed',String(this.origin.value===point.id));
  }
  const temporary=this.el('section','',page);temporary.className='section-card location-alternatives';
  const locationData=this.locationFavourites||this.monitorData;
  const favourites=locationData?.favourites;
  const title=this.el('h3','Favourite stations',temporary);
  const choices=this.el('div','',temporary);choices.className='location-choices';
  const seen=new Set();
  for(const item of favourites||[]){
   const value=locationData.values.favourites?.[item.id],row=value?.current,p=value?.location||row?.directions;
   const located=p&&[p.latitude,p.longitude].every(Number.isFinite);
   const key=located?[p.latitude,p.longitude].join(','):JSON.stringify(item.identity.slice(0,3));
   if(seen.has(key))continue;seen.add(key);
   if(!located){const button=this.button(item.name,choices,()=>{});button.disabled=true;button.title='Station location not yet available in saved data.';continue;}
   this.button(row?.station_name||p.station_name||item.name,choices,()=>this.useLocation('coordinates',{point:{latitude:p.latitude,longitude:p.longitude},label:row?.station_name||p.station_name||item.name}));
  }
  if(favourites)title.textContent+=' ('+(favourites.length===0?'0 of '+locationData.max_favourites:seen.size)+')';
  if(!favourites?.length){
   this.el('p',!favourites?'Loading favourites…':favourites.length?'No saved favourite stations are available as search locations.':'No favourites saved.',choices);
   if(favourites?.length===0)this.el('p','To add one, tap a listed station and choose Add favourite in Station details.',temporary);
  }
  const areas=this.el('section','',page);areas.className='section-card location-monitors';
  const monitors=locationData?.monitors||this.monitorData?.monitors;
  this.el('h3','Area price monitors'+(monitors?' ('+monitors.length+')':''),areas);
  if(!monitors)this.el('p','Loading area price monitors…',areas);
  else if(!monitors.length)this.el('p','No area price monitors configured.',areas);
  else for(const monitor of monitors){
   const row=this.el('div','',areas);row.className='saved-place-item';
   this.el('span',monitor.name,row);
   this.el('span',this.catalog.presets.find(point=>point.id===monitor.origin)?.label||'Location unavailable',row).className='detail';
  }
  this.button('Manage area price monitors',areas,()=>{this.showSection('settings');this.editLocations.open=true;this.monitorSettings.open=true;});

  this.managementHelp=this.el('section','',page);this.managementHelp.hidden=true;
  this.buildTestLocations(page);
  this.installHelp(page,'locations');
  this.renderSavedPlacesManager();
 },
 renderSavedPlacesManager(){
  const parent=this.savedPlacesManager;if(!parent?.isConnected||!this.catalog)return;
  parent.replaceChildren();
  const places=this.catalog.presets.filter(p=>p.kind==='saved');
  if(this._hass?.user?.is_admin)this.button('Add place',parent,()=>this.managePlace('add'));
  if(!places.length)this.el('p','No saved places yet.',parent);
  for(const point of places){
   const row=this.el('div','',parent);row.className='saved-place-item location-management-row';this.el('span',point.label,row);
   if(this._hass?.user?.is_admin){
    const actions=this.el('div','',row);actions.className='place-actions';
    for(const [action,label]of [['edit','Edit'],['delete','Delete']]){
     const control=this.button(label,actions,()=>this.managePlace(action,point));
     control.setAttribute('aria-label',label+' place '+point.label);
    }
   }
  }
 },
 testLocationsKey(){return 'fpa.test-locations.v1.'+JSON.stringify([this.server,this.userId]);},
 validTestPoint(point){
  return point&&typeof point.id==='string'&&point.id.length<=100&&typeof point.label==='string'
   &&point.label.trim().length>0&&point.label.length<=80
   &&Number.isFinite(point.latitude)&&Math.abs(point.latitude)<=90
   &&Number.isFinite(point.longitude)&&Math.abs(point.longitude)<=180;
 },
 readTestLocations(){
  try{
   const saved=JSON.parse(localStorage.getItem(this.testLocationsKey()));
   if(Array.isArray(saved)&&saved.length<=50&&saved.every(point=>this.validTestPoint(point))
      &&new Set(saved.map(point=>point.id)).size===saved.length)return saved;
  }catch{/* Fall back to the shipped public points. */}
  return (this.catalog.test_locations||[]).filter(point=>this.validTestPoint(point));
 },
 buildTestLocations(parent,manage=false){
  const details=this.el(manage?'details':'section','',parent);details.className='section-card test-locations';
  this.el(manage?'summary':'h3','Test locations',details);
  const helpBar=this.el('div','',details);helpBar.className='category-toolbar';
  this.settingHelp(helpBar,details,'Test locations are temporary search origins stored for this Home Assistant user and browser. They do not move Home or request provider data. Manage them under Settings → Edit Locations → Test locations. Restore defaults replaces this browser’s test-location list after confirmation.');
  this.el('p','Search from a temporary test point. Your Home stays fixed. Test locations are saved for your Home Assistant user in this browser.',details);
  if(manage){
   const actions=this.el('div','',details);
   this.button('Add test location',actions,()=>this.editTestLocation());
   this.button('Restore defaults',actions,()=>this.editTestLocation(null,'restore'));
  }
  this.el('div','',details).className='test-location-list'+(manage?' test-location-management':'');
  if(manage)details.addEventListener('toggle',()=>{if(details.open)this.renderTestLocations();});
  this.renderTestLocations();
 },
 renderTestLocations(){
  const points=this.readTestLocations();
  for(const heading of this.shadowRoot.querySelectorAll('.test-locations > h3'))heading.textContent=`Test locations (${points.length})`;
  const select=this.shadowRoot.querySelector('.test-location-select');
  if(select){
   select.replaceChildren();
   this.option(select,'',points.length?'Choose location':'No test locations saved');
   select.disabled=!points.length;
   for(const point of points)this.option(select,point.id,point.label);
  }
  for(const list of this.shadowRoot.querySelectorAll('.test-location-list')){
   list.replaceChildren();
   if(!points.length)this.el('p','No test locations saved.',list);
   for(const point of points){
    const row=this.el('div','',list);row.className='test-location-row'+(list.classList.contains('test-location-management')?' location-management-row':'');
    this.rowAction(point.label,row,()=>this.useLocation('coordinates',{point,label:point.label}));
    if(list.classList.contains('test-location-management')){
     const actions=this.el('div','',row);actions.className='place-actions';
     for(const [action,label]of [['edit','Edit'],['delete','Delete']]){
     const button=this.button(label,actions,()=>this.editTestLocation(point,action));
     button.setAttribute('aria-label',label+' test location '+point.label);
    }}
   }
  }
 },
 editTestLocation(point=null,action='edit'){
  this.closePlaceEditor(false);
  const dialog=this.el('dialog','');dialog.className='place-editor navigation-dialog';
  const editor=this.placeEditor={dialog,user:this.userId,server:this.server,trigger:this.shadowRoot.activeElement};
  const title=this.el('h2',action==='restore'?'Restore default test locations':action==='delete'?'Delete test location':point?'Edit test location':'Add test location',dialog);
  title.id='fpa-test-location-title';dialog.setAttribute('aria-labelledby',title.id);
  const form=this.el('form','',dialog),fields={};
  let selectedPoint=point?{latitude:point.latitude,longitude:point.longitude}:null;
  const originalPoint=JSON.stringify(selectedPoint);
  editor.dirty=()=>action==='edit'&&(fields.label.value.trim()!==(point?.label||'').trim()||JSON.stringify(selectedPoint)!==originalPoint);
  let mapBox;
  if(action==='edit'){
   for(const [key,label,max]of [['label','Name',null]]){
    const input=this.el('input','',this.el('label',label,form));input.required=true;
    if(max){input.type='number';input.min=-max;input.max=max;input.step='any';}
    else input.maxLength=80;
    input.value=point?.[key]??'';fields[key]=input;
   }
   this.el('p','Pan or zoom, then tap the map or drag the marker to select this location.',form);
   mapBox=this.el('div','',form);mapBox.className='temporary-map';
  }else this.el('p',action==='restore'?'Replace this browser’s test locations with the built-in list?':point.label,form);
  const status=this.el('p','',form);status.setAttribute('role','status');
  if(mapBox)this.mapLocationTools(editor,form,status,location=>{
   selectedPoint={latitude:location[0],longitude:location[1]};
  });
  const save=this.el('button',action==='edit'?'Save':action==='restore'?'Restore defaults':'Delete',form);save.type='submit';editor.save=()=>form.requestSubmit();
  this.button('Cancel',form,()=>this.closePlaceEditor());
  form.addEventListener('submit',event=>{
   event.preventDefault();
   if(!this.currentEditor(editor))return;
   let points=this.readTestLocations();
   const index=points.findIndex(item=>item.id===point?.id);
   if(point&&(index<0||JSON.stringify(points[index])!==JSON.stringify(point))){
    status.textContent='This test location changed. Close this dialog and reopen it.';return;
   }
   if(action==='edit'){
    const draft={id:point?.id||'custom-'+crypto.getRandomValues(new Uint32Array(4)).join('-'),label:fields.label.value.trim(),
     latitude:selectedPoint?.latitude,longitude:selectedPoint?.longitude};
    if(!this.validTestPoint(draft)){status.textContent='Enter a name and choose a location on the map.';return;}
    if(index>=0)points[index]=draft;
    else if(points.length<50)points.push(draft);
    else{status.textContent='Delete a test location before adding another.';return;}
   }else if(action==='delete')points.splice(index,1);
   try{
    if(action==='restore')localStorage.removeItem(this.testLocationsKey());
    else localStorage.setItem(this.testLocationsKey(),JSON.stringify(points));
   }catch{status.textContent='This browser could not save test locations.';return;}
   const section=editor.trigger?.closest('.test-locations');
   this.closePlaceEditor(false);this.renderTestLocations();
   section?.querySelector('summary')?.focus();
  });
  dialog.addEventListener('cancel',event=>{event.preventDefault();this.closePlaceEditor();});
  dialog.showModal();
  if(mapBox){
   const seed=selectedPoint||{latitude:this._hass.config.latitude,longitude:this._hass.config.longitude};
   const load=async()=>{
    if(!this.currentEditor(editor))return;
    mapBox.replaceChildren();status.textContent='Loading Home Assistant map…';
    try{
     await this.loadTemporaryMap(editor,mapBox,seed,location=>{
      if(!this.currentEditor(editor))return;
      selectedPoint={latitude:location[0],longitude:location[1]};
      status.textContent='Location selected. Save to keep this test location.';
     });
     if(this.currentEditor(editor))status.textContent=selectedPoint?'Saved location shown. Move the marker to change it.':'Choose a location on the map.';
    }catch{
     if(!this.currentEditor(editor))return;
     status.textContent='The Home Assistant map could not load. Check your connection and try again.';
     this.button('Retry map',mapBox,load);
    }
   };
   load();
  }
 },
 temporaryPoint(){
  this.closePlaceEditor(false);const dialog=this.el('dialog','');dialog.className='place-editor navigation-dialog';
  const editor=this.placeEditor={dialog,user:this.userId,server:this.server,cancelled:false,trigger:this.shadowRoot.activeElement};
  const title=this.el('h2','Temporary map point',dialog);title.id='fpa-temporary-title';dialog.setAttribute('aria-labelledby',title.id);
  this.el('p','Pan or zoom, then tap the map to move the pin. This search location is temporary.',dialog);
  const status=this.el('p','Loading Home Assistant map…',dialog);status.setAttribute('role','status');
  const mapBox=this.el('div','',dialog);mapBox.className='temporary-map';
  const seed={latitude:this._hass.config.latitude,longitude:this._hass.config.longitude};
  let selected;
  editor.dirty=()=>!!selected;
  const use=this.button('Use this location',dialog,()=>{
   if(!selected)return;
   this.closePlaceEditor(false);this.useLocation('coordinates',{point:selected});
  });use.disabled=true;editor.save=()=>use.click();
  this.button('Cancel',dialog,()=>this.closePlaceEditor());dialog.addEventListener('cancel',e=>{e.preventDefault();this.closePlaceEditor();});
  const select=location=>{
   if(!this.currentEditor(editor)||!Array.isArray(location))return;
   const [latitude,longitude]=location;
   if(!Number.isFinite(latitude)||!Number.isFinite(longitude)||Math.abs(latitude)>90||Math.abs(longitude)>180)return;
   selected={latitude,longitude};use.disabled=false;
   status.textContent='Selected pin · '+this.presentation().number(latitude,4)+', '+this.presentation().number(longitude,4);
  };
  this.mapLocationTools(editor,dialog,status,select);
  dialog.showModal();
  const load=async()=>{
   status.textContent='Loading Home Assistant map…';mapBox.replaceChildren();
   try{await this.loadTemporaryMap(editor,mapBox,seed,select);}
   catch{
    if(!this.currentEditor(editor))return;
    mapBox.replaceChildren();status.textContent='The Home Assistant map could not load. Check your connection and try again.';
    this.button('Retry map',mapBox,load);return;
   }
   if(this.currentEditor(editor))status.textContent='Tap the map to choose a location.';
  };
  load();
 },
 mapLocationTools(editor,parent,status,select){
  const tools=this.el('div','',parent);tools.className='map-location-tools';
  const toolbar=this.el('div','',parent);toolbar.className='category-help-toolbar';
  const test=editor.dialog.querySelector('h2')?.textContent.includes('test location');
  this.settingHelp(toolbar,parent,(test?'Test locations let you view and search results from another point, including overlapping provider coverage near borders. The current Australian defaults are examples, not a geographical restriction. Your Home remains unchanged. Test locations are stored for this Home Assistant server and user in this browser. Add, edit or delete them under Settings > Edit Locations > Test locations. \n\n':'')+
   '- Select a point by tapping the displayed Home Assistant map or dragging its marker.\n- Search saved stations matches names and addresses in eligible locally saved source records. It selects a station point, not a general address or suburb. If it does not find the point you need, select another point manually on the map.\n- Current device location is a one-time, permission-based browser location fix. Secure access is required; GPS hardware and a mobile device are not required. An unavailable, old or imprecise fix leaves manual map selection available.\n\n'+
   (test?'Save keeps a new or edited test location. Delete removes only that test location. Back or Cancel asks whether to save, discard changes or continue editing. Saved changes must be confirmed before leaving.':'Use this location applies the point to the current search; it does not save a test location or change Home. Cancel or Back returns to the previous FPA context.'));
  const actions=editor.dialog.querySelector('.location-dialog-actions');if(actions)actions.prepend(toolbar);
  const input=this.el('input','',this.el('label','Search saved station names or addresses',tools));
  input.type='search';input.maxLength=120;
  const matches=this.el('div','',tools);
  let sequence=0;
  const choose=location=>{
   if(!this.currentEditor(editor)||!Array.isArray(location)||location.length!==2||
      !location.every(Number.isFinite)||Math.abs(location[0])>90||Math.abs(location[1])>180)return;
   select(location);
   const map=editor.map;
   if(map){map.locations=[{...map.locations[0],latitude:location[0],longitude:location[1]}];map.fitMarker?.('temporary');}
   status.textContent='Location selected. Check the marker before saving or using this point.';
  };
  const search=async()=>{
   const text=input.value.trim(),request=++sequence;
   matches.replaceChildren();
   if(text.length<2){status.textContent='Enter at least two characters.';return;}
   status.textContent='Searching saved station names and addresses…';
   try{
    const result=await this.api('lookup',{text});
    if(!this.currentEditor(editor)||request!==sequence)return;
    for(const row of result.matches||[]){
     if(!Number.isFinite(row.latitude)||!Number.isFinite(row.longitude))continue;
     this.button(row.label,matches,()=>choose([row.latitude,row.longitude]));
    }
    status.textContent=matches.children.length?
     (result.limited===true?`Showing ${matches.children.length} saved station ${matches.children.length===1?'match':'matches'}; more may exist. Refine your search or choose a station point and adjust the marker.`:'Choose a matching station point, then adjust the marker if needed.'):
     'No usable saved station matches. Try different words or choose a point on the map.';
   }catch{if(this.currentEditor(editor)&&request===sequence)status.textContent='Saved address search could not complete. Choose a point on the map or try again.';}
  };
  this.button('Find station',tools,search);
  input.addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();search();}});
  const device=this.button('Use current location',tools,()=>{
   if(!navigator.geolocation||!window.isSecureContext){status.textContent='Device location requires a secure connection. Choose a point on the map.';return;}
   status.textContent='Waiting for this device’s location permission…';
   navigator.geolocation.getCurrentPosition(position=>{
    if(!this.currentEditor(editor))return;
    const age=Date.now()-position.timestamp,maximumAccuracy=Number(this.radius.value)*1000/2;
    if(!Number.isFinite(maximumAccuracy)||maximumAccuracy<=0||!Number.isFinite(position.coords.accuracy)||position.coords.accuracy<0||position.coords.accuracy>maximumAccuracy||!Number.isFinite(age)||age<0||age>60000){
     status.textContent='The device location is too old or imprecise. Choose a point on the map or try again.';return;
    }
    choose([position.coords.latitude,position.coords.longitude]);
   },()=>{if(this.currentEditor(editor))status.textContent='Device location was denied or unavailable. Choose a point on the map.';},
   {maximumAge:0,timeout:15000,enableHighAccuracy:false});
  });
  device.disabled=!navigator.geolocation||!window.isSecureContext;
 },
 async loadTemporaryMap(editor,parent,seed,select){
  const editorTag='ha-locations-editor',selectorTag='ha-selector';
  let timeout;
  const load=async()=>{
   if(!customElements.get(editorTag)&&!customElements.get(selectorTag)&&window.loadCardHelpers){
    const helpers=await window.loadCardHelpers();
    await helpers.createCardElement({type:'map',entities:['zone.home']});
    await customElements.whenDefined('hui-map-card');
    await customElements.get('hui-map-card').getConfigElement();
   }
   if(!this.currentEditor(editor))return;
   if(!customElements.get(editorTag)){
    if(!customElements.get(selectorTag))throw Error('missing_location_selector');
    const loader=this.el(selectorTag,'',parent);
    loader.hidden=true;loader.hass=this._hass;loader.selector={location:{radius:false}};loader.value=seed;
    try{await customElements.whenDefined(editorTag);}finally{loader.remove();}
   }
  };
  try{
   await Promise.race([load(),new Promise((_,reject)=>{timeout=setTimeout(()=>reject(Error('map_load_timeout')),6000);})]);
  }finally{clearTimeout(timeout);}
  if(!this.currentEditor(editor))return;
  const map=this.el(editorTag,'',parent);map.className='native-map';map.hass=this._hass;
  editor.map=map;
  map.pinOnClick=true;map.autoFit=true;map.zoom=13;
  map.locations=[{id:'temporary',icon:'mdi:map-marker',location_editable:true,...seed}];
  map.addEventListener('location-updated',event=>{
   const location=event.detail?.location;
   if(!Array.isArray(location)||!location.every(Number.isFinite)||location.length!==2||Math.abs(location[0])>90||Math.abs(location[1])>180)return;
   map.locations=[{...map.locations[0],latitude:location[0],longitude:location[1]}];select(location);
  });
 },
 renderSources(sources,domains={}){
  if(!this.sources)return;this.lastSourceDomains=domains;
  const expanded=new Set([...this.sources.querySelectorAll('.source-advanced[open]')].map(node=>node.closest('[data-source-code]').dataset.sourceCode));
  const active=this.shadowRoot.activeElement;
  const activeCode=active?.closest('[data-source-code]')?.dataset.sourceCode;
  const activeControl=active?.matches('summary')?'summary':'button';
  const providerEditor=this.placeEditor?.action==='provider'?this.placeEditor:null;
  const editorCode=providerEditor?.trigger?.closest('[data-source-code]')?.dataset.sourceCode;
  if(!this.sources.querySelector('.context-help')){
   this.sources.setAttribute('aria-label','Manage sources');
   this.el('h2','Fuel price sources',this.sources);
   this.installHelp(this.sources,'sources',help=>{
    this.el('p','Source status shows saved prices, update settings and when another request may be allowed.',help);
    this.el('p','Under Manage updates, read and confirm the conditions in Connection & source use. Submit Routine updates separately to change acquisition. Provider permissions, request limits and waiting periods still apply.',help);
    this.el('p','Advanced shows technical status and the effective routine request allowance. Attributions lists source notices and terms.',help);
    this.el('div','',help).className='source-help-status';
   });
  }
  const helpStatus=this.sources.querySelector('.source-help-status');helpStatus.replaceChildren();
  const byExplanation=new Map();
  this.sources.querySelector('.status-grid')?.remove();
  const grid=this.el('div','',this.sources);grid.className='status-grid';
  for(const [code,d]of Object.entries(domains)){
   const card=this.el('article','',grid);card.className='section-card source-status';card.dataset.sourceCode=code;
   const name=this.catalog.provider_labels?.[code]||code;this.el('h3',name,card);
   const on=d.automatic_updates_configured===true;
   const bootstrap=d.nt_batch_progress;
   const flag=this.el('strong',on?'Updates are on':d.automatic_updates_configured===false?'Updates are off':'Update setting unavailable',card);flag.className=on?'updates-on':'updates-off';
   if(on&&d.recovery?.action==='hold'&&(!bootstrap||bootstrap.state==='published'))this.el('p','Acquisition on hold',card).className='source-error';
   const explanation=this.providerExplanation(d),availability=d.cache_state==='expired'?'Prices expired':d.cache_state==='missing'?'No accepted prices':d.requires_review?'Prices need attention':['acquired_cache','eligible_by_review_policy'].includes(d.cache_state)?'Eligible saved prices available':explanation.label;
   this.el('p',availability,card).className=d.requires_review?'source-error':'';
   const counts=new Intl.NumberFormat(this.presentation().locale);
   if(Number.isInteger(d.current_price_count))this.el('p',counts.format(d.current_price_count)+' current '+(d.current_price_count===1?'price':'prices'),card).className='source-price-count';
   if(d.delayed_price_count>0)this.el('p',counts.format(d.delayed_price_count)+(code==='VIC'?' delayed 24hr ':' delayed ')+(d.delayed_price_count===1?'price':'prices'),card).className='source-price-count source-delayed-count';
   if(bootstrap&&bootstrap.state!=='published')this.renderNtBootstrap(card,bootstrap,d.recovery,counts);
   if(code==='WA'){
    const review=({
     confirmation_required:'Confirm personal use under Connection & source use.',
     owner_review_required:'The Home Assistant owner changed. Review the saved confirmation.',
     review_unavailable:'The saved personal-use confirmation could not be verified. Check FPA diagnostics.',
    })[d.personal_use_status];
    if(review)this.el('p',review,card);
   }
   this.sourceTime(card,'Last successful download',d.acquisition_finished_at);
   if(d.recovery?.next_permitted_attempt&&['wait','ready'].includes(d.recovery.action)){
    this.sourceTime(card,'Next attempt',d.recovery.next_permitted_attempt);
    this.el('p','No earlier than this time; provider restrictions are checked again.',card).className='source-time';
   }
   if(!byExplanation.has(explanation.text))byExplanation.set(explanation.text,new Set());
   byExplanation.get(explanation.text).add(name);
   const controls=this.el('div','',card);controls.className='source-controls';
   const manage=this.button('Update management',controls,()=>this.openProviderOptions(code));manage.disabled=!this._hass?.user?.is_admin;
   const advanced=this.el('details','',controls);advanced.className='source-advanced';advanced.open=expanded.has(code);
   const summary=this.el('summary','Advanced',advanced);
   this.renderProviderFacts(advanced,d,code);
   const attribution=this.catalog.notice_presentation?.sources?.[code];
   if(attribution)this.renderNotices(advanced,this.sourceInformation({...attribution,source_links:attribution.links,notices:[]}));
   if(code===editorCode)providerEditor.trigger=manage;
   if(code===activeCode)(activeControl==='summary'?summary:manage).focus({preventScroll:true});
  }
  for(const [explanation,names]of byExplanation){
   const meaning=this.el('p','',helpStatus);this.el('strong',[...names].join(', ')+' · ',meaning);this.el('span',explanation,meaning);
  }
  if(!grid.children.length)this.el('p','Source status is loading. No provider request is triggered.',grid);
  const licences=this.sourceAttributionContent;
  licences.replaceChildren();
  this.el('p','Personal, non-commercial use in your own Home Assistant installation. No public or third-party fuel-data service. No government or provider endorsement is implied.',licences);
  for(const info of this.attributionGroups(sources.map(source=>this.sourceInformation(source))))this.renderNotices(licences,info);
 },
 sourceTime(parent,label,value){
  const line=this.el('p','',parent);line.className='source-time';this.el('span',label,line);
  if(FpaDateTime.parse(value))this.el('time',this.presentation().instant(value),line).dateTime=value;
  else this.el('span','Unavailable',line);
 },
 renderNtBootstrap(card,progress,recovery,format){
  const title={downloading:'Initial NT price download in progress',scheduled:'Initial NT price download scheduled',
   recovery_pending:'Initial NT price download interrupted',validation_hold:'Initial NT price download on hold',
   on_hold:'Initial NT price download on hold',published:'NT price catalogue published'}[progress.state];
  if(!title)return;
  const region=this.el('div','',card);region.className='nt-bootstrap';
  this.el('strong',title,region);
  if(Number.isInteger(progress.expected_price_batches)){
   const received=format.format(progress.received_price_batches),total=format.format(progress.expected_price_batches);
   this.el('p',`${received} of ${total} price ${progress.expected_price_batches===1?'batch':'batches'} received`,region);
  }
  const detail={
   downloading:'Eligible prices will appear once the complete catalogue has been validated.',
   scheduled:'Waiting for the next scheduled request. Eligible prices will appear once the complete catalogue has been validated.',
   recovery_pending:recovery?.state==='uncertain_request'?'Recovery pending. Review the recorded request before resuming.':
    progress.staged_cohort_expired?'The previous batch set expired. FPA will start a fresh set when the next request is permitted.':'Recovery pending. FPA will recheck when the next request is permitted.',
   validation_hold:'Review the response validation details before resuming.',
   on_hold:'Review the acquisition status before resuming.',
  }[progress.state];
  if(detail)this.el('p',detail,region);
 },
 renderProviderFacts(parent,d,code){
  const format=new Intl.NumberFormat(this.presentation().locale);
  const allowance=d.routine_request_allowance;
  const grant=d.grant_installed===true&&Number.isInteger(d.authorized_remaining)?format.format(d.authorized_remaining):null;
  const dl=this.el('dl','',parent);
  for(const [label,value]of [
   ['Saved prices',({acquired_cache:'Saved prices available',eligible_by_review_policy:'Saved prices available under the review policy',expired:'Previous prices expired',expired_acquisition:'Previous prices expired',missing:'Initial acquisition pending',empty:'The accepted response contains no eligible prices'})[d.cache_state]||null],
   ['Provider connection',({validated:'Access verified previously; current connection health may differ',saved:'Credentials saved; validation is a separate action',not_configured:'Connection setup is required',invalid_auth:'Provider access was rejected'})[d.credential_status]||null],
   ['FPA requests remaining (rolling 31 days)',allowance?`${format.format(allowance.remaining)} of ${format.format(allowance.limit)}`:null],
   ['Original test grant requests remaining',grant],
  ])if(value!==undefined&&value!==null){this.el('dt',label,dl);this.el('dd',String(value),dl);}
  if(allowance&&Number.isInteger(allowance.limit)&&allowance.limit>0&&Number.isInteger(allowance.remaining)&&allowance.remaining>=0&&allowance.remaining<=allowance.limit){
   const bar=this.el('progress','',parent);bar.max=allowance.limit;bar.value=allowance.remaining;
   bar.setAttribute('aria-label','FPA requests remaining');bar.className='source-allowance';
  }
  if(allowance&&['NSW','ACT','TAS'].includes(code))this.el('p','Shared allowance for NSW, ACT and TAS.',parent);
  if(allowance||grant!==null)this.el('p','FPA price acquisition frequency safeguards apply, along with any applicable provider allowance limits.',parent).className='source-allowance-note';
 },
 openProviderSetup(stage='country',selected=null){
  if(!this._hass?.user?.is_admin)return;
  this.closePlaceEditor(false);
  const dialog=this.el('dialog','');dialog.className='place-editor navigation-dialog provider-options provider-setup';
  const editor=this.placeEditor={dialog,user:this.userId,server:this.server,cancelled:false,trigger:this.shadowRoot.activeElement};
  const header=this.el('div','',dialog);header.className='provider-dialog-heading';
  const back=this.button('',header,()=>stage==='provider'?this.openProviderSetup():stage==='guide'?this.openProviderSetup('provider',selected.country):this.closePlaceEditor());
  this.decorateNavigation(back,'back','Back');
  const heading=this.el('h2',stage==='manage'?'Manage configured providers':stage==='country'?'Select country':stage==='provider'?'Select provider':selected.title,header);
  heading.id='fpa-setup-title';dialog.setAttribute('aria-labelledby',heading.id);
  this.settingHelp(header,dialog,stage==='manage'?
   'Choose an existing connection without selecting its country again. Update management opens its existing native options. Change credentials and authentication recovery use Home Assistant. Saving credentials does not establish usable prices.':
   'Choose the country whose fuel prices you want, regardless of where you live or where Home Assistant is located. Only registered providers with reviewed setup guidance appear. Follow the selected provider instructions, complete Home Assistant configuration, review source conditions and separately apply update settings. Then return to FPA to check readiness and Find fuel.');
  const body=this.el('div','',dialog);body.className='provider-setup-body';
  const providers=this.catalog.provider_setup||[];
  if(stage==='country'){
   this.el('p','Choose the country whose fuel prices you want to use.',body);
   const countries=[...new Set(providers.flatMap(p=>p.countries))].sort();
   let names;try{names=new Intl.DisplayNames([this.presentation().locale],{type:'region'});}catch{}
   for(const country of countries)this.rowAction(names?.of(country)||country,body,()=>this.openProviderSetup('provider',country));
   if(!countries.length)this.el('p','No configurable provider guidance is available. Open Home Assistant to check the installed integration.',body);
  }else if(stage==='provider'){
   for(const provider of providers.filter(p=>p.countries.includes(selected)))this.rowAction(provider.title,body,()=>this.openProviderSetup('guide',{...provider,country:selected}));
  }else if(stage==='manage'){
   const entries=this.catalog.provider_entries||[];
   for(const entry of entries){
    const provider=providers.find(p=>p.provider===entry.provider);
    const section=this.el('section','',body);section.className='section-card';
    this.el('h3',provider?.title||this.catalog.provider_labels?.[entry.provider]||entry.provider,section);
    if(provider)this.rowAction('Setup, credentials & readiness',section,()=>this.openProviderSetup('guide',{...provider,country:provider.countries[0]}));
    this.rowAction('Update management',section,()=>this.openProviderOptions(entry.provider));
   }
   if(!entries.length)this.el('p','No provider connections are configured. Select Add a provider to begin.',body);
   this.rowAction('Add a provider',body,()=>this.openProviderSetup());
  }else{
   const p=selected,d=p.defaults;
   this.el('p',p.coverage,body);this.el('p',p.mechanism,body);
   this.el('h3','Obtain access',body);this.el('p',p.access,body);
   for(const [label,url]of p.links){const link=this.link(label,url,this.el('p','',body));link.target='_blank';link.rel='noopener noreferrer';}
   this.el('h3','Configure in Home Assistant',body);
   this.el('p','A Home Assistant administrator is required. For the first provider: Settings > Devices & services > Add integration > Fuel Prices Atlas. For an additional provider: repeat Settings > Devices & services > Add integration > Fuel Prices Atlas and select the additional provider coverage.',body);
   this.el('p','Select the fuel-price country, select '+p.regions.join(' / ')+', then choose the provider connection setup action. This connector uses one connection for its listed coverage. If the connection already exists, use Manage configured providers.',body);
   if(p.credentials.length){
    this.el('p','Enter the issued values in the native Home Assistant fields below. All listed credential fields are required, have no default, and have no optional substitute.',body);
    const list=this.el('ul','',body);for(const field of p.credentials)this.el('li',field.label+' — your provider-issued '+field.label+'.',list);
   }else this.el('p','This connection has no credential fields. Continue to save the connection; no API credentials are needed.',body);
   this.el('p','After saving the first connection, add Fuel Prices Atlas again if prompted to complete Fuel Search preferences: select fuel, search radius and Home. HA Home remains fixed. Use the FPA sidebar entry to return here.',body);
   const addLink=this.link('Add Fuel Prices Atlas in Home Assistant','https://my.home-assistant.io/redirect/config_flow_start/?domain=fuel_prices_atlas',body);addLink.className='action';addLink.target='_blank';addLink.rel='noopener noreferrer';
   this.el('p','This official Home Assistant setup link opens the native Add integration flow. If the redirect is unavailable, use the manual Settings navigation above.',body);
   this.el('h3','Conditions and routine updates',body);
   this.el('p','Return to FPA > Settings > Manage sources > Update management for this provider. Read Connection & source use, follow the linked supplier conditions and confirm agreement where required. Cancel if you do not agree; this provider’s information remains unavailable without required acceptance. Other independently authorised providers continue to work. Source attribution and personal, non-commercial use in your own installation remain required.',body);
   this.el('p','Open Routine updates, review the fields and submit Continue to apply. Agreement alone does not enable updates. Any finite activation or provider authority must already be provisioned through the approved process; these screens cannot grant it.',body);
   const list=this.el('ul','',body);
   const fields=p.provider==='WA'?[['Enable routine updates','Off by default. On requests only authorised daily RSS updates; off pauses acquisition.'],['FPA rolling request limit',d.rolling_limit+' by default; 1–'+p.maximum_ceiling+' allowed within existing authority. This is a local 31-day reservation ceiling, not a provider quota.'],['Resume updates after reviewing the recorded hold','Off by default. Review the cause and recovery guidance first; this does not reset accounting.']]:[
    ['Enable routine updates','Off by default. On enables only separately authorised acquisition; off pauses acquisition. Eligible saved prices retain their expiry rules.'],
    ['Price update interval (minutes)',d.price_minutes+' by default; '+p.minimum_minutes+'–1440 allowed. Smaller values check more frequently, subject to provider restrictions.'],
    ['Catalogue update interval (hours)',d.catalogue_hours+' by default; 24–720 allowed. Controls reference refresh, not search-triggered requests.'],
    ['FPA rolling request limit',d.rolling_limit+' by default; 1–'+p.maximum_ceiling+' allowed within existing authority. Local 31-day safeguards count reservations, including unknown outcomes; this is not a provider account quota.'],
    ['Authorise one reviewed recovery attempt','Off by default. A recovery attempt retains all charges and remains subject to provider restrictions and cooldowns.']];
   for(const [label,text]of fields)this.el('li',label+' — '+text+' Required native settings use the current saved value when already configured.',list);
   if(p.provider==='WA')this.el('p','FuelWatch uses fixed daily scheduling; its form does not offer price or catalogue interval fields. It also has a separate explicit activation switch and personal-use confirmation; both must permit acquisition. RSS requests still follow existing limits, spacing and holds. The native form shows the current activation state.',body);
   this.el('p','Faster intervals do not override consent, provider permission, request spacing, server holds or existing accounting. Lowering a local limit restricts later dispatch without erasing charges or resetting recovery.',body);
   this.el('p','Review the rolling limit before the first Routine updates save: the initial authorised ceiling is retained. Increasing a later setting cannot replenish that authority. The separate API request limits section can impose a lower personal ceiling.',body);
   this.el('h3','Check readiness and first results',body);this.el('p',p.initial,body);
   const entry=this.catalog.provider_entries?.find(e=>e.provider===p.provider);
   this.el('p',entry?'Provider connection configured. Authentication, conditions, update authorisation and usable price availability must still be checked below.':'No configured connection is currently reported. Complete native setup, then return to FPA to refresh the connection catalogue.',body);
   const state=this.sourceDomains?.[p.provider];
   if(state){this.renderProviderFacts(body,state,p.provider);this.el('p',this.providerExplanation(state).text,body);if(state.nt_batch_progress)this.renderNtBootstrap(body,state.nt_batch_progress,state.recovery,new Intl.NumberFormat(this.presentation().locale));}
   this.el('p','Manage sources reports updates on/off, connection status, accepted saved prices, validation and publication progress, and actionable holds. HTTP success alone is not usable prices. Initial acquisition may be pending or data may await validation/publication; no completion time is promised. Review the last completed stage and recovery guidance for a fault. When eligible prices are available, use Find fuel and select a location, fuel and radius. Searches read eligible locally saved data and never request new provider prices.',body);
   if(entry)this.rowAction('Update management',body,()=>this.openProviderOptions(p.provider));
   this.el('h3','Change credentials or restore access',body);
   this.el('p',p.credentials.length?'Settings > Devices & services > Fuel Prices Atlas > the provider connection > its three-dot menu > Reconfigure. Replace the issued credentials in the masked fields and submit. For an authentication failure, use the Home Assistant Repairs/reauthentication prompt for that connection. Reauthentication and Reconfigure retain the existing connection identity; do not delete and recreate it to repair access. Saving does not prove successful live authentication. Return to Manage sources and review the reported state before any separately authorised acquisition.':'There are no personal credentials to change. Review this connection’s source conditions, activation and update status instead.',body);
   this.el('p','Never share personal credentials in review feedback, diagnostics or exported support messages.',body);
   this.rowAction('Find fuel',body,()=>{this.closePlaceEditor(false);this.showSection('find');});
  }
  this.link('Open Home Assistant integrations','/config/integrations/integration/fuel_prices_atlas',body).className='action';
  this.el('p','Native HA Add, Reconfigure and Repairs screens open in Home Assistant. Return using the Fuel Prices Atlas sidebar entry; revisit Manage configured providers to check the new state.',body);
  this.button('Close',dialog,()=>this.closePlaceEditor());dialog.addEventListener('cancel',e=>{e.preventDefault();this.closePlaceEditor();});dialog.showModal();
 },
 async openProviderOptions(code){
  if(!this._hass?.user?.is_admin)return;code=['ACT','TAS'].includes(code)?'NSW':code;
  this.closePlaceEditor(false);const dialog=this.el('dialog','');dialog.className='place-editor navigation-dialog provider-options';
  dialog.querySelector(':scope>.ha-exit')?.remove();
  const editor=this.placeEditor={dialog,user:this.userId,server:this.server,cancelled:false,trigger:this.shadowRoot.activeElement,action:'provider',busy:false,flow:null};
  const header=this.el('div','',dialog);header.className='provider-dialog-heading';
  const title=this.el('h2','Update management',header);title.id='fpa-provider-title';dialog.setAttribute('aria-labelledby',title.id);
  const guide=this.el('div','',dialog);guide.className='provider-dialog-help';guide.id='fpa-provider-guide';guide.hidden=true;
  editor.guide=guide;
  const help=this.button('',header,()=>{guide.hidden=!guide.hidden;help.setAttribute('aria-expanded',String(!guide.hidden));});
  help.classList.add('standard-help');this.icon('help',help);this.el('span','Help',help);editor.help=help;
  help.setAttribute('aria-expanded','false');help.setAttribute('aria-controls',guide.id);
  this.el('p',this.catalog.provider_labels?.[code]||code,dialog).className='provider-dialog-source';
  editor.body=this.el('div','',dialog);editor.message=this.el('p','',dialog);editor.message.setAttribute('role','status');
  editor.back=this.button('',header,()=>editor.atMenu?this.closePlaceEditor():this.restartProviderOptions(editor));
  header.prepend(editor.back);
  this.decorateNavigation(editor.back,'back','Back');editor.back.hidden=true;
  this.button('Cancel',dialog,()=>this.closePlaceEditor());dialog.addEventListener('cancel',e=>{e.preventDefault();this.closePlaceEditor();});dialog.showModal();
  const entry=this.catalog.provider_entries?.find(p=>p.provider===code);
  editor.providerCode=code;
  editor.endpoint=entry?'config/config_entries/options/flow':'config/config_entries/flow';
  editor.handler=entry?.entry_id||'fuel_prices_atlas';
  await this.startProviderFlow(editor);
 },
 async startProviderFlow(editor){
  editor.message.textContent='Opening provider options…';
  try{
   editor.flow=await this._hass.callApi('POST',editor.endpoint,{handler:editor.handler});
   if(this.currentEditor(editor))this.renderNativeProviderFlow(editor);else this.cancelEditorFlow(editor);
  }catch{if(this.currentEditor(editor))editor.message.textContent='Provider options could not open. Retry from Manage sources.';}
 },
 async restartProviderOptions(editor){
  if(editor.busy||editor.unconfirmed||!this.currentEditor(editor))return;
  editor.busy=true;
  const resume=Boolean(editor.flow?.description_placeholders?.review_prompt&&editor.routineDraft);
  if(!resume)editor.routineDraft=null;
  editor.back.hidden=true;
  editor.body.replaceChildren();
  await this.cancelEditorFlow(editor);
  if(!this.currentEditor(editor))return;
  editor.busy=false;
  await this.startProviderFlow(editor);
  if(!this.currentEditor(editor))return;
  if(resume&&editor.flow?.type==='menu'&&editor.flow.menu_options.includes('routine_updates'))
   await this.submitPlaceStep(editor,{next_step_id:'routine_updates'});
  if(this.currentEditor(editor))(editor.back.hidden?editor.body.querySelector('button'):editor.back)?.focus();
 },
 renderPlaceFlow(editor){if(editor.action==='provider')return this.renderNativeProviderFlow(editor);return old.renderPlaceFlow.call(this,editor);},
 renderNativeProviderFlow(editor){
  if(!this.currentEditor(editor))return;const flow=editor.flow,body=editor.body;body.replaceChildren();editor.message.textContent='';
  if(['create_entry','abort'].includes(flow.type)){editor.flow=null;this.closePlaceEditor(false);this.refreshSourceStatus();return;}
  editor.back.hidden=false;editor.atMenu=flow.type==='menu';
  if(flow.type==='menu'){
   editor.guide.replaceChildren();
   const options=this.el('ul','',editor.guide);
   const routine=this.el('li','Choose ',options);this.el('strong','Routine updates',routine);this.el('span',' to configure automatic acquisition, or',routine);
   const connection=this.el('li','',options);this.el('strong','Connection & source use',connection);this.el('span',' to review this connection and its supplier conditions.',connection);
   this.el('li','Back or Cancel returns to Manage sources.',options);
   const note=this.el('p','',editor.guide);this.el('strong','Note: ',note);this.el('span','Saving acceptance of provider conditions and enabling updates are two separate actions.',note);
   this.el('p','Provider permissions, FPA price acquisition safeguards, request spacing and holds always apply.',editor.guide);
   this.helpDocumentation(editor.guide,'PROVIDERS.md',true);
   editor.help?.setAttribute('aria-label','Help for Update management');
   this.el('p','Choose what to manage for this provider.',body);
   for(const step of flow.menu_options.filter(step=>step!=='routine_help')){
    const label=({routine_updates:'Routine updates',provider_details:'Connection & source use'})[step]||step.replaceAll('_',' ');
    this.rowAction(label,body,()=>this.submitPlaceStep(editor,{next_step_id:step}));
   }
   return;
  }
  if(flow.type!=='form'){editor.message.textContent='Continue using the native FPA integration options.';this.link('FPA integration','/config/integrations/integration/fuel_prices_atlas',body).className='action';return;}
  const copy=flow.description_placeholders||{};
  const waUse=flow.step_id==='wa_use';
  const confirming=waUse||flow.step_id==='provider_use';
  editor.guide?.replaceChildren();
  const guidance=flow.type==='menu'?'Choose Routine updates to configure acquisition, or Connection & source use to review this connection and its supplier conditions. Saving conditions acceptance and enabling updates are separate actions.':confirming?
   'Read the linked supplier conditions before agreeing. Confirm saves acceptance for this connection only. If you came from Routine updates, it returns to the unsaved draft: review and submit it separately. Otherwise it closes the saved confirmation. Cancel discards this unsaved confirmation. Other independently authorised providers continue to work.':
   ['routine_updates','wa_dormant'].includes(flow.step_id)?'Routine updates control automatic price collection. Turning updates off pauses collection; eligible saved prices retain their expiry rules.\n\n- The form shows current settings. Price intervals use minutes and catalogue intervals use hours where offered. FuelWatch follows its fixed daily schedule.\n- The rolling request limit is an FPA safeguard, not a provider account balance. Changing it preserves request accounting and recovery. Provider limits, spacing and holds still apply.\n- Restore defaults prepares an unsaved draft. Review it before saving.\n- Authorise a recovery attempt only after reviewing its cause and remaining restrictions.\n- Continue applies settings after required conditions are accepted. Back or Cancel discards this unsaved form.':
   'Review the configured connection and source-use instructions. Saving or replacing credentials is separate from validation, acquisition authorisation and usable price publication. Use Home Assistant Reconfigure or its authentication repair prompt to change access details.';
  this.helpProse(editor.guide,guidance);editor.help?.setAttribute('aria-label','Help for '+(confirming?'provider conditions':flow.step_id?.replaceAll('_',' ')||'Update management'));
  if(confirming)this.el('p',waUse?'A checked confirmation reflects a saved personal-use receipt for this connection and owner. A changed owner requires review.':'A checked confirmation reflects the active saved review. Applicable FPA provider reviews expire after one year and can be renewed here; supplier rights and any stop-use hold still apply.',editor.guide);
  this.helpDocumentation(editor.guide,'PROVIDERS.md',true);
  let estimateOutput=null;
  if(confirming){
   this.el('p','Please confirm your acceptance of '+(waUse?'WA FuelWatch':copy.provider||'the provider')+' conditions of use:',body);
   const conditions=this.el('ol','',body);
   if(waUse){
    this.el('li',copy.personal_use,conditions);
    this.el('li',copy.attribution,conditions);
   }else this.el('li',copy.conditions,conditions);
   const terms=waUse?copy.terms_url:copy.licence_url;
   if(terms){
    const link=this.link(waUse?'FuelWatch conditions':'Provider conditions',terms,body);
    link.target='_blank';link.rel='noopener noreferrer';
   }
   this.el('p',"Confirm that you agree to the supplier's conditions, or select Cancel if you do not. You can read the conditions by selecting the link above. Without acceptance, fuel station information from this provider is not available to you through this integration.",body);
   this.el('p',copy.review_prompt?'Confirm saves this connection’s acceptance and returns to your unsaved Routine updates draft. Review and submit Routine updates to apply it.':'Confirm saves acceptance for this connection. Configure and apply Routine updates separately; acceptance does not enable acquisition or establish usable prices.',body);
  }else{
   for(const key of ['permission_gap','credential_instruction','connection_help'])if(copy[key])this.el('p',copy[key],body);
   if(copy.default_price_minutes&&copy.default_catalogue_hours&&copy.default_rolling_limit)
    this.el('p',`Provider defaults: prices every ${copy.default_price_minutes} minutes; catalogue every ${copy.default_catalogue_hours} hours; local rolling limit ${copy.default_rolling_limit}. The form shows the saved values. Restore defaults prepares a draft to review and save; existing request accounting is retained.`,body);
   else if(copy.default_rolling_limit)this.el('p',`The default local rolling limit is ${copy.default_rolling_limit}. The form shows the saved value. Restore defaults prepares a draft to review and save; existing request accounting is retained.`,body);
   if(copy.estimate){const technical=this.el('details','',body);this.el('summary','Advanced request estimate',technical);estimateOutput=this.el('p',copy.estimate,technical);estimateOutput.setAttribute('role','status');}
  }
  const labels={price_minutes:'Price update interval (minutes)',catalogue_hours:'Catalogue update interval (hours)',rolling_limit:'FPA rolling request limit',resume_after_review:'Authorise one reviewed recovery attempt',enabled:'Enable routine updates'};
  const fieldLabel=field=>confirming&&field.name==='acknowledge'?'I agree to comply with supplier terms and conditions':labels[field.name]||field.name.replaceAll('_',' ');
  const fieldHelper=field=>({price_minutes:'Minimum time between routine price checks, subject to provider limits and existing authority.',catalogue_hours:'Minimum time between station catalogue checks. Searches use saved records.',rolling_limit:'Local FPA request ceiling for the rolling window. This does not report or replenish a provider account quota.',resume_after_review:'Authorise one attempt only after review. Existing charges, cooldowns, quotas and provider restrictions remain in force.',enabled:'Disabling updates pauses price collection. Eligible saved prices keep their existing expiry rules.'})[field.name]||'';
  const visibleSchema=(flow.data_schema||[]).filter(field=>field.name!=='restore_defaults');
  const values={};
  for(const field of visibleSchema)if(field.default!==undefined||field.description?.suggested_value!==undefined)values[field.name]=field.default??field.description.suggested_value;
  if(['routine_updates','wa_dormant'].includes(flow.step_id)&&editor.routineDraft){
   for(const field of visibleSchema)if(Object.hasOwn(editor.routineDraft,field.name))values[field.name]=editor.routineDraft[field.name];
   editor.routineDraft=null;
  }
  let estimateSequence=0,estimateTimer=null,lastEstimate=JSON.stringify(values);
  const updateEstimate=()=>{
   if(!estimateOutput||!['routine_updates','wa_dormant'].includes(flow.step_id))return;
   const snapshot=JSON.stringify(values);if(snapshot===lastEstimate)return;lastEstimate=snapshot;
   const sequence=++estimateSequence;clearTimeout(estimateTimer);
   estimateTimer=setTimeout(async()=>{
    if(!this.currentEditor(editor)||!estimateOutput.isConnected)return;
    try{
     const result=await this._hass.callApi('POST','fuel_prices_atlas/request_safety',
      {operation:'estimate',provider:editor.providerCode,settings:JSON.parse(snapshot)});
     if(typeof result?.estimate!=='string')throw Error('estimate_unavailable');
     if(this.currentEditor(editor)&&estimateOutput.isConnected&&sequence===estimateSequence)estimateOutput.textContent=result.estimate;
    }catch{if(this.currentEditor(editor)&&estimateOutput.isConnected&&sequence===estimateSequence)estimateOutput.textContent='Estimate unavailable. Check the settings and connection, then try again.';}
   },300);
  };
  let nativeForm=null;
  if(customElements.get('ha-form')){const form=nativeForm=this.el('ha-form','',body);form.hass=this._hass;form.schema=visibleSchema;form.computeLabel=fieldLabel;form.computeHelper=fieldHelper;form.data=values;form.addEventListener('value-changed',e=>{Object.assign(values,e.detail.value);updateEstimate();});}
  else for(const field of visibleSchema){
   const label=this.el('label',fieldLabel(field),body),selector=field.selector||{};
   if(fieldHelper(field))this.el('small',fieldHelper(field),label);
   if(selector.select||field.type==='select'){
    const input=this.el('select','',label);input.multiple=selector.select?.multiple===true;
    for(const option of selector.select?.options||field.options||[]){const [id,caption]=Array.isArray(option)?option:[typeof option==='object'?option.value:option,typeof option==='object'?option.label:option];this.option(input,String(id),String(caption));}
    for(const option of input.options)option.selected=input.multiple?(values[field.name]||[]).includes(option.value):option.value===String(values[field.name]);
    input.addEventListener('change',()=>{values[field.name]=input.multiple?[...input.selectedOptions].map(o=>o.value):input.value;updateEstimate();});
   }else{const input=this.el('input','',label);input.type=selector.boolean||field.type==='boolean'?'checkbox':selector.number||['integer','float','number'].includes(field.type)?'number':selector.text?.type==='password'?'password':'text';input.required=field.required===true;
    if(input.type==='checkbox'){label.className='provider-checkbox';input.checked=values[field.name]===true;label.prepend(input);}else input.value=values[field.name]??'';
    input.addEventListener('input',()=>{values[field.name]=input.type==='checkbox'?input.checked:input.type==='number'?Number(input.value):input.value;updateEstimate();});
   }
   const control=label.querySelector('input,select'),helper=label.querySelector('small');
   control.setAttribute('aria-label',fieldLabel(field));
   if(helper){helper.id='fpa-provider-helper-'+field.name;control.setAttribute('aria-describedby',helper.id);}
  }
  if(nativeForm&&['routine_updates','wa_dormant'].includes(flow.step_id)&&/^\d+$/.test(copy.default_rolling_limit||'')){
   this.button('Restore defaults',body,()=>{
    const advanced={...(values.advanced||{}),rolling_limit:Number(copy.default_rolling_limit),resume_after_review:false};
    if(/^\d+$/.test(copy.default_catalogue_hours||''))advanced.catalogue_hours=Number(copy.default_catalogue_hours);
    values.advanced=advanced;
    if(/^\d+$/.test(copy.default_price_minutes||'')&&Object.hasOwn(values,'price_minutes'))values.price_minutes=Number(copy.default_price_minutes);
    nativeForm.data={...values,advanced:{...advanced}};updateEstimate();
   });
   this.el('p','Defaults are a draft until you save. Existing accounting and provider restrictions remain in force.',body).className='detail';
  }
  // HA forms carry native selectors and validation. No credentials are saved
  // to browser storage, diagnostic exports or another FPA preference store.
  this.button(confirming?'Confirm':'Continue',body,()=>{
   if(['routine_updates','wa_dormant'].includes(flow.step_id))editor.routineDraft={...values};
   this.submitPlaceStep(editor,values);
  });
  if(Object.keys(flow.errors||{}).length)editor.message.textContent=({
   wa_enable_confirmation_required:'Open Connection & source use and confirm the conditions before enabling updates.',
   provider_use_confirmation_required:'Select I agree to comply with supplier terms and conditions, then Confirm.',
   provider_use_save_failed:'The confirmation could not be verified. Check Home Assistant storage and FPA diagnostics.',
  })[flow.errors.base]||'Check the native options and try again.';
 },
 rowAction(label,parent,action){
  const button=this.button(label,parent,action);
  button.classList.add('row-action');
  this.icon('chevron',button);
  return button;
 },
 providerSummaryState(item){
  if(item.active_hold||item.runtime_error||item.operator_intervention_required)return 'Needs attention';
  if(item.updates_configured===false)return 'Automatic updates off';
  if(item.nt_batch_progress?.reference_staged)return 'Preparing prices';
  if(item.updates_configured===true&&['ready','wait'].includes(item.recovery_action)&&/remain (available|eligible)/.test(item.data_impact||''))return 'Operational';
  return 'Status unavailable';
 },
 renderProviderSummary(parent,item){
  const info=this.el('dl','',parent);info.className='provider-summary';
  const add=(name,value)=>{this.el('dt',name,info);this.el('dd',value,info);};
  add('Automatic updates',item.updates_configured===true?'Enabled':item.updates_configured===false?'Off':'Unknown');
  add('Fuel prices',/remain (available|eligible)/.test(item.data_impact||'')?'Available':item.data_impact||'Availability unknown');
  // A permission boundary is not a promised scheduled execution time.
  if(item.next_permitted_attempt)add('Updates eligible from',this.presentation().instant(item.next_permitted_attempt));
  if(Number.isFinite(item.validation?.published_observations))add('Last published price records',this.presentation().number(item.validation.published_observations,0));
  if(this.providerSummaryState(item)==='Needs attention'){
   this.el('p',item.explanation||'Provider state needs review.',parent).className='error';
   if(item.next_action)this.el('p',item.next_action,parent);
  }
 },
 supportUpdateLines(item){
  const mode=item.updates_configured===true?'Routine updates configured.':item.updates_configured===false?'Routine updates off.':null;
  const permission=item.acquisition_permitted===true?'A request is currently permitted.':
   item.updates_configured&&item.acquisition_permitted===false?
    (item.recovery_action==='wait'?'A new request is waiting for its permitted time.':
     item.recovery_action==='hold'?'A new request is on hold.':'A new request is not currently permitted; review the recorded reason.'):null;
  const date=item.next_permitted_attempt?`Next permitted attempt: ${this.presentation().instant(item.next_permitted_attempt)}.`:
   item.next_evaluation_at?`Next eligibility check: ${this.presentation().instant(item.next_evaluation_at)}.`:null;
  const acquisition=item.last_verified_acquisition;
  const evidence=acquisition?.http_status?`Latest reservation recorded HTTP ${acquisition.http_status}.`:null;
  const validation=item.validation;
  const counts=validation?.rejected_records>0?`Validation excluded ${validation.rejected_records} observations. ${validation.published_observations??0} were published.`:null;
  const cause=validation?.issue_counts?.unmatched_or_rejected_station>0?'Some prices had no matching station in the saved catalogue.':null;
  const replay=item.local_replay?`Local replay published ${item.local_replay.published_observations} observations from the retained response.`:null;
  const progress=item.recovery_attempts_used>0?`${item.recovery_attempts_used} recovery attempts used. ${item.recovery_attempts_remaining} remain for this episode.`:null;
  return [mode,permission,item.explanation,item.last_verified_stage_explanation,evidence,counts,cause,replay,item.data_impact,progress,date,item.next_action].filter(Boolean);
 },
 renderSupportDetails(parent,value,depth=0){
  if(value===null||typeof value!=='object'){this.el('span',value===null?'Unavailable':String(value),parent);return;}
  if(depth>=4){this.el('span','Further details are in the downloaded report.',parent);return;}
  const entries=Object.entries(value);if(!entries.length){this.el('span','None recorded',parent);return;}
  const list=this.el('dl','',parent);list.className='provider-summary';
  for(const [key,item]of entries.slice(0,40)){
   this.el('dt',key==='acquisition_age_seconds'?'acquisition age':key.replaceAll('_',' '),list);const detail=this.el('dd','',list);
   this.renderSupportDetails(detail,item,depth+1);
  }
  if(entries.length>40)this.el('p','Additional details are in the downloaded report.',parent);
 },
 buildCheckpointReview(parent){
  const section=this.el('details','',parent);section.className='checkpoint-review';
  this.el('summary','Storage checkpoint review',section);
  const help=this.el('div','',section);help.className='category-toolbar';
  this.settingHelp(help,section,'Review one provider at a time. Check pending requests or holds and verify a restorable backup before a separately authorised activation. The current review becomes invalid if the journal or saved bodies change. Routine housekeeping and accumulated legacy retirement have separate authorities. If the outcome is unavailable, review the current status before taking another action.','DIAGNOSTICS_AND_SUPPORT.md');
  this.el('p','Review one configured provider at a time. Activation requires separate approval for that provider, a verified backup and a recovery plan. This does not authorise removal of accumulated legacy data.',section);
  const select=this.el('select','',this.el('label','Provider',section));
  select.setAttribute('aria-label','Provider');
  this.option(select,'','Load providers first');select.disabled=true;
  const status=this.el('p','Load providers to begin.',section);status.setAttribute('role','status');
  const output=this.el('div','',section);let serial=0,busy=false,review=null;
  const valid=(seq,user,server)=>seq===serial&&user===this.userId&&server===this.server&&section.isConnected&&section.open;
  const invalidate=()=>{serial++;review=null;output.replaceChildren();};
  section.addEventListener('toggle',()=>{if(!section.open)invalidate();});
  select.addEventListener('change',invalidate);
  const load=this.button('Load providers',section,async()=>{
   if(busy)return;busy=true;load.disabled=true;invalidate();const seq=serial,user=this.userId,server=this.server;
   try{
    const result=await this._hass.callApi('POST','fuel_prices_atlas/request_safety',{operation:'storage_inventory'});
    if(!valid(seq,user,server))return;
    select.replaceChildren();this.option(select,'','Choose provider');
    for(const item of result.providers||[])if(typeof item.provider==='string')this.option(select,item.provider,item.provider==='NSW'?'NSW / ACT / TAS (shared)':item.provider);
    select.disabled=select.options.length<2;status.textContent=select.disabled?'No configured provider journals are available.':'Choose a provider, then review its checkpoint.';
   }catch{if(valid(seq,user,server))status.textContent='Provider journals could not be read.';}
   finally{busy=false;load.disabled=false;}
  });
  const preview=this.button('Review checkpoint',section,async()=>{
   if(busy||!select.value)return;busy=true;preview.disabled=true;invalidate();const seq=serial,user=this.userId,server=this.server,provider=select.value;
   try{
    const result=await this._hass.callApi('POST','fuel_prices_atlas/request_safety',{operation:'storage_preview',provider});
    if(!valid(seq,user,server)||select.value!==provider)return;
    const item=result.storage_preview;
    if(!item||item.provider!==provider||!['legacy','activation_incomplete','active'].includes(item.state))throw Error('invalid_preview');
    status.textContent=item.state==='active'?(item.routine_housekeeping_authorised?'Checkpoint is active; routine housekeeping is authorised.':'Checkpoint is active; routine housekeeping is not yet authorised.'):'Checkpoint status: '+(item.state==='legacy'?'not activated':'activation incomplete')+'.';
    this.el('p',`${item.pending} pending requests · ${item.hold?'a hold requires review':'no hold recorded'}.`,output);
    this.el('p',item.legacy_retirement_marker===true?'Legacy retirement marker present: automatic legacy deletion is held; journal compaction is controlled separately. Review the marker and storage before proceeding.':item.legacy_retirement_marker===false?'Legacy retirement marker absent: accumulated legacy retirement is not authorised by this marker.':'Legacy retirement marker status unavailable.',output);
    if(item.legacy_retirement_marker===true&&item.state!=='active')this.el('p','Checkpoint activation is held while this legacy marker is present. Review its effects and the separate legacy-retirement approval before any live operation.',output);
    this.el('p',item.recurring_body_marker===true?'Separate recurring-body marker present.':item.recurring_body_marker===false?'Separate recurring-body marker absent.':'Separate recurring-body marker status unavailable.',output);
    if(item.eligible_to_review===true&&typeof item.review_token==='string'){
     review={provider,token:item.review_token};
     const label=this.el('label','',output),confirmed=this.el('input','',label);confirmed.type='checkbox';
     this.el('span',' I have separately authorised this provider’s live checkpoint operation and verified its backup and recovery plan.',label);
     const activate=this.button(item.state==='active'?'Enable routine housekeeping':'Activate checkpoint',output,async()=>{
      if(busy||!confirmed.checked||!review)return;busy=true;activate.disabled=true;const checked=review,actionSerial=serial;
      if(!valid(actionSerial,user,server)){invalidate();busy=false;status.textContent='The user or connection changed. Review the checkpoint again.';return;}
      confirmed.disabled=true;status.textContent='Activating checkpoint…';
      try{
       const response=await this._hass.callApi('POST','fuel_prices_atlas/request_safety',{operation:'storage_activate',provider:checked.provider,review_token:checked.token});
       if(!valid(actionSerial,user,server))return;
       output.replaceChildren();review=null;
       const result=response.storage_preview;
       status.textContent=result?.state==='active'?
        (result.legacy_retirement_marker===true?'Checkpoint is active; legacy deletion is held and journal compaction can continue.':result.legacy_retirement_marker===false&&result.routine_housekeeping_authorised===true?'Checkpoint is active; routine housekeeping is authorised. Accumulated legacy retirement remains separately controlled.':'Checkpoint is active; routine housekeeping was not confirmed. Review before proceeding.'):
        'Operation outcome unavailable; review the checkpoint again.';
      }catch{if(valid(actionSerial,user,server)){review=null;output.replaceChildren();status.textContent='Checkpoint was not confirmed. Review its current status before trying again.';}}
      finally{busy=false;}
     });
     activate.disabled=true;confirmed.addEventListener('change',()=>{activate.disabled=!confirmed.checked;});
    }
   }catch{if(valid(seq,user,server))status.textContent='Checkpoint review is unavailable for this provider.';}
   finally{busy=false;preview.disabled=false;}
  });
 },
 buildSupportCentre(parent){
  const centre=this.el('section','',parent);centre.className='support-centre section-card';
  if(this._hass?.user?.is_admin){
   this.buildCheckpointReview(centre);
   const settings=this.el('details','',centre);settings.className='notification-preferences';this.el('summary','Notification preferences',settings);
   const body=this.el('div','',settings),status=this.el('p','Open to load notification preferences.',body);status.setAttribute('role','status');
   let loaded=false,loadingPreferences=false;
   settings.addEventListener('toggle',async()=>{
    if(!settings.open||loaded||loadingPreferences)return;
    loadingPreferences=true;
    status.textContent='Loading notification preferences.';
    try{
     const result=await this.api('issues');if(!settings.isConnected)return;
     const preferences=result.preferences;loaded=true;
     const enabled=this.el('input','',this.el('label','Native HA notifications',body));enabled.type='checkbox';enabled.checked=preferences.notifications;
     const reminder=this.el('select','',this.el('label','Reminder interval',body));
     for(const [value,label]of [[0,'Only new faults'],[60,'Every hour'],[1440,'Every day']])this.option(reminder,String(value),label);
     reminder.value=String(preferences.reminder_minutes);
     this.button('Save notification preferences',body,async()=>{
      try{await this.api('issue_action',{preferences:{notifications:enabled.checked,reminder_minutes:Number(reminder.value)}});status.textContent='Notification preferences saved.';}
      catch{status.textContent='Notification preferences could not be saved.';}
     });
     status.textContent='Notification preferences affect alerts, not the underlying issue.';
    }catch{status.textContent='Notification preferences unavailable. Close and reopen to retry.';}
    finally{loadingPreferences=false;}
   });
  }
  const overview=this.el('div','',centre);
  const categories=['FPA health & performance','Provider API activity','Cache & data quality','Background updates & recovery','Integration & environment','Troubleshooting & support'];const boxes=[];
  for(const title of categories){const d=this.el('details','',centre);this.el('summary',title,d);boxes.push(this.el('div','',d));}
  const status=this.el('p','Open the centre to read a sanitised snapshot. Missing measurements are labelled unavailable.',centre);status.setAttribute('role','status');let value=null,loading=false;
  const names={NSW:'New South Wales',ACT:'Australian Capital Territory',TAS:'Tasmania',QLD:'Queensland',VIC:'Victoria',WA:'Western Australia',NT:'Northern Territory'};
  const activeLines=()=>Object.entries(value?.background_updates_recovery||{}).filter(([,item])=>item.active_hold);
  const render=()=>{
   overview.replaceChildren();
   for(const [source,item] of activeLines()){
    this.el('h3',`${names[source]||source} needs attention`,overview);
    for(const line of this.supportUpdateLines(item))this.el('p',line,overview);
   }
   const keys=['health_performance','provider_api_activity','cache_data_quality','background_updates_recovery','integration_environment','troubleshooting_support'];
   keys.forEach((key,i)=>{
    const box=boxes[i],data=value[key]||{};box.replaceChildren();
    if(key==='background_updates_recovery'){
     const shown=new Set();
     for(const provider of this.catalog.provider_setup||[]){
      const regions=(provider.regions||[]).filter(source=>data[source]);if(regions.length<2)continue;
      const same=regions.every(source=>JSON.stringify(data[source])===JSON.stringify(data[regions[0]]));
      this.el('h4',provider.title+(same?' — '+this.providerSummaryState(data[regions[0]]):''),box);
      this.el('p',regions.map(source=>names[source]||source).join(', ')+' · shared connection',box);
      if(same)this.renderProviderSummary(box,data[regions[0]]);
      else for(const source of regions){this.el('h5',(names[source]||source)+' — '+this.providerSummaryState(data[source]),box);this.renderProviderSummary(box,data[source]);}
      for(const source of regions)shown.add(source);
     }
     for(const [source,item] of Object.entries(data))if(!shown.has(source)){
      this.el('h4',(names[source]||source)+' — '+this.providerSummaryState(item),box);this.renderProviderSummary(box,item);
     }
    }
    if(key==='provider_api_activity')this.sectionLink('View Provider API activity in Stats','stats',box);
    if(key==='health_performance')this.el('p','Setup timings measure elapsed work and waits. Some stages are part of larger stages. Event-loop lag was not measured.',box);
    const details=this.el('details','',box);this.el('summary',categories[i]+' details',details);
    this.renderSupportDetails(details,this.presentation().diagnostics(data));
   });
  };
  const load=async(profile=false)=>{if(loading)return;loading=true;try{const result=await this.api('support',{profile});if(!centre.isConnected)return;value=result;render();status.textContent='Sanitised snapshot ready. No provider request was made.';}catch{status.textContent='Support snapshot unavailable.';}finally{loading=false;}};
  parent.addEventListener('toggle',()=>{if(parent.open&&!value)load();});
  this.button('Copy support summary',centre,async()=>{if(!value)await load();if(!value)return;try{await navigator.clipboard.writeText(JSON.stringify(value,null,2));status.textContent='Sanitised support summary copied.';}catch{status.textContent='Clipboard unavailable. Use Download sanitised diagnostics.';}});
  this.button('Download sanitised diagnostics',centre,async()=>{if(!value)await load();if(!value)return;const summaries=activeLines().map(([source,item])=>[names[source]||source,...this.supportUpdateLines(item)].join('\n'));const text=['Fuel Prices Atlas support report',...summaries,'Technical details',JSON.stringify(value,null,2)].join('\n\n');for(const [name,mime,data]of [['fpa-support.json','application/json',JSON.stringify(value,null,2)],['fpa-support.txt','text/plain',text]]){const url=URL.createObjectURL(new Blob([data],{type:mime})),a=this.link(name,url,centre);a.download=name;a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}status.textContent='Sanitised JSON and text downloads prepared.';});
  this.button('Measure cached-data performance',centre,()=>load(true));
  const errors=this.el('input','',this.el('label','Filter diagnostic error categories',centre));errors.type='search';errors.placeholder='Provider or category';errors.setAttribute('aria-label','Filter safe error categories');
  const filtered=this.el('p','',centre);filtered.setAttribute('role','status');errors.addEventListener('input',()=>{const term=errors.value.toLowerCase(),items=value?.troubleshooting_support?.recent_safe_errors||[];const selected=items.filter(e=>(e.provider+' '+e.category).toLowerCase().includes(term));filtered.textContent=selected.length?selected.map(e=>e.provider+': '+e.category).join(' · '):'No matching safe error categories.';});
  const links=this.el('nav','',centre);links.className='support-links';links.setAttribute('aria-label','Support resources');
  this.link('Home Assistant logs','/config/logs',links);this.link('Documentation','https://github.com/LoznOz/fuel-prices-atlas/blob/main/docs/user/DIAGNOSTICS_AND_SUPPORT.md',links);this.link('Report an issue','https://github.com/LoznOz/fuel-prices-atlas/issues',links);
  this.el('p','Review diagnostics before sharing; never include credentials, private provider responses or backups. No guaranteed support response is offered.',centre);
 }
 });
}
const FPA_ATLAS_STYLE=`
.support-links{display:flex;flex-wrap:wrap;gap:12px;margin-block:16px}.support-links a{padding:8px 0}.provider-summary{display:grid;grid-template-columns:minmax(9em,auto) 1fr;gap:6px 14px}.provider-summary dd{margin:0}.search-order button[aria-pressed=true]{position:relative;z-index:1;border:2px solid var(--accent-ink);border-radius:9px}.location-dialog-actions{display:flex;justify-content:flex-end;align-items:center;gap:8px;margin-bottom:12px}.place-editor .temporary-map{margin-block:8px}.place-editor .map-location-tools{margin-block:8px}
@media(max-width:600px){.support-centre .provider-summary{display:block}.support-centre .provider-summary dd{margin:0 0 8px 12px;overflow-wrap:anywhere}}

.category-help-toolbar{display:flex;justify-content:flex-end;min-height:44px}
#locations .saved-places,#locations .location-alternatives,#locations .test-locations{max-width:720px;padding:12px;box-sizing:border-box}
#find .search>form{display:flex;flex-wrap:wrap;align-items:end;gap:12px}
#find .search>form>label{flex:1 1 160px;max-width:100%;min-width:0}
#find .search>form>label:has(.test-location-select),#find .search>form>label:has(.search-location-colour){flex:2 1 220px}
#find .search>form>button[type=submit]{flex:0 0 auto;margin:0;min-height:44px}
#find .search>form>.advanced{flex-basis:100%}
.station-address{overflow-wrap:anywhere;line-height:1.5}.address-region{display:inline-block;max-width:100%;vertical-align:top}
.source-terms-link{display:inline-block;margin-inline-end:.75em}
.issue-bell[hidden]{display:none!important}.issue-bell{min-width:44px;min-height:44px;margin-inline:8px;font-size:1rem}.issue-bell[data-severity=warning]{color:var(--fpa-amber,#a65000)}.issue-bell[data-severity=error]{color:#c62828}.search-issue,.operational-issue{padding:12px;margin-block:8px;border-inline-start:4px solid #a65000;line-height:1.5;max-width:75ch}.search-issue[data-severity=error],.operational-issue[data-severity=error]{border-color:#c62828}.operational-issue button{margin:4px}.issue-dialog{max-width:850px}.issue-dialog input[type=checkbox],.notification-preferences input[type=checkbox]{flex:none;width:20px;height:20px;min-height:20px;padding:0}.map-location-tools{display:flex;flex-wrap:wrap;gap:8px;margin-block:12px}.map-location-tools label{flex:1 1 240px}.map-location-tools>div{flex-basis:100%}
:host [hidden],.notice:empty,.error:empty,.detail:empty,.end:empty{display:none!important}
#overview{max-width:none}
.overview-results,.results{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(var(--station-min,230px),100%),1fr));gap:8px;align-items:stretch}
.overview-results>.compact-station,.results .compact-station{position:relative;display:flex;flex-direction:column;align-self:stretch;justify-content:space-between;gap:10px;min-width:0;padding:9px;border:1px solid var(--station-border);border-radius:10px;background:var(--station-surface);user-select:none;-webkit-user-select:none;-webkit-touch-callout:none;container-type:inline-size}
.sections{display:flex;flex-wrap:wrap;justify-content:center}
.sections a{flex:0 1 12rem;box-sizing:border-box}
.station-grid-entry{display:flex;flex-direction:column;min-width:0}
.station-grid-entry .compact-station{flex:1}
.station-grid-label{margin:0 0 4px;font-weight:700;overflow-wrap:anywhere}
.compact-station.home-jurisdiction{--station-border:#279549}
.search-location-colour{color:var(--custom-search-location,var(--ink))}
.search-fuel-colour{color:var(--custom-search-fuel,#266638)}
.search-radius-colour{color:var(--custom-search-radius,#9b4705)}
@media(prefers-color-scheme:dark){.search-fuel-colour{color:var(--custom-search-fuel,#a7edac)}.search-radius-colour{color:var(--custom-search-radius,#ffb36b)}}
.favourite-view-hidden{display:none!important}
.settings-category>summary{min-height:44px;align-content:center;cursor:pointer;font-weight:700}
.stats-section{margin-block:16px 24px}
.storage-table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:.9rem}.storage-table th,.storage-table td{padding:8px 4px;text-align:start;vertical-align:top;overflow-wrap:anywhere;border-bottom:1px solid var(--line)}
.appearance-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(220px,100%),1fr));gap:8px}
.appearance-fields label{display:flex;align-items:center;flex-wrap:wrap;gap:7px}
.appearance-fields input[type=color]{width:40px;height:34px;padding:2px}
.temporary-map .native-map{display:block;height:min(360px,48vh);min-height:190px}
.history-graph svg{width:100%;max-height:280px;color:var(--ink)}
.history-graph svg text{font-size:12px}
.history-choices,.stats-filters{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px}
.history-choices label,.stats-filters label{display:inline-flex;gap:8px;align-items:center;min-height:44px}
.stats-filters select{background-color:var(--surface);color:var(--ink)}
.history-choices input[type=checkbox],.stats-filters input[type=checkbox]{width:1rem;height:1rem;min-height:0;padding:0}
:host{--station-surface:color-mix(in srgb,var(--surface) 96%,#22a5b2);--station-border:color-mix(in srgb,var(--line) 45%,#3d9199);--station-pin:#825600;--station-delay:#ae301e;--station-price:var(--accent-ink)}
@media(prefers-color-scheme:dark){:host{--station-pin:#ffcf42;--station-delay:#ff795f;--station-price:#c8eff4;--station-border:#669da2}}
.atlas-card-heading{display:flex;align-items:flex-start;justify-content:space-between;gap:5px;min-width:0}
.compact-station .atlas-card-heading .station{flex:1 1 0;min-width:0;max-width:none;margin:0;font-size:clamp(.83rem,9cqi,1.2rem);font-weight:750;line-height:1.16;overflow-wrap:anywhere;word-break:normal}
.station-distance,.card-delay{display:inline-flex;align-items:center;gap:3px;white-space:nowrap;font-variant-numeric:tabular-nums;font-weight:700}
.station-distance{flex:none;align-self:flex-start;color:var(--station-pin);font-size:clamp(.69rem,7.3cqi,.98rem);line-height:1.25}
.station-distance .fpa-icon,.card-delay .fpa-icon{width:1em;height:1em}
.atlas-quote{display:flex;align-items:center;gap:clamp(3px,2.3cqi,8px);min-width:0;min-height:44px}
.card-price{min-width:0;color:var(--station-price);font-size:clamp(1rem,12cqi,1.72rem);font-weight:780;font-variant-numeric:tabular-nums;white-space:nowrap;line-height:1.15}
.card-price small{font-size:.67em;font-weight:700}
.card-price.unavailable-price{font-size:clamp(.64rem,6cqi,.9rem);white-space:normal}
.card-delay{color:var(--station-delay);font-size:clamp(.62rem,6.8cqi,.9rem)}
.station-card-action{position:absolute;inset:0;width:100%;height:100%;padding:0;border:0;border-radius:inherit;background:transparent;touch-action:pan-y pinch-zoom}
.station-card-action:focus-visible,.station-card-action[data-hold]{outline:2px solid var(--accent-ink);outline-offset:-3px;background:color-mix(in srgb,var(--fpa-cyan) 9%,transparent)}
.compact-station .card-navigation{position:relative;display:block;flex:0 0 36px;margin:0 -2px 0 auto}
.compact-station .card-navigation .directions-button{display:grid;place-items:center;position:relative;width:44px;min-width:44px;height:44px;min-height:44px;margin-inline-start:-8px;padding:0;border:0;border-radius:9px;background:none;color:var(--ink)}
.card-navigation .directions-button::before{content:'';position:absolute;inset:6px 5px;border:1px solid var(--line);border-radius:8px;background:color-mix(in srgb,var(--ink) 8%,var(--surface))}
.card-navigation .fpa-icon{position:relative;width:18px;height:18px;fill:currentColor}
.card-navigation a[aria-disabled=true]{pointer-events:none;opacity:.45}
.station-card-hint{margin:8px 0 0;color:var(--muted);font-size:.84rem}
.station-dialog{max-height:85vh;overflow:auto;color:var(--ink);background:var(--surface)}
.station-dialog .station-facts{overflow-wrap:anywhere}
.search-order-row{display:flex;align-items:center;justify-content:space-between;gap:7px}
.search-order{display:flex;flex:1;gap:2px;min-width:0;padding:0;border:1px solid var(--line);border-radius:10px;background:var(--station-surface)}
.search-order button{border:1px solid transparent;border-radius:9px;background:none;font:inherit;padding:0 11px;color:var(--ink)}
.search-order button[aria-pressed=true]{border:2px solid var(--accent-ink);font-weight:750}
.context-help{float:none;text-align:right;margin:0 0 4px}
.context-help>summary{display:flex;width:max-content;margin-inline-start:auto;align-items:center;gap:5px;min-height:44px;cursor:pointer;font-size:.9rem}
.context-help>summary::-webkit-details-marker{display:none}
.search-order-row .context-help{margin:0}
.search-order-row .context-help>summary{padding:0 8px;border:1px solid var(--line);border-radius:9px;background:var(--station-surface)}
.context-help .fpa-icon{width:18px;height:18px}
.context-help>p,.order-help{text-align:left}
.help-prose{display:none}.help-on .help-prose{display:block}
.source-error{color:var(--error-color,#b71c1c)}
.active-pin{color:var(--station-pin);display:inline-flex;align-items:center;margin-inline-end:4px}.active-pin svg{width:16px;height:16px}
.updates-on{color:#237127}.updates-off{color:var(--muted)}
.status-grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(min(280px,100%),1fr))}
.source-status h3{font-size:1rem}.source-status details summary,.support-centre summary,#locations details>summary{cursor:pointer;min-height:44px;display:flex;align-items:center}
.source-status p{margin:6px 0}button,.action,.directions-button{min-height:44px;box-sizing:border-box}
.place-actions{display:flex;flex-wrap:wrap;gap:6px}.support-centre pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.8rem}
.directions-preferences{margin:8px 0}.directions-preferences>summary{min-height:44px;cursor:pointer}.section-card>summary{font-weight:700}
.notice-group{font-size:.8rem;overflow-wrap:anywhere}.notice-group p{margin:5px 0}.overview-location{line-height:1.45}
.current-location-action{border-color:var(--accent-ink)!important;font-weight:700}
.ha-exit{border:1px solid var(--line);border-radius:10px;background:var(--surface);padding:6px 9px;font-size:.8125rem;font-weight:650;text-align:center;text-decoration:none;justify-content:center}
header .ha-exit{flex:0 1 auto;margin-inline-start:auto;max-width:42%;line-height:1.25}
.location-choices{display:flex;align-items:stretch;gap:8px;max-width:100%}
#locations>.location-choices{margin-bottom:16px}
#locations>.location-toolbar{max-width:720px;flex-wrap:nowrap}
#locations>.location-toolbar .context-help{margin:0}
.location-choices button{flex:0 1 auto;min-width:0;overflow-wrap:anywhere}
.location-choices .current-location-action{color:var(--ink)}
#locations .saved-places,#locations .location-alternatives{padding:12px;max-width:720px}
.saved-places-heading{display:flex;align-items:center;justify-content:space-between;gap:8px}
.saved-places-heading h3{margin:0}
.saved-place-list{margin-top:6px}
.saved-place-name{width:100%;text-align:start;background:none;border:1px solid transparent;border-top-color:var(--line);border-radius:0;overflow-wrap:anywhere;padding:6px 10px}
.saved-place-name[aria-expanded=true]{border-color:var(--accent-ink);border-radius:8px;background:color-mix(in srgb,var(--fpa-violet) 12%,var(--surface))}
.saved-place-item .place-actions{padding:6px 0 8px}
.station-lookup{grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:end}
.station-lookup button{height:44px;justify-self:start}
.station-lookup-status{grid-column:1/-1;margin:0;color:var(--muted);font-size:.875rem}
.station-lookup-status:empty{display:none}
.location-shortcuts{display:flex;gap:6px;max-width:100%}
@media(max-width:600px){header .ha-exit{max-width:min(42%,128px)}.station-lookup{grid-template-columns:minmax(0,1fr)}.station-lookup label{grid-column:auto}.location-choices button{font-size:.875rem;padding-inline:8px}}
.source-attribution{margin:8px 0}.source-attribution>summary{min-height:44px;cursor:pointer;align-content:center}
.source-attribution>a{display:block;width:fit-content;margin-block:4px;overflow-wrap:anywhere}
.source-price-count{font-weight:650}.source-time{display:flex;flex-wrap:wrap;column-gap:8px;font-size:.85rem}.source-time>span:first-child{color:var(--muted)}
.source-delayed-count{color:var(--delayed-price-ink,#a12927)}
.source-allowance{display:block;width:100%;height:.5rem;margin:.5rem 0}.source-allowance-note{font-size:.85em;font-style:italic}
.delayed-indicator summary{min-height:32px;display:flex;gap:5px;align-items:center;cursor:pointer}.delayed-indicator svg{color:var(--station-delay);width:16px;height:16px}
@media(max-width:700px){
 main{padding-inline:max(10px,env(safe-area-inset-left)) max(10px,env(safe-area-inset-right))}
 .overview-results,.results{--station-min:154px;gap:7px}
 .overview-results>.compact-station,.results .compact-station{padding:7px;gap:5px}
 .overview-freshness{margin:7px 0}
 .overview-location,.result-context{font-size:clamp(.8rem,3.15vw,.94rem)}
 .sections a{flex-basis:calc(50% - 4px)}
 .search-order-row .search-order button,.search-order-row .period-group button{padding-inline:5px}
 .search-order-row{gap:4px;flex-wrap:wrap}
}
@media(max-width:359px){
 .overview-results>.compact-station,.results .compact-station{padding:5px;gap:4px}
 .card-delay{gap:2px}.station-distance{gap:2px}
}
@media(forced-colors:active){.station-distance,.card-delay,.active-pin{color:CanvasText}.station-card-action:focus-visible{outline-color:Highlight}}
`;

const FPA_DEV59_STYLE=`
:host{--section-find:#42c5e8;--section-locations:#c397ef;--section-stats:#56cba6;--section-settings:#f5b65c}
.sections>a{border-color:var(--section-accent)!important}.sections>a[aria-current=page]{box-shadow:inset 0 -3px var(--section-accent)}
.section-back,#find h2,#locations h2,#stats h2,#settings h2{color:var(--section-accent)}
.compact-station .card-navigation{z-index:2;isolation:isolate}.station-card-action{z-index:1}
.settings-category{border:0;border-bottom:1px solid var(--line);border-radius:0;background:transparent;padding:0;margin:0}
.settings-category>summary{display:flex;align-items:center;justify-content:space-between;min-height:48px;padding:0 8px;font-weight:500}
.settings-category>summary::after{content:none}.settings-category>summary::-webkit-details-marker{display:none}
.settings-category[open]>summary{font-weight:700;color:var(--section-settings);border-bottom:1px solid var(--line)}
.settings-category[open]>summary::after{content:''}.settings-category[open]>*:not(summary){margin:12px 8px}
.settings-return{width:auto!important;display:inline-flex!important;min-height:44px;margin:8px 0}.settings-return[hidden]{display:none!important}
.location-settings{margin:12px 0;padding:8px;border:1px solid var(--line);border-radius:10px}.location-settings>summary{min-height:44px;display:flex;align-items:center;cursor:pointer}
.settings-category p,.support-centre p{line-height:1.5;margin-block:8px}.support-centre details{margin-block:8px}.support-centre>button{min-height:44px;margin:6px 6px 6px 0}
#stats>.usage-section{margin-block:12px;max-width:100%}.stats-filters{display:flex;flex-wrap:wrap;gap:12px}.stats-filters label{display:flex;flex-direction:column;gap:6px;min-width:0}.stats-filters select{max-width:100%;min-height:44px}
.stats-section{margin:10px 0;border-bottom:1px solid var(--line);padding-bottom:10px}.stats-section>summary{min-height:44px;align-content:center;font-weight:700;color:var(--section-stats)}
.station-dialog{padding:16px!important;max-width:560px}.station-dialog h2{font-size:1.25rem;margin:0 0 8px}.station-dialog p{margin:6px 0}
.station-detail-price{font-size:1.2rem;font-weight:700}.station-dialog .directions-actions{display:inline-flex;margin:6px 8px 6px 0}
.station-dialog>button{display:inline-flex;width:auto;padding:8px 12px}.station-dialog .source-notice{font-size:.75rem}.station-dialog .notice-group{padding:8px;margin:8px 0}
.source-legend{padding:4px 0!important;margin:4px 0!important}.source-legend h3,.source-legend p{margin:3px 0!important}.source-legend .source-legend-help{display:none}
.required-result-notices .notice-group{padding:8px;margin:6px 0}.notice-scope{display:none}
.fpa-toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin:0 0 8px}.fpa-toolbar h2,.fpa-toolbar h3{margin:0}.fpa-toolbar .context-help,.location-toolbar .context-help{margin-inline-start:auto}.section-back{gap:8px;margin-block:0 8px}.section-back .ha-exit{margin:0}.favourite-setting-row{display:flex;align-items:center;gap:8px;border-bottom:1px solid var(--line);padding:8px 0}.favourite-setting-row>div{flex:1;min-width:0}.favourite-setting-row h4{margin:0 0 4px}.favourite-setting-row button{min-width:44px;min-height:44px}.station-address{color:#a7edac}.station-detail-price{color:#ffe16b}.station-time{color:var(--muted);font-size:.85rem}.place-editor .error{color:#f44336}.usage-section{background:transparent!important;padding:0 0 10px!important}.stats-section{margin:6px 0;padding-bottom:6px}.stats-section>summary{min-height:40px}#stats>h2{margin-block:0 8px}#stats .section-card{margin:6px 0;padding:10px}.history-choices{display:flex;flex-wrap:wrap;gap:8px}.history-choices label{padding:4px 8px;min-height:44px;display:flex;align-items:center;gap:4px}.history-graph svg{display:block;width:100%;height:auto;max-height:380px}#stats .monitor-group{min-width:0}#stats .monitor-group h4{margin:6px 0}.station-grid-label{margin:4px 0}.stats-section>div>p:empty{display:none}@media(min-width:1000px){#stats{max-width:none}#stats .monitor-group{display:inline-block;vertical-align:top;width:calc(50% - 16px);margin-inline-end:12px}}@media(max-width:600px){.history-graph svg text{font-size:15px}.fpa-toolbar{gap:6px}.favourite-setting-row h4{font-size:.95rem}}

`;

const FPA_DEV63_STYLE=`
.source-legend{padding:6px 10px!important}
.source-legend ul{gap:4px 14px}
.station-heading-row{display:flex;justify-content:space-between;align-items:flex-start;gap:8px}
.period-group{flex:0 0 auto}.period-group[hidden]{display:none}
#find .search-order-row>.search-order{flex:0 0 auto}
#find .search-order-row>.context-help{margin-inline-start:auto}
@media(max-width:480px){
 #find .search-order-row:has(.period-group:not([hidden])){display:grid;grid-template-columns:minmax(0,1fr) auto;justify-items:start}
 #find .search-order-row>.period-group{grid-row:2;grid-column:1/-1}
 #find .search-order-row>.context-help{grid-row:1;grid-column:2}
}
.search-actions{flex:0 0 auto;gap:0;overflow:hidden}
.search-actions button+button{border-left:1px solid var(--line);border-radius:0 9px 9px 0}
.search-actions button.change-search{color:var(--ink)}
.fpa-toolbar .context-help{margin-inline-start:auto}
.stats-filters select,.history-graph select{appearance:none;-webkit-appearance:none;background-color:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:10px 30px 10px 10px;min-height:44px;background-image:linear-gradient(45deg,transparent 50%,currentColor 50%),linear-gradient(135deg,currentColor 50%,transparent 50%);background-position:calc(100% - 17px) 50%,calc(100% - 12px) 50%;background-size:5px 5px;background-repeat:no-repeat}
.appearance-fields label:has(.hex-colour-input){grid-template-columns:minmax(0,1fr) 88px auto}.hex-colour-input{width:88px!important;min-height:44px;box-sizing:border-box;padding:4px 6px;font-family:monospace}
.history-graph>label{display:block;margin-block:8px}.history-graph select{width:100%;max-width:100%}

/* Dev63: shared semantic tokens, touch sizing and one navigation hierarchy. */
:host{--station-name-colour:var(--ink);--station-price-colour:#ffe16b;--station-address-colour:#a7edac;--station-distance-colour:var(--muted);--delayed-warning:#ffb04a}
header{display:flex;align-items:center;gap:10px;flex-wrap:nowrap}header .product-identity{min-width:0;flex:1}header .ha-exit{flex:none;margin-inline-start:auto;max-width:none;white-space:nowrap;min-height:44px}
.settings-return{display:none!important}.current-location-action{font-weight:inherit;border-color:var(--line)!important}.location-choices button[aria-pressed=true]{border:2px solid var(--section-accent)!important;font-weight:700}
.saved-place-item{display:flex;align-items:center;gap:8px;flex-wrap:nowrap;padding:4px 0}.saved-place-name{flex:1;text-align:start;min-width:0}.place-actions{display:flex;flex:none;gap:4px}.place-actions button{width:44px;min-width:44px;min-height:44px;padding:4px;margin:0}.saved-place-name,.location-alternatives .location-choices button{min-height:44px;margin:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.location-management-row{display:flex;align-items:center;gap:8px;padding:8px 0;border-block-end:1px solid var(--line)}.location-management-row>div:first-child,.location-management-row>span:first-child,.location-management-row>.row-action{flex:1;min-width:0;overflow-wrap:anywhere}.location-management-row>.place-actions{flex:none}.location-management-row h4,.location-management-row p{margin:2px 0}.location-management .place-actions button{width:auto;min-width:64px;padding:6px 8px}
.location-alternatives .location-choices{display:flex;flex-direction:column;gap:4px}.location-alternatives button{text-align:start;width:100%}
.station-dialog .station-address{color:var(--station-address-colour)}.station-dialog .station-detail-price,.card-price,.station-card .price,.station .price{color:var(--station-price-colour)}.station-card h3,.station-name{color:var(--station-name-colour)}.station-distance{color:var(--station-distance-colour)}
.card-delay,.delayed-indicator summary svg{color:var(--delayed-warning)!important}.station-dialog h2{margin:0 0 8px}.station-dialog p{margin:8px 0}
.appearance-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:8px}.appearance-fields label{display:grid!important;grid-template-columns:1fr 44px auto;align-items:center;gap:8px;margin:0!important}.appearance-fields input[type=color]{width:44px!important;height:44px;padding:2px}.appearance-fields button{min-height:44px;margin:0}
.backup-settings>section{padding:8px 0;border-bottom:1px solid var(--line)}.backup-settings h3{margin:4px 0}.backup-settings input[type=file]{max-width:100%}.native-map{--ha-locations-editor-map-height:300px;display:block;min-height:300px}
.history-tooltip{min-height:44px}.history-graph svg [role=button]{cursor:pointer}.history-graph svg [role=button]:focus{stroke:var(--ink);stroke-width:3px;outline:none}
@media(max-width:600px){header img{width:42px;height:42px}header h1{font-size:1.15rem}header .header-version{font-size:.68rem}.product-title{flex-wrap:wrap}.section-back{margin-top:4px}.station-dialog{box-sizing:border-box;max-width:calc(100vw - 24px)}}

.price-anomaly{display:block;color:var(--delayed-warning);font-size:.85rem;font-weight:700;margin-block:4px}.compact-station .station{color:var(--station-name-colour)}
@media(max-width:600px){.history-graph svg text{font-size:22px}.card-delay{font-size:.65rem;white-space:normal}.history-graph svg{min-height:190px}}

.favourite-settings[open]>summary{display:none}.favourite-settings .fpa-toolbar h3{margin:0}.saved-place-name[aria-pressed=true]{border-color:var(--section-locations)}#locations>.location-choices{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}#locations>.location-choices button{min-width:0;padding:8px 4px;margin:0;overflow-wrap:normal}
dialog>.ha-exit{float:right;margin:0 0 8px 12px;min-height:44px}.usage-table-wrap{overflow-x:auto;max-width:100%;margin:8px 0}.usage-table{border-collapse:collapse;width:100%;font-size:.85rem}.usage-table th,.usage-table td{padding:8px;text-align:start;border-bottom:1px solid var(--line);white-space:nowrap}.usage-help{margin-inline-start:auto}.usage-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.usage-metrics>div{min-width:0;overflow-wrap:anywhere}.request-safety label{display:flex;align-items:center;justify-content:space-between;gap:8px}.request-safety input{max-width:110px}

@media(forced-colors:active){.card-price,.station-distance,.price-anomaly,.card-delay{color:CanvasText!important}}

/* Phone review decisions use the same components at each width. */
header{gap:clamp(4px,1.4vw,10px)}
header .header-back,header .ha-exit,dialog>.ha-exit{display:inline-flex;align-items:center;justify-content:center;min-width:44px;min-height:44px;margin:0;padding:5px 9px;font-size:.8125rem;font-weight:650;line-height:1.2;border-radius:8px}
header .header-back[hidden]{display:none}
dialog>.ha-exit{margin-inline-start:8px}
.search select.search-fuel-colour{color:var(--custom-search-fuel,#266638)}
.search input.search-radius-colour{color:var(--custom-search-radius,#9b4705)}
@media(prefers-color-scheme:dark){.search select.search-fuel-colour{color:var(--custom-search-fuel,#a7edac)}.search input.search-radius-colour{color:var(--custom-search-radius,#ffb36b)}}
.required-result-notices p{margin:3px 0}.required-result-notices .source-notice{font-size:.84rem}
.station-time small{display:block}.station-dialog>details>summary::before{content:'▸';display:inline-block;margin-inline-end:6px}.station-dialog>details[open]>summary::before{transform:rotate(90deg)}.station-dialog>details>summary,.source-attribution>summary,.history-details>summary{min-height:44px;cursor:pointer}
.station-dialog .source-terms-link{display:block;margin-top:8px;text-decoration:underline}
#stats>.fpa-toolbar{margin:0}#stats>p:empty{display:none}
#stats>.stats-section{margin:2px 0;padding-bottom:3px}
#stats>.stats-favourites-section{border-bottom:0}
#stats>.stats-section>summary,.history-details>summary{list-style:none;min-height:44px;align-content:center}
#stats>.stats-section>summary::-webkit-details-marker,.history-details>summary::-webkit-details-marker{display:none}
#stats>.stats-section>summary::before,.history-details>summary::before{content:'▸';display:inline-block;font-size:1em;margin-right:.55em;transform:none}
#stats>.stats-section[open]>summary::before,.history-details[open]>summary::before{transform:rotate(90deg)}
.history-details input,.history-details select{max-width:100%}
.stats-filters label{align-items:flex-start;font-weight:700}.stats-filters select{font-weight:400}
.usage-section .usage-lines{margin:8px 0;grid-template-columns:minmax(0,1fr)}.usage-lines div{display:flex;gap:.4em;flex-wrap:wrap}.usage-section .usage-lines dt,.usage-section .usage-lines dd{font:inherit;color:inherit}.usage-lines dd{margin:0}
.category-toolbar{align-items:center;justify-content:space-between}.category-toolbar h3{flex:1;margin:0}
.category-help>summary{min-height:44px;cursor:pointer;align-content:center}
.navigation-category[open]>summary,.backup-settings[open]>summary{display:none}
.navigation-form{display:grid;gap:10px;justify-items:start}.navigation-form label{display:grid;gap:6px}.navigation-form .select-field::after,.usage-section .select-field::after,.stats-filters .select-field::after,.history-details .select-field::after{content:none}.navigation-form select{min-height:44px;padding-block:6px;background-image:none;appearance:auto;-webkit-appearance:auto}.navigation-form p{margin:0}
.backup-actions{display:flex;flex-wrap:wrap;gap:6px;padding-top:8px}.backup-actions button{margin:0}
.backup-save{color:var(--backup-save-ink,#735200)}.restore-apply{color:var(--restore-apply-ink,#a42720)}.restore-preview{padding-inline-start:22px;overflow-wrap:anywhere}

.home-highlight-setting{display:flex!important;align-items:center;gap:8px;min-height:44px}
.home-highlight-setting input[type=checkbox]{flex:0 0 18px;width:18px;height:18px;min-height:18px;padding:0;margin:0}
.section-colour-fields{grid-template-columns:minmax(0,430px)}
.request-safety h4{margin:0 0 6px}
/* V2 feedback: scoped spacing, address order and delayed-price emphasis. */
.station-heading-row{display:flex;align-items:flex-start;gap:8px;min-width:0;margin-bottom:6px}
.station-heading-row h2{flex:1;min-width:0;overflow-wrap:anywhere}
.station-dialog .station-address{margin:2px 0}.station-dialog .station-phone{margin:0 0 8px}
.stats-favourite-actions{display:flex;flex-wrap:wrap;gap:6px;margin-block:8px 0}
#stats .monitor-group{margin-block-end:8px}
.card-delay.is-delayed,.delayed-indicator summary,.delayed-indicator summary svg{color:var(--delayed-price-ink,#a12927)!important}
.extrema-results .atlas-quote:has(.is-delayed){display:grid;grid-template-columns:minmax(0,1fr) 36px;gap:3px 10px}
.extrema-results .atlas-quote .is-delayed{grid-column:1;grid-row:2;white-space:normal;justify-self:start}
.extrema-results .atlas-quote:has(.is-delayed) .card-navigation{grid-column:2;grid-row:1 / span 2}
.extrema-show-prices{margin-top:8px}
header .nav-icon,dialog>.nav-icon,.location-dialog-actions>.nav-icon,.provider-dialog-heading>.nav-icon,.station-heading-row .nav-icon{
 display:inline-grid;place-items:center;position:relative;isolation:isolate;
 flex:0 0 44px;width:44px;height:44px;min-width:44px;min-height:44px;box-sizing:border-box;
 padding:0;border:0;border-radius:8px;background:transparent;color:white;box-shadow:none
}
header .nav-icon:hover,dialog>.nav-icon:hover,.location-dialog-actions>.nav-icon:hover,.provider-dialog-heading>.nav-icon:hover,.station-heading-row .nav-icon:hover{background:transparent;color:white}
.nav-icon{position:relative;isolation:isolate}
.nav-icon::before{content:'';position:absolute;inset:7px;z-index:-1;border-radius:50%;background:#000}
.nav-icon .fpa-icon{display:block;width:20px;height:20px;stroke-width:2.4}
.nav-icon:focus-visible{outline:2px solid var(--accent-ink);outline-offset:-2px}
.station-heading-row h2:focus{outline:none}
@media(forced-colors:active){
 .nav-icon::before{background:ButtonFace;border:1px solid ButtonText}
 header .nav-icon,dialog>.nav-icon,.location-dialog-actions>.nav-icon,.provider-dialog-heading>.nav-icon,.station-heading-row .nav-icon{color:ButtonText}
 .nav-icon:focus-visible{outline-color:Highlight}
}
#find .result-tools{margin-bottom:14px}
#find .results:has(.compact-station),#overview .overview-results:has(.compact-station){padding-block-start:8px}
.stats-favourite-actions[hidden]{display:none}
#data-sources .context-help>summary,.source-controls>button,.source-controls>.source-advanced>summary{
 min-height:44px;box-sizing:border-box;border:1px solid var(--line);border-radius:9px;
 background:var(--station-surface);color:var(--ink);font:inherit;font-size:.875rem;padding:0 10px
}
.source-controls{display:flex;flex-wrap:wrap;align-items:flex-start;gap:6px;margin-block-start:8px}
.source-controls>button:disabled{opacity:.6}
.source-controls>.source-advanced{min-width:0}
.source-controls>.source-advanced[open]{flex-basis:100%}
.source-controls>.source-advanced>summary{display:inline-flex;gap:6px;align-items:center}
.source-controls>.source-advanced>summary::-webkit-details-marker{display:none}
.source-advanced>summary .fpa-icon{width:14px;height:14px}
.source-advanced[open]>summary .fpa-icon{transform:rotate(90deg)}
#data-sources :is(summary,button):focus-visible{outline:2px solid var(--accent-ink);outline-offset:2px}
.provider-options .provider-checkbox{display:flex;align-items:center;gap:8px;min-height:44px}
.provider-options .provider-checkbox input{flex:none;width:18px;height:18px;min-height:0;margin:0}
#overview .overview-location{margin-bottom:8px}
#find .search-tools{flex-basis:100%;background:transparent;padding:0}
#find .price-status{flex-basis:100%;margin:0;display:flex;flex-wrap:wrap;gap:4px;overflow-wrap:anywhere}
#find .search-actions{gap:2px;padding:0}
#find .search-actions button.change-search{
 border:1px solid transparent;background:transparent;color:var(--ink);
 font:inherit;padding:0 11px;border-radius:9px
}
#find .search-actions button.change-search:is([aria-expanded=true],:active,:focus-visible){
 box-shadow:inset 0 0 0 2px var(--accent-ink)
}
#find .location-shortcuts{flex-wrap:wrap;align-items:center}
.station-dialog>details>summary{
 display:flex;align-items:center;justify-content:flex-start;text-align:start;
 padding-inline:0;margin-inline:0;list-style:none
}
.station-dialog>details>summary::-webkit-details-marker{display:none}
.atlas-quote:has(.is-tomorrow){display:grid;grid-template-columns:minmax(0,1fr) 36px;gap:3px 10px}
.atlas-quote .is-tomorrow{grid-column:1;grid-row:2;color:var(--tomorrow-ink,#176492)!important}
.atlas-quote:has(.is-tomorrow) .card-navigation{grid-column:2;grid-row:1/span 2}
@media(forced-colors:active){.atlas-quote .is-tomorrow{color:CanvasText!important}}
@media(forced-colors:active){.extrema-results .card-delay.is-delayed{color:CanvasText!important}}
.effective-price-notice{border-inline-start-color:var(--line)}
.manage-sources>.settings-category>summary{font-size:inherit;font-weight:700}
.search-radius-colour,.search input.search-radius-colour,.distance-colour{color:var(--station-distance-colour)}
@media(forced-colors:active){.search-radius-colour,.search input.search-radius-colour,.distance-colour{color:CanvasText}}
.row-action,.test-location-row>.row-action{
 display:flex;align-items:center;justify-content:space-between;gap:8px;flex:1;min-width:0;
 width:100%;min-height:44px;text-align:start
}
.row-action>.fpa-icon{width:16px;height:16px;flex:none}
.test-locations{margin-block:10px}
.test-location-row{display:flex;align-items:center;gap:6px;border-block-end:1px solid var(--line)}
.test-location-row>button{min-height:44px;margin-block:3px}
.provider-dialog-heading{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:8px}
.provider-dialog-heading>h2{margin:0}
.provider-dialog-heading>h2{color:var(--section-settings)}.provider-dialog-source{color:var(--provider-name-colour)}
.provider-dialog-heading>button{margin:0}.standard-help,.category-help>summary{display:flex;align-items:center;gap:5px;font-size:.9rem}.standard-help,.category-help>summary{padding:0 8px;border:1px solid var(--line);border-radius:9px;background:var(--station-surface)}.standard-help .fpa-icon,.category-help .fpa-icon{width:18px;height:18px}.category-help-text li{margin-block:8px;line-height:1.5}.provider-setup .provider-setup-body>section{margin-block:12px}
.provider-dialog-help{padding-inline:8px;border-inline-start:2px solid var(--line)}
.provider-options .row-action{margin:6px 0;padding-inline:12px}
.provider-options .nav-icon[hidden]{display:none}
details:not(.context-help,.category-help,.provider-dialog-help,.source-advanced,.delayed-indicator,.search)>summary:not([hidden]){
 min-height:44px;cursor:pointer;box-sizing:border-box
}
details:not(.context-help,.category-help,.provider-dialog-help,.source-advanced,.delayed-indicator,.search,.stats-section,.history-details,.station-dialog>details)>summary:not([hidden]){
 display:flex;align-items:center;justify-content:flex-start;gap:8px;list-style:none
}
details:not(.context-help,.category-help,.provider-dialog-help,.source-advanced,.delayed-indicator,.search,.stats-section,.history-details,.station-dialog>details)>summary::-webkit-details-marker{display:none}
details:not(.context-help,.category-help,.provider-dialog-help,.source-advanced,.delayed-indicator,.search,.stats-section,.history-details,.station-dialog>details)>summary::before{
 content:'';display:inline-block;flex:0 0 7px;width:7px;height:7px;
 border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(45deg);
 margin-inline:4px
}
details[open]:not(.context-help,.category-help,.provider-dialog-help,.source-advanced,.delayed-indicator,.search,.stats-section,.history-details,.station-dialog>details)>summary::before{
 transform:rotate(225deg)
}
.settings-category:is(.favourite-settings,.navigation-category,.backup-settings)[open]>summary:not([hidden]){display:none}
.location-management .favourite-settings[open]>summary:not([hidden]){display:flex}
`;
