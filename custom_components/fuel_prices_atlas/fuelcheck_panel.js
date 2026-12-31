/* One HA panel. Search preferences belong to this HA user/server and browser. Device fixes remain transient. */
const FPA_FRONTEND_BUILD='v0.2.0b7';
const FPA_STATION_TERM_REQUIRED='Enter a station name, address or suburb';
class FpaFuelCheckReview extends HTMLElement {
 constructor(){super();this.attachShadow({mode:'open'});this.sequence=0;this.lookupSequence=0;this.locationSequence=0;this.userId=null;this.deviceFix=null;}
 set hass(value){
  const server=value?.hassUrl?.('/')||location.origin;
  const changed=this._hass?.user?.is_admin!==value?.user?.is_admin||this.userId!==value?.user?.id||this.server!==server||this.connection!==value?.connection||value?.connected===false;
  this._hass=value;if(changed){this.clear();this.server=server;this.connection=value?.connection;this.userId=value?.connected===false?null:value?.user?.id;if(this.userId)this.initialize();}else if(this.ready)this.renderSourceLegend();
 }
 connectedCallback(){
  this.onDeviceHide=()=>{this.closeDirections(false);if(this.origin?.value==='device'){if(this.navHandoff&&this.comparison)this.expireDeviceFix();else this.resetDeviceLocation('cleared');}};
  this.onDeviceVisibility=()=>{if(document.visibilityState==='hidden')this.onDeviceHide();else this.restoreDirectionsView();};
  this.onNavigationResume=()=>this.restoreDirectionsView();window.addEventListener('pageshow',this.onNavigationResume);window.addEventListener('focus',this.onNavigationResume);
  window.addEventListener('pagehide',this.onDeviceHide);document.addEventListener('visibilitychange',this.onDeviceVisibility);
 }
 disconnectedCallback(){this.clear();this.userId=null;this._hass=null;window.removeEventListener('pageshow',this.onNavigationResume);window.removeEventListener('focus',this.onNavigationResume);window.removeEventListener('pagehide',this.onDeviceHide);document.removeEventListener('visibilitychange',this.onDeviceVisibility);}
 clear(){this.closePlaceEditor?.(false);this.overviewRequest=null;this.sourceLegend=null;this.sourceAnnouncement=null;this.sourceCount=null;this.priceStatus=null;this.searchFallback=false;this.searchStatus=null;this.useHomeButton=null;this.overviewSequence=(this.overviewSequence||0)+1;this.overview=null;this.overviewContext=null;this.overviewData=null;this.stopSectionNavigation();this.clearNavigation();this.resetDeviceLocation();this.sequence++;this.lookupSequence++;clearInterval(this.timer);this.ready=false;this.data=null;this.catalog=null;this.cacheChanged=false;for(const key of ['origin','fuel','radius','lat','lon','address','addressMatches','mode','enabled','submit','manual','lookupBox','pages','sectionLinks','rankButtons','sources','results','editor','summary','message','notice','count','more','end','resultNotices','resultContext','sourceSummary','deviceBox','deviceStatus','deviceRefresh','devicePrecise','comparisonNotice'])this[key]=null;this.place=null;this.applied=null;this.rows=[];this.revision=null;this.rank='nearest';this.section='home';this.shadowRoot.replaceChildren();}
 el(tag,text='',parent=this.shadowRoot){
  const n=document.createElement(tag);n.textContent=text;parent.append(n);
  if(tag==='dialog'){
   const show=n.showModal.bind(n);
   n.showModal=()=>{
    if(n.matches('.place-editor:not(.provider-options)')&&!n.querySelector('.location-dialog-actions')){
     const actions=this.el('div','',n);actions.className='location-dialog-actions';n.prepend(actions);
     const help=n.querySelector('.category-help-toolbar');if(help)actions.append(help);
     else this.settingHelp?.(actions,n,'Choose a name and location using the map or a Home Assistant zone. Save validates and keeps the change. Back returns to the originating FPA screen; unsaved changes offer Save, Discard or Continue editing. No provider request is made.');
     const back=this.button('',actions,()=>this.closePlaceEditor());back.className='nav-icon';this.decorateNavigation(back,'back','Back');
    }
    show();
   };
  }
  return n;
 }
 // Only this element retains the reduced-precision fix. No tracker/entity lookup,
 // storage, URL, diagnostics, native bridge or provider request is involved.
 resetDeviceLocation(state='idle'){
  this.locationSequence++;clearTimeout(this.locationDeadline);clearTimeout(this.locationExpiry);
  this.deviceFix=null;this.comparison=null;this.locationRequest=false;this.locationHighAccuracy=false;
  if(this.permissionStatus&&this.permissionListener)this.permissionStatus.removeEventListener('change',this.permissionListener);
  this.permissionStatus=null;this.permissionListener=null;
  if(this.ready&&this.origin?.value==='device'){this.invalidate();if(state!=='idle')this.editor.open=true;}
  this.deviceState=state;this.renderDeviceLocation();
 }
 accuracyLimit(){const radius=Number(this.radius.value);return Number.isFinite(radius)&&radius>0&&radius<=500?radius*500:0;}
 expireDeviceFix(){
  // Keep only the already displayed comparison, never its numeric search origin.
  // In-flight results cannot replace it after expiry. Lifecycle clearing still
  // uses resetDeviceLocation and destroys this derived, location-sensitive data.
  if(!this.comparison){this.resetDeviceLocation('stale');return;}
  this.locationSequence++;this.sequence++;clearTimeout(this.locationDeadline);clearTimeout(this.locationExpiry);
  this.deviceFix=null;this.applied=null;this.revision=null;this.locationRequest=false;this.locationHighAccuracy=false;
  this.busy=false;this.submit.disabled=false;this.results.setAttribute('aria-busy','false');
  this.deviceState='stale';this.message.textContent='';this.renderDeviceLocation();
  this.more.disabled=true;this.more.setAttribute('aria-disabled','true');
  for(const button of Object.values(this.rankButtons))button.disabled=true;
  this.end.textContent='Refresh location before paging or changing the order.';
  if(!this.permissionStatus)this.observeDevicePermission(this.locationSequence);
  this.updateDisplayedAges();
 }
 updateDisplayedAges(){
  if(!this.ready||this.origin.value!=='device')return;
  for(const [i,card]of [...this.results.querySelectorAll('.result')].entries()){
   const row=this.rows[i],spans=card.querySelectorAll('.freshness span');if(!row)continue;
   const sourceAge='Source timestamp: '+this.relativeTime(row.source_instant),cacheAge='Cached '+this.relativeTime(row.acquired_utc);
   if(spans[0]&&spans[0].textContent!==sourceAge)spans[0].textContent=sourceAge;
   if(spans[1]&&spans[1].textContent!==cacheAge)spans[1].textContent=cacheAge;
  }
  // The retained notice is fixed, not a repeating live-region announcement.
  if(this.deviceFix)this.renderDeviceLocation();
 }
 renderDeviceLocation(){
  if(!this.deviceStatus)return;
  const labels={idle:'Choose Use device location to request a position.',requesting:this.locationHighAccuracy?'Requesting higher accuracy from this device…':'Requesting this device’s location…',acquired:'Device location ready.',approximate:'Approximate location. Distances and radius edges are uncertain.',denied:'Location permission denied. Allow location in browser/app settings, then retry.',unavailable:'Device location unavailable.',timed_out:'Location request timed out.',unsupported:'Device location is unsupported in this browser or app.',insecure:'Device location needs a secure HTTPS Home Assistant connection.',stale:'Location fix expired for new searches. Refresh location.',invalid:'No usable device position was returned.',low_accuracy:'Location is too approximate for this radius. Increase the radius, try higher accuracy or choose another location.',cleared:'Temporary device location cleared. Refresh location to use it again.'};
  const fix=this.deviceFix;
  this.deviceStatus.textContent=labels[this.deviceState]||labels.idle;
  if(fix){const n=new Intl.NumberFormat(this.presentation().locale,{maximumFractionDigits:0});this.deviceStatus.textContent+=` Accuracy about ${n.format(fix.accuracy)} m · ${Date.now()-fix.timestamp<30000?'just now':this.relativeTime(new Date(fix.timestamp).toISOString())}.`;}
  else if(!['idle','requesting'].includes(this.deviceState)&&!this.comparison)this.deviceStatus.textContent+=' Choose Home, a saved place or a temporary location above.';
  this.deviceRefresh.textContent=fix||this.deviceState!=='idle'?'Refresh location':'Use device location';
  this.deviceRefresh.disabled=!!this.locationRequest;
  if(this.devicePrecise){const focused=this.shadowRoot.activeElement===this.devicePrecise;this.devicePrecise.hidden=!(this.deviceState==='approximate'||this.deviceState==='low_accuracy'||this.comparison?.approximate||this.locationHighAccuracy);this.devicePrecise.disabled=!!this.locationRequest;if(focused&&this.devicePrecise.hidden)this.deviceRefresh.focus({preventScroll:true});}
  if(this.comparisonNotice){
   const retained=this.deviceState==='stale'&&!!this.comparison;this.comparisonNotice.hidden=!retained;
   if(retained){const c=this.comparison,n=new Intl.NumberFormat(this.presentation().locale,{maximumFractionDigits:0});this.comparisonNotice.textContent=`Previous search results from ${this.presentation().instant(new Date(c.searchedAt).toISOString())}. Distances use the previous position${c.approximate?` (approximate, accuracy about ${n.format(c.accuracy)} m)` : ''}; prices have not been refreshed.`;}
   else this.comparisonNotice.textContent='';
  }
  this.deviceBox.setAttribute('aria-busy',String(!!this.locationRequest));
 }
 usableDeviceFix(){
  const f=this.deviceFix,age=f?Date.now()-f.timestamp:Infinity;
  if(!f)return false;
  if(age< -5000||age>60000){this.expireDeviceFix();return false;}
  if(f.accuracy>this.accuracyLimit()){this.resetDeviceLocation('low_accuracy');return false;}
  return true;
 }
 async observeDevicePermission(token){
  // Permissions.query never prompts; missing Permissions API is valid on WebKit.
  try{
   if(!navigator.permissions?.query)return;
   const status=await navigator.permissions.query({name:'geolocation'});
   if(token!==this.locationSequence)return;
   if(status.state==='denied'){this.resetDeviceLocation('denied');return;}
   this.permissionStatus=status;this.permissionListener=()=>{if(status.state!=='granted')this.resetDeviceLocation('denied');};
   status.addEventListener('change',this.permissionListener);
  }catch{/* Use getCurrentPosition's permission outcome where query is unsupported. */}
 }
 localHttpHomeFallback(){
  if(window.isSecureContext||location.protocol!=='http:'||!this.userId)return false;
  const host=location.hostname.replace(/\.$/,'');
  try{if(new URL(this._hass.config.internal_url).origin===location.origin)return true;}catch{/* HA may have no configured internal URL. */}
  // This panel runs inside authenticated HA. Recognise local hosts from the
  // actual document origin, including Companion's HTTP LAN URL.
  return /^\d+(?:\.\d+){3}$/.test(host)&&/^(?:10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|169\.254\.|127\.)/.test(host)
   || /^\[(?:f[cd][\da-f]{2}|fe[89ab][\da-f]):/i.test(host) || host==='[::1]'
   || /\.(?:local|lan|home\.arpa)$/.test(host) || !/[.:[\]]/.test(host);
 }
 deviceLocationOffered(){
  return !this.localHttpHomeFallback()&&(!window.isSecureContext||!!navigator.geolocation?.getCurrentPosition);
 }
 requestDeviceLocation(searchAfter=false,highAccuracy=false){
  if(!this.ready||this.origin.value!=='device'||!this._hass?.user?.id||document.visibilityState==='hidden')return;
  if(this.localHttpHomeFallback())return;
  this.resetDeviceLocation();
  if(!window.isSecureContext){this.deviceState='insecure';this.renderDeviceLocation();return;}
  if(!navigator.geolocation?.getCurrentPosition){this.deviceState='unsupported';this.renderDeviceLocation();return;}
  const token=this.locationSequence;
  this.locationRequest=true;this.locationHighAccuracy=highAccuracy===true;this.deviceState='requesting';this.renderDeviceLocation();
  const fail=state=>{if(token===this.locationSequence)this.resetDeviceLocation(state);};
  // The total deadline also bounds permission UI / invisible-document delays,
  // which are not necessarily included in the platform's acquisition timeout.
  this.locationDeadline=setTimeout(()=>fail('timed_out'),this.locationHighAccuracy?30000:20000);
  try{navigator.geolocation.getCurrentPosition(position=>{
   if(token!==this.locationSequence||this.origin?.value!=='device'||!this.ready)return;
   const {latitude,longitude,accuracy}=position?.coords||{},timestamp=position?.timestamp,age=Date.now()-timestamp;
   if(![latitude,longitude,accuracy,timestamp].every(v=>typeof v==='number'&&Number.isFinite(v))||Math.abs(latitude)>90||Math.abs(longitude)>180||accuracy<0){fail('invalid');return;}
   if(age< -5000||age>60000){fail('stale');return;}
   const conservativeAccuracy=Math.ceil(accuracy+15);
   if(conservativeAccuracy>this.accuracyLimit()){fail('low_accuracy');return;}
   clearTimeout(this.locationDeadline);this.locationRequest=false;this.locationHighAccuracy=false;
   // ~11 m latitude resolution is enough for station search; add 15 m to the
   // reported accuracy to cover this rounding. Altitude/speed/heading discarded.
   this.deviceFix={latitude:Math.round(latitude*10000)/10000,longitude:Math.round(longitude*10000)/10000,accuracy:conservativeAccuracy,timestamp};
   this.deviceState=conservativeAccuracy>200?'approximate':'acquired';this.renderDeviceLocation();
   this.locationExpiry=setTimeout(()=>{if(token===this.locationSequence)this.expireDeviceFix();},Math.max(1,60001-age));
   this.observeDevicePermission(token);
   if(searchAfter)this.search();
  },error=>fail(({1:'denied',2:'unavailable',3:'timed_out'})[error?.code]||'unavailable'),{enableHighAccuracy:this.locationHighAccuracy,maximumAge:0,timeout:this.locationHighAccuracy?20000:12000});
  }catch{fail('unavailable');}
 }
 submitSearch(){if(this.searchFallback)return;this.saveSearch();if(this.origin.value==='device'&&!this.usableDeviceFix())this.requestDeviceLocation(true);else this.search();}
 button(text,parent,fn){const n=this.el('button',text,parent);n.type='button';n.addEventListener('click',fn);return n;}
 restoreDirectionsView(){
  if(document.visibilityState==='hidden'||!this.navHandoff)return;
  const view=this.navHandoff;this.navHandoff=null;this.scrollTop=view.scroll;
  if(view.trigger?.isConnected)view.trigger.focus({preventScroll:true});
 }
 // Browser-local app identifiers only; no tab identity or journey history.
 clearNavigation(){this.closeDirections(false);this.navGeneration=(this.navGeneration||0)+1;this.navPrefs=null;this.navKey=null;this.navStorage=false;this.navSaved=false;this.navStorageAttempted=false;this.navSettings=null;this.navStatus=null;this.navHandoff=null;}
 navigationPreferences(){
  if(this.navPrefs)return this.navPrefs;
  this.navPrefs={preferred:'google'};this.navSaved=false;this.navStorage=false;
  if(!this.userId)return this.navPrefs;
  this.navKey='fpa.navigation.v2.'+JSON.stringify([this.server,this.userId]);
  try{
   const raw=JSON.parse(localStorage.getItem(this.navKey)||'null');
   if(raw&&Object.keys(raw).join(',')==='preferred'&&['google','waze','apple'].includes(raw.preferred)){this.navPrefs=raw;this.navSaved=true;}
  }catch{/* A corrupt or inaccessible preference falls back to the visible default. */}
  return this.navPrefs;
 }
 saveNavigation(){
  if(!this.navPrefs||!this.navKey)return;
  this.navSaved=false;this.navStorage=false;
  try{
   const value=JSON.stringify(this.navPrefs);localStorage.setItem(this.navKey,value);
   if(localStorage.getItem(this.navKey)!==value)throw Error('storage_verification_failed');
   this.navSaved=true;this.navStorage=true;
  }catch{/* Keep the chosen app in this element for this session. */}
  this.updateDirectionLinks();this.renderNavigationSettings();
  const actions=this.navTrigger?.closest('.directions-actions');
  if(actions&&!this.navSaved&&!actions.querySelector('.navigation-storage-status')){const status=this.el('span','',actions);status.className='detail navigation-storage-status';status.setAttribute('role','status');}
  for(const status of this.shadowRoot.querySelectorAll('.navigation-storage-status'))status.textContent=this.navigationStorageMessage();
 }
 navigationStorageMessage(){return this.navSaved?'Saved for this HA user and server in this browser/device. Other browsers and devices keep their own choice.':this.navStorageAttempted?'Could not verify preference storage. This choice applies only to this FPA session; choose again after reopening.':'Google Maps is the initial default. Choose an app to save your preference in this browser/device.';}
 setNavigationProvider(app){
  if(!['google','waze','apple'].includes(app))return;
  this.navigationPreferences();this.navPrefs={preferred:app};this.navStorageAttempted=true;this.saveNavigation();
 }
 navigationSelect(parent,labelText){
  const label=this.el('label',labelText,parent),select=this.el('select','',label);select.setAttribute('aria-label',labelText);
  for(const [id,name]of [['waze','Waze'],['google','Google Maps'],['apple','Apple Maps (where supported)']])this.option(select,id,name);
  select.value=this.navigationPreferences().preferred;return select;
 }
 buildNavigationSettings(parent){
  const card=this.el('article','',parent);card.className='section-card';this.el('h3','Preferences',card);
  this.el('p','Choose the app used by Directions. Your choice belongs to this HA user and server in this browser/device. No destination or journey history is saved.',card);
  this.button('Directions preferences',card,()=>{this.renderNavigationSettings();this.navSettings.querySelector('select')?.focus();});
  this.navSettings=this.el('div','',card);this.navigationPreferences();this.renderNavigationSettings();
 }
 renderNavigationSettings(){
  if(!this.navSettings||!this.navPrefs)return;const box=this.navSettings;box.replaceChildren();
  const select=this.navigationSelect(box,'Preferred navigation app');
  select.addEventListener('change',()=>{const app=select.value;this.setNavigationProvider(app);this.navSettings.querySelector('select')?.focus({preventScroll:true});});
  this.button('Save navigation preference',box,()=>{this.setNavigationProvider(select.value);this.navSettings.querySelector('select')?.focus({preventScroll:true});});
  this.stationChangeSettings(box);
  const status=this.el('p',this.navigationStorageMessage(),box);status.className='detail';status.setAttribute('role','status');

 }
 navigationPoint(row){
  const d=row?.directions;
  if(!d||d.coordinate_basis!=='provider_station_record'||!/^([a-f0-9]{64})$/.test(d.station_key||'')||d.provider!==row.provider||d.station_code!==row.station_code||d.source_domain!==row.source_domain||![d.latitude,d.longitude].every(v=>typeof v==='number'&&Number.isFinite(v))||Math.abs(d.latitude)>90||Math.abs(d.longitude)>180||(d.latitude===0&&d.longitude===0))return null;
  return d;
 }
 navigationUrl(row,app){
  const d=this.navigationPoint(row);if(!d)return null;
  const templates={google:['https://www.google.com/maps/dir/',{api:'1',destination:`${d.latitude},${d.longitude}`,travelmode:'driving',dir_action:'navigate'}],waze:['https://waze.com/ul',{ll:`${d.latitude},${d.longitude}`,navigate:'yes'}],apple:['https://maps.apple.com/directions',{destination:`${d.latitude},${d.longitude}`,mode:'driving'}]};
  if(!Object.hasOwn(templates,app))return null;const [base,params]=templates[app],url=new URL(base);url.search=new URLSearchParams(params).toString();return url.href;
 }
 updateDirectionLinks(){for(const a of this.shadowRoot.querySelectorAll('a.directions-button'))this.updateDirectionLink(a);}
 updateDirectionLink(a){
  const href=this.navigationUrl(a.fpaStation,this.navigationPreferences().preferred);
  if(href&&this.userId){a.href=href;a.removeAttribute('aria-disabled');a.setAttribute('aria-label','Directions to '+a.fpaStation.station_name);}
  else{a.removeAttribute('href');a.setAttribute('aria-disabled','true');a.setAttribute('aria-label','Directions unavailable: no validated source station coordinates.');}
 }
 directionsAction(parent,row,compact=false,icon=false){
  const wrap=this.el('div','',parent);wrap.className='directions-actions';
  const action=this.el('a',icon?'':'Directions',wrap);action.className='directions-button';action.fpaStation=row;
  if(icon){wrap.classList.add('card-navigation');this.icon('navigate',action);}
  action.target='_blank';action.rel='noopener noreferrer';action.referrerPolicy='no-referrer';this.updateDirectionLink(action);
  const generation=this.navGeneration;
  action.addEventListener('click',event=>{
   if(generation!==this.navGeneration||!this.userId||!this.ready||!this.isDisplayEligible(row)||!this.navigationUrl(row,this.navPrefs.preferred)){event.preventDefault();return;}
   // One native HTTPS anchor activation; no async open, install probe or redirect.
   this.updateDirectionLink(action);this.navHandoff={trigger:action,scroll:this.scrollTop};
   this.navStatus.textContent='If the app or website is unavailable, return here and use Directions preferences in Find fuel. Opening a link does not confirm directions started.';
  });
  if(!this.navigationPoint(row)&&!icon){const reason=this.el('span','Directions unavailable: no validated source station coordinates.',wrap);reason.className='detail';}
  else if(!compact)this.button('Change app',wrap,event=>this.showDirections(row,event.currentTarget));
  if(!this.navStatus){this.navStatus=this.el('p','',this.pages.find);this.navStatus.className='detail';this.navStatus.setAttribute('role','status');}
  return action;
 }
 closeDirections(restore=true){
  const dialog=this.navDialog,trigger=this.navTrigger;this.navDialog=null;this.navTrigger=null;
  if(dialog){dialog.close();dialog.remove();}if(restore&&trigger?.isConnected)trigger.focus({preventScroll:true});
 }
 showDirections(row,trigger){
  if(!this.ready||!this.navigationPoint(row)||!trigger.isConnected)return;
  this.closeDirections(false);const dialog=this.el('dialog');dialog.className='navigation-dialog';this.navDialog=dialog;this.navTrigger=trigger;
  const heading=this.el('h2','Directions app',dialog);heading.id='directions-title';dialog.setAttribute('aria-labelledby',heading.id);
  this.el('p',row.station_name,dialog).className='navigation-station';
  const select=this.navigationSelect(dialog,'Directions with');
  const status=this.el('p',this.navigationStorageMessage(),dialog);status.className='detail';status.setAttribute('role','status');
  const save=this.button('Use selected app',dialog,()=>{this.setNavigationProvider(select.value);status.textContent=this.navigationStorageMessage();this.closeDirections();});
  const cancel=this.button('Cancel',dialog,()=>this.closeDirections());
  this.el('p','Applies to Directions on every station in this browser/device. If storage is unavailable, the choice lasts for this FPA session. Only station coordinates are sent; the app chooses your starting point. Live pump price & availability are not confirmed.',dialog).className='detail';
  this.el('p','Apple Maps is available where supported; a website may offer only a preview. If the app or website is unavailable, choose Waze or Google Maps here.',dialog).className='detail';
  dialog.addEventListener('keydown',event=>{if(event.key!=='Tab'||event.ctrlKey||event.altKey||event.metaKey)return;const active=this.shadowRoot.activeElement,target=event.shiftKey&&active===select?cancel:!event.shiftKey&&active===cancel?select:null;if(target){event.preventDefault();target.focus();}});
  dialog.addEventListener('cancel',event=>{event.preventDefault();this.closeDirections();});dialog.showModal();select.focus();
 }
 link(text,href,parent){const a=this.el('a',text,parent);a.href=href;return a;}
 icon(name,parent){
  const paths={fuel:['M5 20V5a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v15M3 20h14M7 6h6v5H7zM15 7l4 3v6a2 2 0 0 0 4 0V9l-3-3'],location:['M12 22s8-8 8-14a8 8 0 1 0-16 0c0 6 8 14 8 14z','M15 8a3 3 0 1 1-6 0a3 3 0 0 1 6 0'],sources:['M3 6c0-5 18-5 18 0s-18 5-18 0zM3 6v6c0 5 18 5 18 0V6M3 12v6c0 5 18 5 18 0v-6'],settings:['M5 3v18M12 3v18M19 3v18M2 8h6M9 16h6M16 8h6'],search:['M16 10a6 6 0 1 1-12 0a6 6 0 0 1 12 0zM15 15l6 6'],clock:['M22 12a10 10 0 1 1-20 0a10 10 0 0 1 20 0zM12 6v6l4 2'],info:['M22 12a10 10 0 1 1-20 0a10 10 0 0 1 20 0zM12 10v7M12 6v1'],help:['M22 12a10 10 0 1 1-20 0a10 10 0 0 1 20 0zM9 9a3 3 0 1 1 4 2.8c-1 .4-1 1.2-1 2.2M12 17h.01'],navigate:['M21 3L3 10l7 3 3 8z'],chevron:['M8 4l8 8-8 8']};
  paths.back=['m9 14-5-5 5-5','M20 20v-7a4 4 0 0 0-4-4H4'];paths.exit=['M6 6l12 12M18 6L6 18'];
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','fpa-icon');svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.8');svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
  for(const d of paths[name]||paths.info){const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',d);svg.append(path);}parent.append(svg);return svg;
 }
 decorateNavigation(control,name,label){
  this.icon(name,control);control.classList.add('nav-icon');
  control.setAttribute('aria-label',label);control.title=label;
 }
 decorateSections(){
  for(const [id,icon]of [['locations','location'],['stats','sources'],['settings','settings']])for(const h of this.pages[id].querySelectorAll('h2')){if(h.querySelector('svg'))continue;const svg=this.icon(icon,h);h.prepend(svg);}
  for(const label of this.shadowRoot.querySelectorAll('label'))if(label.querySelector('select'))label.classList.add('select-field');
 }
 sourceInformation(info){
  if(info.notices?.length)return info;
  const entry=Object.values(this.catalog.notice_presentation?.sources||{}).find(x=>x.source===info.source);
  return entry?{...info,licence_url:info.licence_url||entry.licence_url,notices:entry.required_notices||[],link_label:entry.link_label||'Source / terms'}:info;
 }
 rowInformation(row){
  if(row.compliance)return row.compliance;
  const meta=this.catalog.notice_presentation?.sources?.[row.provider];
  return meta?{source:meta.source,licence_url:meta.licence_url,notices:meta.required_notices||[],link_label:meta.link_label||'Source / terms'}:{source:row.source_domain,notices:[]};
 }
 collectionRule(info){
  // Sharing is opt-in, scope-limited and pinned to the exact known notice set.
  // A changed/missing/extra notice, source or instrument keeps the per-card copy.
  const same=(notice,t)=>{
   if(notice.id!==t.id||notice.template_sha256!==t.template_sha256)return false;
   if(notice.text===t.text)return true;
   if(notice.year_resolved!==true||!t.text.includes('[year]'))return false;
   const [start,end]=t.text.split('[year]'),year=notice.text.slice(start.length,notice.text.length-end.length);
   return /^\d{4}$/.test(year)&&Number(year)>=1900&&Number(year)<=2100&&notice.text===start+year+end;
  };
  return (this.catalog.notice_presentation?.collection_rules||[]).find(rule=>
   rule.placement==='expanded_same_result_collection'&&(info.policy_id||null)===rule.policy_id&&info.source===rule.source&&info.licence_url===rule.licence_url&&
   Array.isArray(info.notices)&&info.notices.length===rule.templates.length&&rule.templates.every(t=>info.notices.some(n=>same(n,t))));
 }
 relativeTime(value){
  if(!FpaDateTime.parse(value))return 'Time unavailable';
  const seconds=(Date.parse(value)-Date.now())/1000,absolute=Math.abs(seconds),unit=absolute<3600?'minute':absolute<86400?'hour':'day';
  const step=unit==='minute'?60:unit==='hour'?3600:86400;
  return new Intl.RelativeTimeFormat(this.presentation().locale,{numeric:'auto',style:'short'}).format(Math.round(seconds/step),unit);
 }
 async api(operation,payload={}){
  if(!this._hass?.user?.id)throw Error('signed_out');
  const generation=this.navGeneration;
  try{return await this._hass.callApi('POST','fuel_prices_atlas/fuelcheck_review',{operation,payload});}
  catch(error){
   if(error?.status_code===401&&generation===this.navGeneration){this.clear();this.userId=null;}
   const reason=error?.body?.error;
   if(operation==='catalog'&&error?.status_code===503&&reason==='offline_source_unavailable')throw Error(reason);
   if(operation==='favourite_save'&&['favourite_duplicate','favourite_limit'].includes(reason))throw Error(reason);
   if(operation.startsWith('identity_')&&['identity_episode_requires_new_favourite','identity_location_confirmation_required','identity_review_changed','identity_retirement_plan_changed'].includes(reason))throw Error(reason);
   throw Error(error?.status_code===409?'search_inputs_changed':'local_request_failed');
  }
 }
 async initialCatalog(){
  let timer;
  try{return await Promise.race([this.api('catalog'),new Promise((_,reject)=>{
   timer=setTimeout(()=>reject(Error('catalog_timeout')),30000);
  })]);}finally{clearTimeout(timer);}
 }
 async refreshSourceStatus(){
  if(!this.ready||this.statusBusy)return;
  const user=this.userId,server=this.server,generation=this.sequence;this.statusBusy=true;
  try{const value=await this.api('status');if(!this.ready||user!==this.userId||server!==this.server||generation!==this.sequence)return;this.sourceDomains=value.domains||{};this.renderSources(this.catalog.source_licences||[],this.sourceDomains);if(this.data){this.data={...this.data,domains:Object.fromEntries(Object.entries(this.data.domains||{}).map(([code,details])=>[code,this.sourceDomains[code]||details]))};this.renderPriceStatus();}this.loadIssues?.();}
  catch{/* Retain the last observed status; never infer a successful update. */}
  finally{this.statusBusy=false;}
 }
 // Daily summary has its own fixed/default context; Find fuel stays mounted.
 overviewHeading(){
  const product=this.catalog.products.find(p=>p.code===this.overviewContext?.fuel);
  const name=(product?.label||'Selected fuel').trim();return /\bfuel\b/i.test(name)?name:name+' Fuel';
 }
 buildOverview(main){
  this.overview=this.el('section','',main);this.overview.id='overview';this.overview.setAttribute('aria-label','Fuel overview');main.insertBefore(this.overview,this.sectionNav);
  const preset=this.catalog.presets.find(p=>p.id===this.catalog.default_origin)||this.catalog.presets.find(p=>p.id==='home');
  this.overviewContext=preset?{enabled:true,mode:'unified',fuel:this.fuel.value,radius_km:Number(this.catalog.default_radius??30),origin:{preset:preset.id}}:null;
  this.overviewTitle=this.el('h2',this.overviewHeading(),this.overview);this.overviewTitle.className='overview-title';
  this.overviewRank='nearest';this.overviewSaved=false;this.overviewStorageAttempted=false;
  this.overviewKey='fpa.overview.order.v1.'+JSON.stringify([this.server,this.userId]);
  try{const rank=localStorage.getItem(this.overviewKey);if(['nearest','cheapest'].includes(rank)){this.overviewRank=rank;this.overviewSaved=true;}}catch{/* Session choice remains usable. */}
  this.el('p',preset?preset.label+' · '+this.distance(this.overviewContext.radius_km,0):'Set Home or a default location in FPA settings.',this.overview).className='overview-location';
  const choices=this.el('div','',this.overview);choices.className='rank overview-rank';choices.setAttribute('role','group');choices.setAttribute('aria-label','Overview station order');this.overviewButtons={};
  for(const [rank,label]of [['cheapest','Cheapest'],['nearest','Nearest']])this.overviewButtons[rank]=this.button(label,choices,()=>this.chooseOverviewRank(rank));
  this.overviewStorage=this.el('p','',this.overview);this.overviewStorage.className='detail';this.overviewStorage.setAttribute('role','status');this.overviewPreferenceMessage();
  this.overviewFreshness=this.el('p','Reading saved prices from Home Assistant.',this.overview);this.overviewFreshness.className='overview-freshness';this.overviewFreshness.setAttribute('role','status');
  this.overviewResults=this.el('div','',this.overview);this.overviewResults.className='overview-results';this.overviewResults.setAttribute('aria-label','Top matching cached stations');
  this.overviewNotices=this.el('div','',main);main.insertBefore(this.overviewNotices,this.backBar);this.overviewNotices.className='overview-notices';
  const actions=this.el('div','',this.overview);actions.className='overview-actions';this.button('Find more stations',actions,()=>this.findMoreOverview());this.button('Refresh summary',actions,()=>this.searchOverview());
  const help=this.el('p','Refresh summary reads saved prices in Home Assistant; it does not request newer prices from a provider. ',this.overview);help.className='detail';this.sectionLink('Review updates in Sources & status','sources',help);
  const directions=this.el('p','Directions uses your navigation app preference. ',this.overview);directions.className='detail';this.sectionLink('Choose app in Settings','settings',directions);
  this.el('p','Live pump price & availability are not confirmed.',this.overview).className='detail';
 }
 overviewPreferenceMessage(){
  this.overviewStorage.textContent=this.overviewSaved?'Order remembered in this browser/device.':this.overviewStorageAttempted?'Order could not be saved; applies only to this FPA session.':'Order is remembered in this browser/device when storage is available.';
  for(const [key,b]of Object.entries(this.overviewButtons))b.setAttribute('aria-pressed',String(key===this.overviewRank));
 }
 chooseOverviewRank(rank){
  if(!['nearest','cheapest'].includes(rank))return;this.overviewRank=rank;this.overviewSaved=false;this.overviewStorageAttempted=true;
  try{localStorage.setItem(this.overviewKey,rank);if(localStorage.getItem(this.overviewKey)!==rank)throw Error('storage_unverified');this.overviewSaved=true;}catch{/* Session only. */}
  this.overviewPreferenceMessage();this.searchOverview();
 }
 async searchOverview(){
  if(!this.ready||!this.overview)return;
  if(this.overviewRequest){this.overviewSequence=(this.overviewSequence||0)+1;this.overviewRequest.again=true;return;}
  const request=this.overviewRequest={again:false},token=this.overviewSequence=(this.overviewSequence||0)+1,generation=this.navGeneration;
  this.overviewData=null;this.overviewResults.replaceChildren();this.overviewNotices.replaceChildren();this.overviewFreshness.removeAttribute('title');this.overviewFreshness.textContent='Reading saved prices from Home Assistant.';this.overviewResults.setAttribute('aria-busy','true');
  try{
   if(this.overviewContext)this.overviewContext.enabled=true;
   if(!this.overviewContext){this.overviewFreshness.textContent='Choose a Home or default location to see nearby prices.';return;}
   const data=await this.api('query',{...this.overviewContext,...(this.catalog.paged_results?{browse:{ranking:this.overviewRank,offset:0,limit:this.pageSize()}}:{})});
   if(token!==this.overviewSequence||generation!==this.navGeneration||!this.ready)return;
   this.overviewData=data;this.renderOverview();
  }catch{if(token===this.overviewSequence&&generation===this.navGeneration&&this.ready)this.overviewFreshness.textContent='Cached summary unavailable. Try Refresh summary or Find fuel.';}
  finally{
   if(token===this.overviewSequence&&this.overviewResults)this.overviewResults.setAttribute('aria-busy','false');
   if(this.overviewRequest===request){this.overviewRequest=null;if(request.again&&this.ready&&this.overview)this.searchOverview();}
  }
 }
 renderOverview(){
  this.closeDirections(false);this.overviewResults.replaceChildren();this.overviewNotices.replaceChildren();this.overviewFreshness.removeAttribute('title');
  const data=this.overviewData,rows=(data.results||data[this.overviewRank]||[]).slice(0,3),groups=new Map();
  if(!rows.length){
   this.overviewFreshness.textContent=this.emptyOverviewExplanation(data);return;
  }
  const times=rows.map(r=>r.acquired_utc),valid=times.every(t=>FpaDateTime.parse(t));
  const oldest=valid?times.reduce((a,b)=>Date.parse(a)<Date.parse(b)?a:b):null;
  this.overviewFreshness.textContent='Showing saved prices. '+(valid?'Oldest FPA retrieval: '+this.presentation().instant(oldest)+' ('+this.relativeTime(oldest)+').':'Retrieval time unavailable for one or more displayed prices.');
  for(const row of rows){
   const card=this.el('article','',this.overviewResults);card.className='overview-station';card.dataset.station=row.station_code;
   this.stationName('h2',row,card);const price=this.price(row),amount=this.el('p',price.text,card);amount.className='overview-price';amount.setAttribute('aria-label',price.label);if(price.unit)this.el('small',' '+price.unit,amount);
   this.el('p',this.distance(row.distance_km)+' away',card).className='detail';if(this.isDelayed(row))this.delayedIndicator(card,row);this.directionsAction(card,row);
   const info=this.rowInformation(row),rule=this.collectionRule(info),source=this.catalog.notice_presentation?.sources?.[row.provider]?.short_source||info.source;
   if(rule){const key=JSON.stringify([rule.id,info]);if(!groups.has(key))groups.set(key,{info,rows:[],id:'overview-notice-'+groups.size});const group=groups.get(key);group.rows.push(row);const sourceLink=this.link('Source: '+source,'#'+group.id,card);sourceLink.className='detail';sourceLink.addEventListener('click',e=>{e.preventDefault();const target=this.shadowRoot.getElementById(group.id);target?.scrollIntoView({block:'start'});target?.focus({preventScroll:true});});}
   else{this.el('p','Source: '+source,card).className='detail';this.renderNotices(card,info);this.suppliedMetadata(card,row,'overview-metadata-'+rows.indexOf(row));}
  }
  if(groups.size)this.el('h2','Source information for these prices',this.overviewNotices);
  for(const {info,rows:groupRows,id}of groups.values()){const block=this.el('section','',this.overviewNotices);block.id=id;block.tabIndex=-1;this.renderNotices(block,info);for(const row of groupRows)this.suppliedMetadata(block,row,'overview-metadata-'+rows.indexOf(row));}
 }
 findMoreOverview(){
  if(this.overviewContext){const c=this.overviewContext;this.origin.value=c.origin.preset;this.origin.dispatchEvent(new Event('change'));this.fuel.value=c.fuel;this.radius.value=String(c.radius_km);this.rank=this.overviewRank;this.saveSearch();this.search();}
  this.showSection('find');
 }

 async initialize(){
  const generation=++this.sequence;this.el('style',FPA_STYLE+FPA_COMPACT_STYLE+FPA_IPAD_STYLE+FPA_HEADER_STYLE+FPA_SOURCES_STYLE+FPA_USER_UX_STYLE+FPA_DEV44_STYLE+FPA_DEV59_STYLE);
  const loading=this.el('p','Loading FPA settings.');loading.setAttribute('role','status');
  // A same-origin exit remains available if local settings cannot load.
  const fallback=this.homeAssistantExit(this.shadowRoot);
  try{
   const catalog=await this.initialCatalog();if(generation!==this.sequence)return;loading.remove();this.catalog=catalog;
   const main=this.el('main'),header=this.el('header','',main),image=this.el('img','',header);image.src='/fuel-prices-atlas-icon.png';image.alt='';image.width=64;image.height=64;
   const title=this.el('div','',header);title.className='product-identity';const line=this.el('div','',title);line.className='product-title';this.brandHeading=this.el('h1','Fuel Prices Atlas',line);const release=this.el('span','',line);release.className='release-meta';this.el('span','BETA',release).className='lifecycle-badge';
   const installed=typeof catalog.integration_version==='string'&&catalog.integration_version.trim()?catalog.integration_version:'Version unavailable';this.el('span',installed,release).className='header-version';
   if(catalog.integration_version&&catalog.integration_version!==FPA_FRONTEND_BUILD)this.el('p','Frontend and integration versions differ. Reload this Home Assistant page to load the installed frontend.',main).setAttribute('role','alert');
   fallback.remove();this.headerExit=this.homeAssistantExit(header);
   const nav=this.el('nav','',main);nav.className='sections';nav.setAttribute('aria-label','FPA sections');this.sectionNav=nav;this.pages={};this.sectionLinks={};
   this.backBar=this.el('nav','',main);this.backBar.className='section-back';this.backBar.setAttribute('aria-label','FPA section navigation');
   this.backButton=this.button('',header,()=>this.backSection());this.backButton.className='header-back';this.decorateNavigation(this.backButton,'back','Back');header.insertBefore(this.backButton,this.headerExit);
   this.sectionName=this.el('span','',this.backBar);this.sectionName.setAttribute('aria-hidden','true');
   for(const [id,label,icon] of [['find','Find fuel','fuel'],['locations','Locations','location'],['stats','Stats','sources'],['settings','Settings','settings']]){
    const a=this.link('',`#fpa-${id}`,nav);this.icon(icon,a);this.el('span',label,a);this.sectionLinks[id]=a;
    a.addEventListener('click',e=>{e.preventDefault();this.showSection(id);});
    const page=this.el('section','',main);page.id=id;page.setAttribute('aria-label',label);page.tabIndex=-1;this.pages[id]=page;
   }
   this.buildSearch(this.pages.find);this.restoreSearch();this.buildLocations();this.buildOverview(main);
   this.buildSettings();this.buildStats();this.installContextHelp();
   this.renderSources(catalog.source_licences||[]);this.decorateSections();this.startSectionNavigation();this.ready=true;
   if(!this.searchFallback&&this.origin.value!=='device')this.search();
   this.timer=setInterval(()=>{
    if(!this.ready||document.visibilityState==='hidden')return;
    this.expireDisplayedPrices();
    if(this.section==='settings'&&this.manageSources.open){this.refreshSourceStatus();return;}
    if(this.section==='stats'||this.favouritesSelected&&this.section==='find'){this.refreshMonitors();return;}
    if(this.origin.value==='device'){this.updateDisplayedAges();return;}
    if(!this.busy&&!this.editor.open&&!this.navDialog&&!this.navHandoff&&this.mode.value!=='archive'
       &&(this.section==='home'||this.section==='find'))this.search(false,{refresh:true});
   },60000);
  }catch(error){if(generation===this.sequence){loading.textContent=error.message==='catalog_timeout'
    ?'FPA settings are taking too long to respond. Reload this page after checking Home Assistant; no provider request was made.'
    :error.message==='offline_source_unavailable'
    ?'Fuel search is unavailable. If only provider connections are configured, add the Fuel search setup in Settings → Devices & services. Provider Updates can stay off.'
    :'FPA settings could not load. Check integration setup and same-origin Home Assistant access.';
   loading.setAttribute('role','alert');if(error.message!=='catalog_timeout')this.button('Retry local settings',this.shadowRoot,()=>{this.clear();this.initialize();});}}
 }
 // Section history contains opaque client ownership and an index only. Search
 // controls, result data, focus and scroll positions stay in this element.
 // The URL and HA's own history fields remain unchanged. Native WebView Back
 // and browser Back use the same popstate path; no extra native back handler.
 startSectionNavigation(){
  this.stopSectionNavigation();this.sectionOwner=Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-');this.sectionUrl=location.href;
  this.sectionTrail=['home'];this.sectionIndex=0;this.sectionViews={};this.sectionHistory=false;
  try{if(history.state===null||typeof history.state==='object'&&!Array.isArray(history.state)){this.writeSectionHistory(0,false);this.sectionHistory=true;}}catch{/* In-memory Back remains available when history is unavailable. */}
  this.onSectionPop=()=>{
   this.sectionBackPending=false;this.backButton.disabled=false;
   if(location.href!==this.sectionUrl)return;
   const state=history.state?.fpaSectionNavigation;
   if(state?.owner!==this.sectionOwner||!Number.isInteger(state.index)||!this.sectionTrail[state.index])return;
   this.sectionIndex=state.index;
   this.renderSection(this.sectionTrail[state.index],true,true);
  };
  window.addEventListener('popstate',this.onSectionPop);this.renderSection('home',false);
 }
 writeSectionHistory(index,push){
  const state={...history.state,fpaSectionNavigation:{owner:this.sectionOwner,index}};
  history[push?'pushState':'replaceState'](state,'',this.sectionUrl);
 }
 stopSectionNavigation(){
  window.removeEventListener('popstate',this.onSectionPop);
  // On sign-out/disconnect remove only our current marker, never HA state.
  if(this.sectionOwner&&history.state?.fpaSectionNavigation?.owner===this.sectionOwner)try{const state={...history.state};delete state.fpaSectionNavigation;history.replaceState(state,'');}catch{/* History may be disabled. */}
  this.sectionOwner=null;this.sectionTrail=null;this.sectionViews=null;this.sectionBackPending=false;
 }
 showSection(id){
  if(!this.pages||(!Object.hasOwn(this.pages,id)&&id!=='home')||id===this.section||this.sectionBackPending)return;
  const index=this.sectionIndex+1;
  if(this.sectionHistory&&location.href===this.sectionUrl)try{this.writeSectionHistory(index,true);}catch{this.sectionHistory=false;}
  this.sectionTrail=this.sectionTrail.slice(0,index);this.sectionTrail.push(id);this.sectionIndex=index;
  this.renderSection(id,true);
 }
 backSection(){
  if(this.sectionBackPending||!this.sectionIndex)return;
  const state=history.state?.fpaSectionNavigation;
  if(this.sectionHistory&&location.href===this.sectionUrl&&state?.owner===this.sectionOwner&&state.index===this.sectionIndex){
   this.sectionBackPending=true;this.backButton.disabled=true;history.back();return;
  }
  // Never call browser Back against an entry we do not own.
  this.sectionIndex--;this.renderSection(this.sectionTrail[this.sectionIndex],true,true);
 }
 renderSection(id,focus=true,restore=false){
  if(this.sectionViews&&this.section)this.sectionViews[this.section]={scroll:this.scrollTop,focus:this.shadowRoot.activeElement};
  this.closeDirections(false);this.section=id;
  if(id==='sources'&&this.ready)this.refreshSourceStatus();
  this.sectionNav.hidden=id!=='home';this.sectionNav.inert=id!=='home';this.backBar.hidden=id==='home';this.backButton.hidden=id==='home';this.backBar.hidden=id!=='find';
  this.overview.hidden=id!=='home';this.overviewNotices.hidden=id!=='home';this.overviewTitle.textContent=this.overviewHeading();
  this.sectionName.textContent=this.pages[id]?.getAttribute('aria-label')||'';
  for(const [key,page]of Object.entries(this.pages)){page.hidden=key!==id;if(key===id)this.sectionLinks[key].setAttribute('aria-current','page');else this.sectionLinks[key].removeAttribute('aria-current');}
  const view=this.sectionViews?.[id];this.scrollTop=view?.scroll||0;
  if(focus){const saved=restore&&view?.focus;const target=saved?.isConnected&&saved.checkVisibility()?saved:id==='home'?this.sectionLinks.find:this.pages[id];target.focus({preventScroll:true});}
 }
 option(select,value,label){const n=this.el('option',label,select);n.value=value;}
 buildSearch(parent){
  this.editor=this.el('details','',parent);this.editor.className='search';this.editor.open=true;this.summary=this.el('summary','Change search',this.editor);this.summary.className='search-summary';this.summary.hidden=true;this.editor.id='fpa-search-editor';const form=this.el('form','',this.editor);
  let field=0;
  const input=(caption,tag='input',container=form)=>{const l=this.el('label','',container),text=this.el('span',caption,l);text.id='field-label-'+(++field);const control=this.el(tag,'',l);control.setAttribute('aria-labelledby',text.id);return control;};
  this.origin=input('Location','select');
  this.populateOrigins();
  const initial=this.localHttpHomeFallback()?this.defaultSearchHome()?.id:this.catalog.default_origin;
  if(initial)this.origin.value=initial;
  this.deviceBox=this.el('div','',form);this.deviceBox.className='advanced device-location';this.deviceBox.hidden=true;
  this.deviceStatus=this.el('p','',this.deviceBox);this.deviceStatus.id='device-location-status';this.deviceStatus.setAttribute('role','status');this.deviceStatus.setAttribute('aria-live','polite');this.deviceStatus.setAttribute('aria-atomic','true');
  this.deviceRefresh=this.button('Use device location',this.deviceBox,()=>this.requestDeviceLocation(true));this.deviceRefresh.setAttribute('aria-describedby','device-location-status');
  this.devicePrecise=this.button('Try higher accuracy',this.deviceBox,()=>this.requestDeviceLocation(true,true));this.devicePrecise.hidden=true;this.devicePrecise.setAttribute('aria-describedby','device-location-status device-accuracy-help');this.devicePrecise.title='May take longer and use more battery; does not override device permissions.';
  this.comparisonNotice=this.el('p','',this.deviceBox);this.comparisonNotice.className='detail comparison-notice';this.comparisonNotice.hidden=true;
  const deviceHelp=this.el('details','',this.deviceBox);deviceHelp.className='device-help';this.el('summary','Location privacy & alternatives',deviceHelp);this.el('p','A reduced-precision point from this device is sent to your authenticated HA cached search; kept only while this page is active. No FPA tracking or history. Your browser/OS supplies location under its own permissions. If unavailable, choose Home, a saved place or Other temporary location.',deviceHelp).className='detail';const accuracyHelp=this.el('p','Higher accuracy is an explicit one-time retry. It may take longer or use more battery; your browser/OS may return the same approximate fix. It does not override your location permissions.',deviceHelp);accuracyHelp.id='device-accuracy-help';accuracyHelp.className='detail';this.helpDocumentation(deviceHelp,'FIND_FUEL.md',true);this.deviceState='idle';this.renderDeviceLocation();
  this.fuel=input('Fuel type','select');this.fuel.classList.add('search-fuel-colour');for(const p of this.catalog.products)this.option(this.fuel,p.code,p.label);this.fuel.value=this.catalog.products.find(p=>p.code===this.catalog.default_fuel)?.code||this.catalog.products.find(p=>p.canonical==='premium_diesel')?.code||this.catalog.products[0]?.code||'';
  this.radius=input('Within (km) radius');this.radius.classList.add('search-radius-colour');this.radius.type='number';this.radius.min='0';this.radius.max='500';this.radius.step='any';this.radius.value=String(this.catalog.default_radius??30);
  this.submit=this.el('button','Find fuel',form);this.submit.type='submit';
  this.manual=this.el('div','',form);this.manual.className='advanced advanced-grid';this.lat=input('Latitude','input',this.manual);this.lat.type='number';this.lat.min='-90';this.lat.max='90';this.lat.step='any';this.lon=input('Longitude','input',this.manual);this.lon.type='number';this.lon.min='-180';this.lon.max='180';this.lon.step='any';
  this.lookupBox=this.el('div','',form);this.lookupBox.className='advanced advanced-grid station-lookup';
  this.address=input('Enter Station name, address or suburb','input',this.lookupBox);this.address.maxLength=120;
  this.button('Find stations',this.lookupBox,()=>this.lookup());
  this.addressMatches=input('Select a station','select',this.lookupBox);
  this.option(this.addressMatches,'','Choose a match');
  this.lookupStatus=this.el('p','',this.lookupBox);this.lookupStatus.className='station-lookup-status';this.lookupStatus.setAttribute('role','status');
  this.mode={value:'unified'};
  parent.append(this.deviceBox);this.message=this.el('p','',parent);this.message.className='error';this.message.setAttribute('role','alert');this.notice=this.el('p','',parent);this.notice.className='notice';this.notice.setAttribute('role','status');
  const tools=this.el('div','',parent);tools.className='result-tools';const rank=this.el('div','',tools);rank.className='rank';rank.setAttribute('role','group');rank.setAttribute('aria-label','Order eligible results');this.rankButtons={};
  for(const [key,label]of [['nearest','Nearest'],['cheapest','Cheapest']]){const b=this.button(label,rank,()=>{this.rank=key;this.saveSearch();this.search();});b.setAttribute('aria-pressed',String(key===this.rank));this.rankButtons[key]=b;}
  const change=this.button('Change search',rank,()=>{this.editor.open=!this.editor.open;change.setAttribute('aria-expanded',String(this.editor.open));});change.className='change-search';change.setAttribute('aria-controls',this.editor.id);change.setAttribute('aria-expanded',String(this.editor.open));
  this.useHomeButton=this.button('Use home',rank,()=>this.useSearchHome());this.useHomeButton.className='change-search';this.useHomeButton.hidden=true;
  this.priceStatus=this.el('p','',tools);this.priceStatus.className='price-status';this.priceStatus.setAttribute('role','status');this.priceStatus.setAttribute('aria-live','polite');rank.style.flexWrap='wrap';
  this.editor.addEventListener('toggle',()=>change.setAttribute('aria-expanded',String(this.editor.open)));
  rank.setAttribute('aria-label','Search controls');
  parent.insertBefore(tools,this.editor);
  this.resultContext=this.el('p','',tools);this.resultContext.className='result-context';this.resultContext.setAttribute('aria-label','Applied search');tools.prepend(this.resultContext);this.sourceSummary=this.el('p','',parent);this.sourceSummary.className='source-summary';this.count=this.el('p','Checking cached prices…',tools);this.count.setAttribute('role','status');this.count.setAttribute('aria-live','polite');
  this.sourceLegend=this.el('section','',parent);this.sourceLegend.className='source-legend';this.sourceLegend.hidden=true;this.sourceLegend.setAttribute('aria-label','Sources in these results');this.sourceAnnouncement=this.el('span','',parent);this.sourceAnnouncement.className='sr-only';this.sourceAnnouncement.setAttribute('role','status');this.sourceAnnouncement.setAttribute('aria-live','polite');this.results=this.el('div','',parent);this.results.className='results';this.results.setAttribute('aria-label','Eligible stations');this.resultNotices=this.el('section','',parent);this.resultNotices.className='collection-notices';this.resultNotices.setAttribute('aria-label','Notices accompanying displayed results');const pager=this.el('div','',parent);pager.className='pager';this.more=this.button('Show more',pager,()=>{if(!this.busy&&this.rows.length<(this.data?.page?.total||0))this.search(true);});this.more.hidden=true;this.end=this.el('span','',pager);parent.append(this.sourceSummary);parent.append(this.resultNotices);parent.append(this.notice);
  this.searchStatus=this.el('p','',parent);this.searchStatus.className='detail';this.searchStatus.setAttribute('role','status');
  this.link('Data sources & licences','#fpa-sources',parent).addEventListener('click',e=>{e.preventDefault();this.showSection('sources');});
  const visibility=()=>{this.manual.hidden=this.origin.value!=='coordinates'||!this.manualCoordinates;this.lookupBox.hidden=this.origin.value!=='lookup';this.deviceBox.hidden=this.origin.value!=='device';};
  visibility();this.origin.addEventListener('change',()=>{
   this.automaticLocalHome=false;this.lookupSequence++;this.lookupStatus.textContent='';
   if(this.origin.value!=='coordinates'){this.manualCoordinates=false;this.origin.querySelector('option[value="coordinates"]')?.remove();}
   this.resetDeviceLocation();visibility();this.searchFallback=false;this.searchStatus.textContent='';this.message.textContent='';this.updateUseHome();
  });
  for(const control of [this.origin,this.lat,this.lon,this.fuel,this.radius])control.addEventListener('change',()=>this.invalidate());for(const control of [this.lat,this.lon,this.radius])control.addEventListener('input',()=>this.invalidate());
  this.address.addEventListener('input',()=>{this.lookupSequence++;this.clearStationMatches();this.message.textContent='';if(this.origin.value==='lookup')this.invalidate();});
  this.address.addEventListener('keydown',event=>{if(event.key==='Enter'&&!event.isComposing){event.preventDefault();this.lookup();}});
  this.addressMatches.addEventListener('change',()=>{this.place=this.addressMatches.value;this.message.textContent='';this.lookupStatus.textContent='';this.invalidate();});
  form.addEventListener('submit',e=>{e.preventDefault();this.submitSearch();});
 }
 searchKey(){return 'fpa.search.v1.'+JSON.stringify([this.server,this.userId]);}
 defaultSearchHome(){return this.catalog.presets.find(p=>p.id==='home');}
 // Catalogue Home is fixed, including a point explicitly copied from HA Home.
 // Preserve preset identity/kind; never turn it into a device fix or a coordinate copy.
 searchSelection(){
  const id=this.origin.value;
  if(id==='device')return {kind:'device'};
  if(id==='coordinates')return {kind:'coordinates',latitude:Number(this.lat.value),longitude:Number(this.lon.value)};
  if(id==='lookup')return {kind:'lookup',place:this.place};
  const point=this.catalog.presets.find(p=>p.id===id);
  return point?{kind:'preset',id:point.id,source:point.kind||this.locationKind(point)}:null;
 }
 validSearchState(v){
  if(!v||![1,2].includes(v.version)||!['nearest','cheapest'].includes(v.rank)||!this.catalog.products.some(p=>p.code===v.fuel)||typeof v.radius!=='number'||!Number.isFinite(v.radius)||v.radius<=0||v.radius>500)return false;
  if(v.version===1&&(!['current','delayed','comparison','archive','tomorrow'].includes(v.mode)||typeof v.enabled!=='boolean'))return false;
  if(v.version===2&&typeof v.includeDelayedVictoria!=='boolean')return false;
  const o=v.location;if(!o||typeof o!=='object')return false;
  if(o.kind==='device')return Object.keys(o).length===1;
  if(o.kind==='coordinates')return Object.keys(o).length===3&&[o.latitude,o.longitude].every(n=>typeof n==='number'&&Number.isFinite(n))&&Math.abs(o.latitude)<=90&&Math.abs(o.longitude)<=180;
  if(o.kind==='lookup')return Object.keys(o).length===2&&typeof o.place==='string'&&o.place.length>0&&o.place.length<=256;
  return o.kind==='preset'&&Object.keys(o).length===3&&typeof o.id==='string'&&typeof o.source==='string';
 }
 saveSearch(){
  if(!this.userId||this.searchFallback||this.automaticLocalHome)return;
  const value={version:2,location:this.searchSelection(),fuel:this.fuel.value,radius:Number(this.radius.value),rank:this.rank,includeDelayedVictoria:true};
  if(this.origin.value==='coordinates'&&(!this.lat.value.trim()||!this.lon.value.trim())||!this.radius.value.trim()||!this.validSearchState(value))return;
  try{const json=JSON.stringify(value);localStorage.setItem(this.searchKey(),json);if(localStorage.getItem(this.searchKey())!==json)throw Error('storage_unverified');this.searchStatus.textContent='';}
  catch{this.searchStatus.textContent='Search preferences could not be saved in this browser. This selection lasts for this session only.';}
 }
 unavailableSearch(message){
  this.searchFallback=true;this.invalidate();this.editor.open=true;this.message.textContent=message;this.count.textContent='Choose a location before searching.';this.updateUseHome();
 }
 restoreSearch(){
  this.searchFallback=false;this.manualCoordinates=false;let v;
  const localHttp=this.localHttpHomeFallback();
  this.automaticLocalHome=localHttp&&this.origin.value==='home';
  this.updateUseHome();
  try{const raw=localStorage.getItem(this.searchKey());if(raw===null){this.updateUseHome();return;}if(raw.length>4096)throw Error('oversized');v=JSON.parse(raw);}
  catch{if(!this.automaticLocalHome)this.unavailableSearch('Saved search preferences could not be read. Choose Use Home or select another location before searching.');return;}
  if(!this.validSearchState(v)){if(!this.automaticLocalHome)this.unavailableSearch('Saved search preferences are invalid or obsolete. Choose Use Home or select another location before searching.');return;}
  this.fuel.value=v.fuel;this.radius.value=String(v.radius);this.rank=v.rank;
  for(const [key,b]of Object.entries(this.rankButtons))b.setAttribute('aria-pressed',String(key===this.rank));
  const o=v.location;
  if(o.kind==='device'&&!this.deviceLocationOffered()){
   if(!this.automaticLocalHome){this.origin.value='';this.unavailableSearch('Device location is unavailable here. Choose Home or another location.');}
   return;
  }
  if(o.kind==='preset'){
   const point=this.catalog.presets.find(p=>p.id===o.id);
   if(!point||(point.kind||this.locationKind(point))!==o.source){this.unavailableSearch('The saved search location is no longer available or its source changed. Choose Use Home or select another location before searching.');return;}
   this.origin.value=o.id;
  }else this.selectSearchOrigin(o.kind);
  if(o.kind==='coordinates'){this.lat.value=String(o.latitude);this.lon.value=String(o.longitude);}
  if(o.kind==='lookup'){this.place=o.place;this.option(this.addressMatches,o.place,'Previously selected retained station point');this.addressMatches.value=o.place;}
  this.origin.dispatchEvent(new Event('change'));
  if(o.kind==='device')this.searchStatus.textContent='Current location mode retained. Use device location to obtain a fresh position; no previous GPS coordinates were saved.';
  this.updateUseHome();this.renderSearchSelection();if(v.version===1)this.saveSearch();
 }
 renderSearchSelection(){
  if(!this.resultContext)return;this.resultContext.replaceChildren();if(this.searchFallback)return;
  const a=this.applied||{fuel:this.fuel.value,radius_km:Number(this.radius.value)},o=this.searchSelection();
  if(!o||!Number.isFinite(a.radius_km)||a.radius_km<=0)return;
  let label;
  if(o.kind==='device')label='My current location';
  else if(o.kind==='coordinates')label='Manual point ('+this.lat.value+', '+this.lon.value+')';
  else if(o.kind==='lookup')label='Retained station point';
  else{const point=this.catalog.presets.find(p=>p.id===o.id);label=(o.id===this.defaultSearchHome()?.id?'Home · ':'')+(point?.label||o.id);}
  this.el('span',label+' · ',this.resultContext);this.el('strong',this.catalog.products.find(p=>p.code===a.fuel)?.label||a.fuel,this.resultContext).className='fuel-chip';this.el('span',' · '+this.distance(a.radius_km,20,0)+(this.applied?'':' · Search not applied'),this.resultContext);
 }
 updateUseHome(){if(this.useHomeButton)this.useHomeButton.hidden=!this.defaultSearchHome();}
 useSearchHome(){
  const home=this.defaultSearchHome();if(!home)return;
  this.useLocation(home.id);
 }

 locationKind(point){return point.id==='home'?'home':['saved','public_test'].includes(point.kind)?point.kind:'reference';}
 populateOrigins(){
  const selected=this.origin.value;this.origin.replaceChildren();
  if(this.catalog.presets.some(p=>p.id==='home'))this.option(this.origin,'home','Home');
  if(this.deviceLocationOffered())this.option(this.origin,'device','My current location');
  for(const [kind,label]of [['saved','Saved places'],['reference','Other reference locations']]){
   const points=this.catalog.presets.filter(p=>this.locationKind(p)===kind);if(!points.length)continue;
   const group=this.el('optgroup','',this.origin);group.label=label;for(const p of points)this.option(group,p.id,p.label);
  }
  this.option(this.origin,'lookup','Station address from saved catalogue');
  const retained=this.catalog.presets.find(p=>p.id===selected&&this.locationKind(p)==='public_test');
  if(retained)this.option(this.origin,retained.id,retained.label+' (existing reference selection)');
  if(selected==='coordinates'||[...this.origin.options].some(p=>p.value===selected))this.selectSearchOrigin(selected);
 }
 selectSearchOrigin(id){
  if(id==='coordinates'&&!this.origin.querySelector('option[value="coordinates"]'))this.option(this.origin,id,'Temporary location');
  this.origin.value=id;
 }
 useLocation(id){this.origin.value=id;this.origin.dispatchEvent(new Event('change'));this.saveSearch();this.showSection('find');this.editor.open=true;this.origin.focus();}
 showLocationManagement(action,point,parent){
  if(!this._hass?.user?.is_admin)return;
  const box=this.managementHelp;box.replaceChildren();box.hidden=false;
  if(parent)parent.closest('article').append(box);
  const title=this.el('h3',({add:'Add a saved place',edit:'Edit saved place',rename:'Rename saved place',delete:'Delete saved place',home:'Change fixed Home'})[action]+(point?' — '+point.label:''),box);
  title.id='location-management-title';box.setAttribute('aria-labelledby',title.id);
  const owner=this.catalog.location_management?.owner_title||'FPA - Fuel search & Preferences';
  const list=this.el('ol','',box);this.el('li','Open the FPA integration overview below. Find the "'+owner+'" fuel-search entry'+(this.catalog.location_management?.owner_entry_id?' (entry ID '+this.catalog.location_management.owner_entry_id+')':'')+'.',list);
  const steps={
   add:['Open that entry’s menu and choose Add Saved Location. Choose coordinates, map, Home or Zone, enter a name and save.'],
   edit:['Expand the entry’s Saved Locations. Beside “'+point?.label+'”, choose the Edit Saved Location / Configure cog. Choose how to edit the point, update the name, location or radius, then save.'],
   rename:['Expand the entry’s Saved Locations. Open the menu beside “'+point?.label+'” and choose Rename. Enter the new name and save.'],
   delete:['Expand the entry’s Saved Locations. Open the menu beside “'+point?.label+'” and choose Delete. Confirm only that Saved Location, not the parent FPA entry.'],
   home:['Choose Configure / Options for the fuel-search entry, then Country, jurisdiction and Home preferences. Continue to Home preferences, keep Home, copy Home Assistant Home or choose a fixed point on the map, then save.']};
  for(const step of steps[action]||[])this.el('li',step,list);
  this.el('p','Management opens in Home Assistant. These steps do not change a location here. After saving, return to Locations and choose Refresh locations.',box).className='detail';
  this.link('Open FPA integration overview','/config/integrations/integration/fuel_prices_atlas',box).className='action';
  box.focus({preventScroll:false});
 }
 async refreshLocations(){
  const generation=this.navGeneration,selected=this.origin.value;this.locationsRefresh.disabled=true;
  try{const catalog=await this.api('catalog');if(generation!==this.navGeneration||!this.ready)return;
   this.catalog.presets=catalog.presets;this.catalog.location_management=catalog.location_management;this.populateOrigins();
   // Edited coordinates are deliberately not exposed in the catalogue. A saved
   // origin must be reapplied after refresh; other search states stay mounted.
   if(selected==='home'||selected.startsWith('saved:')||this.origin.value!==selected){this.origin.dispatchEvent(new Event('change'));if(this.origin.value!==selected)this.unavailableSearch('The selected location is no longer available. Choose Use Home or select another location before searching.');}
   this.buildLocations();this.installContextHelp();this.decorateSections();this.locationsStatus.textContent='Locations refreshed from Home Assistant.';this.locationsRefresh.focus();
  }catch{if(generation===this.navGeneration&&this.ready){this.locationsStatus.textContent='Locations could not be reread from Home Assistant. Existing locations are retained; try Refresh locations again when the connection is available.';this.locationsRefresh.disabled=false;}}
 }
 buildLocations(){
  const page=this.pages.locations;page.replaceChildren();const toolbar=this.el('div','',page);toolbar.className='location-toolbar';this.el('h2','Locations',toolbar);
  this.locationsRefresh=this.button('Refresh locations',toolbar,()=>this.refreshLocations());this.locationsStatus=this.el('p','',page);this.locationsStatus.setAttribute('role','status');
  const grid=this.el('div','',page);grid.className='location-sections';
  const card=title=>{const n=this.el('article','',grid);n.className='section-card';this.el('h3',title,n);return n;};
  const admin=this._hass?.user?.is_admin===true;
  const action=(label,parent,key,point)=>{const caption=({add:'Add place',home:'Edit Home',edit:'Edit',rename:'Rename',delete:'Delete'})[key];const b=this.button(caption,parent,()=>this.managePlace(key,point));b.setAttribute('aria-label',caption+(point?' '+point.label:''));return b;};
  const home=card('Home'),configuredHome=this.catalog.presets.find(p=>p.id==='home'),fixed=this.catalog.location_management?.fixed_home;
  this.el('p',configuredHome?.label||'Home is not configured.',home);if(fixed){const advanced=this.el('details','',home);this.el('summary','Coordinates',advanced);this.el('p',this.presentation().number(fixed.latitude,4)+', '+this.presentation().number(fixed.longitude,4),advanced);}
  this.el('p','Stays fixed until you edit it.',home).className='detail';
  if(this.catalog.presets.some(p=>p.id==='home'))this.button('Use home',home,()=>this.useLocation('home'));
  if(admin)action('Change Home',home,'home');
  const saved=card('Saved places');
  if(admin){action('Add saved place',saved,'add');}
  else this.el('p','A Home Assistant administrator can add, edit, rename or delete Saved places.',saved).className='detail';
  const places=this.catalog.presets.filter(p=>this.locationKind(p)==='saved');
  if(!places.length)this.el('p','No saved places yet.',saved);
  for(const point of places){const row=this.el('div','',saved);row.className='saved-place';this.el('h4',point.label,row);const actions=this.el('div','',row);actions.className='location-actions';this.button('Use '+point.label,actions,()=>this.useLocation(point.id));if(admin)for(const [key,label]of [['edit','Edit'],['rename','Rename'],['delete','Delete']])action(label,actions,key,point);}
  const temporary=card('Search somewhere else');this.el('p','Use this device or choose a temporary point. Home and saved places stay unchanged.',temporary);
  const tempActions=this.el('div','',temporary);tempActions.className='location-actions';
  this.button('Use current location',tempActions,()=>this.useLocation('device'));
  this.button('Enter temporary coordinates',tempActions,()=>{this.useLocation('coordinates');this.lat.focus();});
  this.button('Choose retained station address',tempActions,()=>{this.useLocation('lookup');this.address.focus();});
  this.el('p','Continues to Find fuel. Device location is used only with your permission.',temporary).className='detail';
  const tests=this.el('details','',grid);tests.className='section-card';this.el('summary','Test locations',tests);this.el('p','Built-in public reference points for development and comparison. These are not your personal Saved places. They do not create or change fuel-price data.',tests);
  const disclosure=this.el('details','',tests);this.el('summary','Show public test locations',disclosure);const list=this.el('ul','',disclosure);
  for(const point of this.catalog.presets.filter(p=>this.locationKind(p)==='public_test'))this.button(point.label,this.el('li','',list),()=>this.useLocation(point.id));
  const references=this.catalog.presets.filter(p=>this.locationKind(p)==='reference');if(references.length){const other=card('Other reference locations');this.el('p','Origins supplied by the configuration catalogue without a location category. These are not identified as personal Saved places.',other);for(const point of references)this.button(point.label,other,()=>this.useLocation(point.id));}
  this.managementHelp=this.el('section','',page);this.managementHelp.className='section-card location-management';this.managementHelp.hidden=true;this.managementHelp.tabIndex=-1;
 }
 homeAssistantExit(parent){
  // HA's frontend router handles ordinary same-origin anchors, including
  // anchors inside a custom panel's shadow root. / opens the default dashboard.
  const link=this.link('','/',parent);link.className='action ha-exit';this.decorateNavigation(link,'exit','Exit FPA');
  link.addEventListener('click',()=>{if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});});
  return link;
 }
 fuelWatchSource(info){
  return /^FuelWatch(?:,| -) Government of Western Australia$/.test(info.source)&&info.licence_url==='https://www.fuelwatch.wa.gov.au/';
 }
 sourceLinks(parent,links){
  for(const item of links){
   if(!item?.label||typeof item.url!=='string'||!item.url.startsWith('https://'))continue;
   const link=this.link(item.label,item.url,parent);
   link.target='_self';link.rel='noopener noreferrer';link.referrerPolicy='no-referrer';link.className='source-terms-link';
   parent.append(document.createTextNode(' '));
  }
 }
 renderNotices(parent,info){
  const wa=this.fuelWatchSource(info);
  const source=this.el('p','Source: '+(wa?'':info.source),parent);
  if(!wa&&(info.notices||[]).some(notice=>notice.text.startsWith('Source: '+info.source)))source.remove();
  if(wa){
   const link=this.link('FuelWatch',info.licence_url,source);
   link.style.textDecoration='underline';
   source.append(', Government of Western Australia');
  }
  if(info.source_links?.length)this.sourceLinks(parent,info.source_links);
  else if(info.licence_url&&!wa){const a=this.link(info.link_label||'Applicable source licence',info.licence_url,parent);a.target='_self';a.rel='noopener noreferrer';a.referrerPolicy='no-referrer';a.className='source-terms-link';this.el('p',info.licence_url,parent).className='source-url';}for(const notice of info.notices||[]){const n=this.el('p',notice.text,parent);n.className='source-notice';n.setAttribute('data-notice',notice.id);}}
 renderAdmissionStatus(code,d,parent){
  const a=d.admission_status;if(!a||!['NSW','ACT','TAS'].includes(code))return;
  const p=this.presentation(),source=a.source_domain==='NSW'&&code==='ACT'?'ACT uses the NSW source domain. ':'',target=code==='ACT'?'NSW source-domain':code;
  let message;if(!a.assessment_complete||a.decision==='not-assessed')message=source+'The latest update could not be assessed: '+a.explanation;
  else if(a.decision==='accepted')message=source+target+' price update accepted. '+a.explanation;
  else message=source+target+(a.downloaded?' price update downloaded but was not accepted: ':' price update was not accepted: ')+a.explanation;
  if(a.cached_at)message+=' Saved '+code+' prices from '+p.instant(a.cached_at)+(a.expired===true?' are now too old to show.':a.expired===false?' were within the acquisition-age limit at the last status check.':' have no verified current eligibility.');
  else message+=a.cache_state==='missing'?' No successfully acquired '+code+' price cache is available.':' Saved '+code+' prices have no verified retrieval time and cannot establish current eligibility.';
  message+=' Live pump price & availability is not confirmed.';
  this.el('p',message,parent).setAttribute('role','status');
  if(a.durable===false)this.el('p','Detailed validation evidence could not be saved; see Home Assistant diagnostics.',parent);
 }
 renderSources(sources,domains={}){
  const usage=this.sources.querySelector('.usage-section'),providerOpen=new Set([...this.sources.querySelectorAll('details[data-provider-code][open]')].map(e=>e.dataset.providerCode));
  const focus=this.shadowRoot.activeElement?.closest('details'),focused=focus?.dataset.providerCode||focus?.dataset.sourceGroup;
  const saved=new Set([...this.sources.querySelectorAll('details[data-source-group][open]')].map(e=>e.dataset.sourceGroup));
  this.sources.replaceChildren();this.el('h2','Sources & status',this.sources);const heading=this.sources.querySelector('h2');heading.prepend(this.icon('sources',heading));
  const group=(key,label)=>{const details=this.el('details','',this.sources);details.className='section-card source-group';details.dataset.sourceGroup=key;details.open=saved.has(key);const summary=this.el('summary',label,details);summary.style.minHeight='44px';summary.style.fontWeight='700';return details;};
  const providers=group('providers','Provider updates');providers.open=true;const statuses=this.el('div','',providers);statuses.className='status-grid';
  for(const [code,d]of Object.entries(domains)){
   const configured=d.credentials_configured||(d.credential_status&&d.credential_status!=='not_configured');
   if(d.cache_state==='missing'&&!configured&&!d.acquisition_enabled&&!d.requires_review)continue;
   this.renderProviderStatus(code,d,statuses,providerOpen);
  }
  if(!statuses.children.length)this.el('p','No provider status is available in this response. Open Find fuel to read the saved-price state, or ask an administrator to review FPA integration setup.',providers);
  if(usage)this.sources.append(usage);
  const licences=group('licences','Source & terms');
  const attribution=this.el('p','WA price data: ',licences);this.link('FuelWatch, Government of Western Australia','https://www.fuelwatch.wa.gov.au/',attribution);
  this.el('p','Personal, non-commercial use in your own Home Assistant installation. Provider data must not be publicly published, sold or supplied to third parties through FPA. Software distribution grants no provider-data permission.',licences);
  for(const info of sources){const entry=this.el('article','',licences);entry.className='section-card';this.renderNotices(entry,this.sourceInformation(info));this.el('p',info.status==='reviewed_private_use_conditions'?'Private-use review conditions recorded; separate acquisition approval and accounting still apply.':'Data-use assessment incomplete or use stopped.',entry);for(const key of ['freshness','retention','endorsement'])if(info[key])this.el('p',info[key],entry);}
  if(this.catalog.release_readiness){const technical=group('development','Advanced development diagnostics');this.el('p','Development catalogue declarations, not confirmation of installed or activated provider support.',technical);const list=this.el('dl','',technical);for(const [code,state]of Object.entries(this.catalog.release_readiness)){this.el('dt',code,list);this.el('dd',state,list);}}
  if(focused){const target=[...this.sources.querySelectorAll('details')].find(e=>(e.dataset.providerCode||e.dataset.sourceGroup)===focused);target?.querySelector('summary')?.focus({preventScroll:true});}
 }
 invalidate(){this.sourceLegend?.replaceChildren();if(this.sourceLegend)this.sourceLegend.hidden=true;if(this.sourceAnnouncement)this.sourceAnnouncement.textContent='';this.sourceCount=null;this.priceStatus?.replaceChildren();this.sourceSummary?.replaceChildren();this.resultContext?.replaceChildren();this.closeDirections(false);this.comparison=null;if(this.rankButtons)for(const b of Object.values(this.rankButtons))b.disabled=false;this.sequence++;this.busy=false;this.submit.disabled=false;this.rows=[];this.data=null;this.applied=null;this.revision=null;this.results.replaceChildren();this.resultNotices.replaceChildren();this.count.textContent='Search changed. Search cached prices to apply.';this.more.hidden=true;this.end.textContent='';this.results.setAttribute('aria-busy','false');this.renderDeviceLocation();this.renderSearchSelection();}
 clearStationMatches(){
  this.place=null;this.lookupStatus.textContent='';this.addressMatches.replaceChildren();this.option(this.addressMatches,'','Choose a match');
 }
 async lookup(){
  if(!this.ready||this.origin.value!=='lookup')return;
  const text=this.address.value.trim();
  if(text.length<2){this.message.textContent=text?'Enter at least two characters to find stations.':FPA_STATION_TERM_REQUIRED;return;}
  const seq=++this.lookupSequence;
  this.clearStationMatches();this.invalidate();this.message.textContent='';
  this.lookupStatus.textContent='Finding stations in saved source records.';
  try{
   const value=await this.api('lookup',{text});if(seq!==this.lookupSequence)return;
   for(const row of value.matches)this.option(this.addressMatches,row.id,row.label);
   const total=value.total_matches;
   this.lookupStatus.textContent=total?`${total} matching ${total===1?'station':'stations'}${value.limited?' (first 12 shown)':''}. Select a station.`:'No saved station matches. Try different words or choose another location.';
  }catch{if(seq===this.lookupSequence){this.lookupStatus.textContent='';this.message.textContent='Station lookup could not be completed. Try again or choose another location.';}}
 }
 context(){
  const radius=Number(this.radius.value);
  if(!Number.isFinite(radius)||radius<=0||radius>500)throw Error('Enter a radius greater than 0 and no more than 500 km.');
  let origin;
  if(this.origin.value==='device'){
   if(!this.usableDeviceFix())throw Error('Refresh location or choose Home or a saved place.');
   origin={latitude:this.deviceFix.latitude,longitude:this.deviceFix.longitude};
  }else if(this.origin.value==='coordinates'){
   if(!this.lat.value||!this.lon.value||!this.lat.validity.valid||!this.lon.validity.valid)throw Error('Choose a valid temporary location.');
   origin={latitude:Number(this.lat.value),longitude:Number(this.lon.value)};
  }else if(this.origin.value==='lookup'){
   if(!this.place)throw Error(this.address.value.trim()?'Find stations and select a match before searching for fuel.':FPA_STATION_TERM_REQUIRED);
   origin={place:this.place};
  }else{
   if(!this.catalog.presets.some(point=>point.id===this.origin.value))throw Error('Choose Home, a saved place or another location.');
   origin={preset:this.origin.value};
  }
  return {enabled:true,mode:this.mode.value,fuel:this.fuel.value,radius_km:radius,origin};
 }
 usageTable(parent,headings,rows){
  const wrap=this.el('div','',parent);wrap.className='usage-table-wrap';wrap.tabIndex=0;
  const table=this.el('table','',wrap);table.className='usage-table';
  const header=this.el('tr','',this.el('thead','',table));for(const name of headings){const th=this.el('th',name,header);th.scope='col';}
  const body=this.el('tbody','',table);for(const values of rows){const row=this.el('tr','',body);for(const value of values)this.el('td',String(value),row);}
  return table;
 }
 renderUsageSection(parent){
  if(!this._hass?.user?.is_admin)return;
  const section=this.el('details','',parent);section.className='stats-section usage-section';parent.insertBefore(section,parent.querySelector('[data-source-group=licences]'));
  this.el('summary','Provider API activity',section);
  const help=this.el('details','',section);help.className='usage-help';this.el('summary','Help',help);
  this.el('p','API requests count local reservations before a request is sent; they may not equal confirmed HTTP transmissions. Refresh reads saved accounting only. The FPA local limit is a protection and does not establish a provider allowance or quota.',help);
  const helpPoints=this.el('ul','',help);for(const point of ['Totals include retained journal entries.','Daily rows cover 90 days.','API responses and price publication cycles are recorded separately.'])this.el('li',point,helpPoints);
  this.helpDocumentation(help,'PROVIDERS.md',true);
  const label=this.el('label','Provider',section),select=this.el('select','',label);select.setAttribute('aria-label','API usage provider');
  const status=this.el('p','Open to load local accounting history.',section);status.setAttribute('role','status');
  const body=this.el('div','',section);let data=null,loading=false;
  const render=()=>{
   body.replaceChildren();const item=data?.providers.find(p=>p.provider===select.value);if(!item)return;
   const p=this.presentation(),number=v=>v===null||v===undefined?'Not recorded':p.number(v,0);
   status.textContent=({recorded:'Recorded usage',no_recorded_activity:'No recorded activity in the 90-day view',not_configured:'Not configured — no usage journal available',unknown:'Accounting evidence unavailable or requires review'})[item.status]||'Accounting status not established';
   this.el('p',item.scope,body);
   if(item.coverage&&item.coverage!=='Totals cover retained journal evidence; daily rows cover 90 days. Responses and price publication cycles are separate recorded facts.')this.el('p',item.coverage,body);
   const metrics=this.el('div','',body);metrics.className='usage-metrics';
   for(const [label,value]of [['API requests',item.total_requests_charged],['Recorded HTTP responses',item.http_responses_recorded],['Price publications',item.successful_price_publications]]){const card=this.el('div','',metrics);this.el('span',label,card);this.el('strong',number(value),card);}
   const lines=(entries)=>{const list=this.el('dl','',body);list.className='usage-lines';for(const [caption,value] of entries){const row=this.el('div','',list);this.el('dt',caption+':',row);this.el('dd',number(value),row);}};
   lines([['API requests today',item.today],['This month',item.month],['Last 28 calendar days',item.last_28_days]]);
   if(item.http_responses_recorded!==null&&item.http_responses_recorded!==undefined)lines([['HTTP success responses',item.http_success_responses],['HTTP error responses',item.http_error_responses],['No response recorded',item.uncertain]]);
   const a=item.local_allowance;
   this.el('p',a?`FPA local limit: ${number(a.limit)} reserved API requests ${a.classification==='rolling_31_day_local_ceiling'?'per rolling 31 days':'in its authorised period'}; ${number(a.remaining)} remaining.`:'FPA local limit: Not configured or not recorded.',body);
   const state=({off:'Provider updates are set OFF',paused_for_review:'Provider updates paused for review',scheduled:'Provider updates are set ON',local_limit_reached:'Local request limit reached',not_established:'Provider update status unknown'})[item.acquisition_status]||'Provider update status unknown';
   if(state)this.el('p',state+(item.refreshing_operation?` · Acquiring ${item.refreshing_operation}`:''),body);
   if(item.next_recorded_due_at)this.el('p',(Date.parse(item.next_recorded_due_at)<Date.now()?'Recorded due time has passed: ':'Next recorded due time: ')+p.instant(item.next_recorded_due_at)+'.',body);
   this.el('h4','Recorded processing outcomes',body);
   if(item.recorded_outcomes===null||item.recorded_outcomes===undefined)this.el('p','Not recorded by this journal. Reservation counts do not establish processing success.',body);
   else{const entries=Object.entries(item.recorded_outcomes);if(!entries.length)this.el('p','No completed processing cycles recorded.',body);if(entries.length)this.usageTable(body,['Outcome','Count'],entries.map(([key,count])=>[key.replaceAll('_',' '),number(count)]));}
   const operations=this.el('details','',body);operations.className='usage-operations';this.el('summary','Usage by operation',operations);
   this.usageTable(operations,['Operation','API requests','HTTP responses','Success','Errors','Cycles','Publications'],Object.entries(item.per_operation||{}).map(([op,v])=>[({oauth:'OAuth',full:'Full prices',reference:'Reference data',brands:'Brands',types:'Fuel types',stations:'Stations',prices:'Prices'})[op]||op,...['charged','http_responses','http_success','http_error','completed_cycles','price_publications'].map(k=>number(v[k]))]));
   const policy=this.el('details','',body);this.el('summary','Local allowance & provider details',policy);
   const dl=this.el('dl','',policy);
   for(const [key,value]of [['Last recorded reservation',item.last_recorded_reservation?p.instant(item.last_recorded_reservation):'No reservation in the daily view'],['Transport handoffs recorded',number(item.transport_handoffs_recorded)],['Provider quota',item.provider_limit==null?'Unknown':number(item.provider_limit)],['Provider-account remaining',item.provider_account_remaining==null?'Unknown':number(item.provider_account_remaining)]]){this.el('dt',key,dl);this.el('dd',value,dl);}
   if(a?.remaining===0)this.el('p','The recorded local allowance has no requests remaining. Refreshing history does not renew it.',body).className='detail';
   if(a){this.el('p',`Local period: ${p.instant(a.start)} — ${p.instant(a.end)}. This does not establish provider quota.`,policy);if(a.remaining_by_operation)for(const [op,n]of Object.entries(a.remaining_by_operation))this.el('p',`${op}: ${number(n)} local allowance remaining`,policy);}
   for(const restriction of item.documented_restrictions||[])this.el('p',restriction.description,policy);
   if(item.policy_notes)this.el('p',item.policy_notes,policy);
   if(item.daily?.length){
    this.el('p',`Daily history uses ${item.time_zone}. API requests use reservation time; responses and publications use their recorded event times.`,body);
    const history=this.el('details','',body);history.className='usage-history';this.el('summary','Daily history — newest first',history).style.minHeight='44px';
    const label=this.el('label','Show full 90-day view',history),all=this.el('input','',label);all.type='checkbox';all.setAttribute('aria-label','Show full 90-day view');
    const values=this.el('div','',history),renderDays=()=>{values.replaceChildren();const days=item.daily.slice().reverse().filter(day=>all.checked||day.count>0||day.http_responses>0||day.completed_cycles>0);if(!days.length)this.el('p','No recorded activity in this 90-day view.',values);const table=this.usageTable(values,['Date','API requests','HTTP responses','Publications'],days.map(day=>[p.date(day.date),number(day.count),number(day.http_responses),number(day.price_publications)]));Array.from(table.tBodies[0].rows).forEach((row,i)=>row.dataset.usageDate=days[i].date);};
    all.addEventListener('change',renderDays);renderDays();
   }
  };
  const load=async()=>{if(loading)return;loading=true;status.textContent='Reading local accounting…';const identity=this.userId,generation=this.navGeneration;try{const zone=this.presentation().zone;if(!zone)throw Error();const value=await this.api('api_usage',{time_zone:zone});if(!section.isConnected||identity!==this.userId||generation!==this.navGeneration||!this._hass?.user?.is_admin)return;const selected=select.value;data=value;select.replaceChildren();for(const item of data.providers){const option=this.el('option',item.label,select);option.value=item.provider;}if(data.providers.some(p=>p.provider===selected))select.value=selected;render();}catch{if(section.isConnected){body.replaceChildren();status.textContent='Usage history could not be read. Try Refresh usage history when Home Assistant is available. No provider request was made.';}}finally{loading=false;}};
  select.addEventListener('change',render);this.button('Refresh usage history',section,load);section.addEventListener('toggle',()=>{if(section.open&&!data)load();});
 }
 presentation(){return FpaDateTime.presentation(this._hass);}
 distance(km, maximumFractionDigits=1, minimumFractionDigits=maximumFractionDigits){
  if(typeof km!=='number'||!Number.isFinite(km)||km<0)return 'Distance unavailable';
  const miles=this._hass?.config?.unit_system?.length==='mi';
  return new Intl.NumberFormat(this.presentation().locale,{style:'unit',unit:miles?'mile':'kilometer',unitDisplay:'short',minimumFractionDigits,maximumFractionDigits}).format(miles?km/1.609344:km);
 }
 // Display the admitted basis without changing the amount used in comparisons.
 price(row,selectedLocale){
  const raw=row.price_exact, basis=/^([A-Z]{3})\/(L|mL|US gal|imp gal)$/.exec(row.price_basis??'');
  if(!basis||typeof raw!=='string'||!/^\d+(?:\.\d+)?$/.test(raw)||!/[1-9]/.test(raw))return {text:'Price unavailable',unit:'',label:'Price units or amount unavailable'};
  const [,currency,volume]=basis,locale=selectedLocale||this.presentation().locale;
  const pence=currency==='GBP'&&volume==='L'&&/^en-GB(?:-|$)/i.test(locale);
  let [whole,fraction='']=raw.split('.');
  if(pence){whole+=fraction.padEnd(2,'0').slice(0,2);fraction=fraction.slice(2);}
  const tail=fraction.replace(/0+$/,'').padEnd(pence?0:2,'0');
  if(!this.priceFormatters)this.priceFormatters=new Map();
  let format=this.priceFormatters.get(locale);
  if(!format){
   const digit=new Intl.NumberFormat(locale,{useGrouping:false});
   format={decimal:new Intl.NumberFormat(locale).formatToParts(1.1).find(x=>x.type==='decimal')?.value||'.',
    digits:Array.from({length:10},(_,value)=>digit.format(value)),whole:new Intl.NumberFormat(locale,{maximumFractionDigits:0})};
   this.priceFormatters.set(locale,format);if(this.priceFormatters.size>32)this.priceFormatters.delete(this.priceFormatters.keys().next().value);
  }
  const digits=[...tail].map(d=>format.digits[Number(d)]).join('');
  const amount=format.whole.format(BigInt(whole))+(tail?format.decimal+digits:'');
  const text=pence?amount+'p':(currency==='AUD'?'$':currency==='USD'?'US$':currency+' ')+amount;
  const quantity={L:'litre',mL:'millilitre','US gal':'US gallon','imp gal':'imperial gallon'}[volume];
  const money=pence?'British pence':currency==='AUD'?'Australian dollars':currency==='USD'?'US dollars':currency;
  return {text,unit:'/'+volume,label:text+' '+money+' per '+quantity};
 }
 // Keep provider-supplied metadata expanded with its result collection, separate
 // from FPA's optional technical evidence. Values are text nodes, never HTML.
 suppliedMetadata(parent,row,identity='source-metadata-'+this.rows.indexOf(row)){
  const supplied=[['Source fields',row.compliance?.source_fields],['Source reference metadata',row.compliance?.source_reference_metadata]].filter(([,v])=>v!==undefined);
  if(!supplied.length)return;
  const section=this.el('section','',parent);section.className='supplied-metadata';section.id=identity;
  this.el('h4','Supplied source information — '+row.station_name,section);
  const fields=(container,value)=>{
   if(value!==null&&typeof value==='object'){
    const dl=this.el('dl','',container);dl.className='source-fields';
    for(const [key,child]of Object.entries(value)){this.el('dt',key.replaceAll('_',' '),dl);fields(this.el('dd','',dl),child);}
    if(!Object.keys(value).length)this.el('span',Array.isArray(value)?'Empty list':'Empty record',dl);
   }else this.el('span',value===null?'Not supplied':String(value),container);
  };
  for(const [label,value]of supplied){this.el('h5',label,section);fields(section,value);}
 }
 identityStyles(){
  if(this.shadowRoot.querySelector('#station-identity-style'))return;
  const style=this.el('style','');style.id='station-identity-style';style.textContent=`
  .station-change{position:relative;z-index:3;display:inline;white-space:normal}
  .station-change[hidden]{display:none!important}
  button.station-change-indicator{display:inline-grid;place-items:center;vertical-align:baseline;width:24px;min-width:24px;height:24px;min-height:24px;padding:0;margin:0 0 0 4px;border:1px solid #39708f;border-radius:50%;background:#b5e1ff;color:#163b52;font:700 12px sans-serif;cursor:pointer;position:relative;z-index:3}
  .station-change-indicator:focus-visible{outline:3px solid var(--accent-ink);outline-offset:2px}
  .station-previous{display:none;font-size:.75em;font-weight:400;color:var(--muted);margin-inline-start:.35em}
  @container(min-width:420px){.station-previous{display:inline}}
  .station-change-dialog dl{display:grid;grid-template-columns:1fr 2fr;gap:8px}.station-change-dialog dd{margin:0;overflow-wrap:anywhere}
  @media(forced-colors:active){button.station-change-indicator{color:ButtonText;border-color:ButtonText;background:ButtonFace}}
  `;
 }
 stationChangeDays(){
  const key='fpa.station-change.v1.'+JSON.stringify([this.server,this.userId]);
  if(this.stationChangePreference?.key===key)return this.stationChangePreference.days;
  let days=30;try{const saved=JSON.parse(localStorage.getItem(key)||'null');if(Number.isInteger(saved)&&saved>=0&&saved<=3650)days=saved;}catch{}
  this.stationChangePreference={key,days};return days;
 }
 stationChangeVisible(change){
  const days=this.stationChangeDays(),at=Date.parse(change?.detected_at),age=Date.now()-at;
  return days>0&&Number.isFinite(at)&&age>=0&&age<days*86400000;
 }
 stationName(tag,row,parent){
  const heading=this.el(tag,row.station_name,parent);this.identityStyles();
  if(!row.change)return heading;
  const holder=this.el('span','',heading);holder.className='station-change';holder.fpaChange=row.change;holder.hidden=!this.stationChangeVisible(row.change);
  const button=this.button('N',holder,event=>{event.stopPropagation();this.stationChangeDetails(row,button);});
  button.className='station-change-indicator';button.setAttribute('aria-label','Station name or brand changed: '+row.station_name);button.setAttribute('aria-haspopup','dialog');
  if(row.change.previous_name&&row.change.previous_name!==row.station_name)this.el('span','was '+row.change.previous_name,holder).className='station-previous';
  return heading;
 }
 stationChangeDetails(row,trigger){
  const change=row.change;if(!change)return;
  const dialog=this.el('dialog','');dialog.className='station-dialog station-change-dialog';dialog.setAttribute('aria-label','Station name and brand change');
  this.el('h2','Station name and brand change',dialog);
  const list=this.el('dl','',dialog),presentation=this.presentation();
  for(const [label,value] of [['Previous name',change.previous_name],['Current name',row.station_name||change.current_name],['Previous brand',change.previous_brand],['Current brand',change.current_brand],['Detected by FPA',presentation.instant(change.detected_at)]]){this.el('dt',label,list);this.el('dd',value||'Not supplied',list);}
  this.el('p','Provider-reported metadata change. The detection date is not independent confirmation of physical rebranding.',dialog);
  const close=()=>{dialog.close();dialog.remove();if(trigger.isConnected)trigger.focus();};
  const button=this.button('Close',dialog,close);dialog.addEventListener('cancel',event=>{event.preventDefault();close();});dialog.showModal();button.focus();
 }
 stationChangeSettings(parent){
  const section=this.el('div','',parent),label=this.el('label','Station change awareness: days (0 = Off)',section),input=this.el('input','',label);
  input.type='number';input.min='0';input.max='3650';input.step='1';input.value=String(this.stationChangeDays());
  const status=this.el('p','Default 30 days. Saved for this HA user and server in this browser/device.',section);status.className='detail';status.setAttribute('role','status');
  this.button('Save station change preference',section,()=>{
   const days=Number(input.value);if(!Number.isInteger(days)||days<0||days>3650){status.textContent='Enter whole days from 0 to 3650.';return;}
   this.stationChangeDays();this.stationChangePreference.days=days;
   try{localStorage.setItem(this.stationChangePreference.key,JSON.stringify(days));if(JSON.parse(localStorage.getItem(this.stationChangePreference.key))!==days)throw Error();status.textContent='Station change preference saved.';}
   catch{status.textContent='Storage unavailable. This choice applies to this session only.';}
   for(const item of this.shadowRoot.querySelectorAll('.station-change'))item.hidden=!this.stationChangeVisible(item.fpaChange);
  });
 }
 stationDetails(parent,row){
  const p=this.presentation(),dl=this.el('dl','',parent);dl.className='station-facts';
  const fuel=this.catalog.products.find(product=>product.code===row.canonical_fuel)?.label||row.canonical_fuel;
  const price=this.price(row);
  const priceStatus=({provisional:'Source-reported price; not independently confirmed',delayed:'Delayed source-reported price',current_effective_published:'Published daily price',tomorrow_effective_published:'Published price for tomorrow',historical_published_daily:'Historical published daily price'})[row.interpretation]||'Price status not confirmed';
  const fuelAvailability=({reported_available:'Reported available',reported_unavailable:'Reported unavailable',not_provided:'Not reported',unknown:'Unknown'})[row.availability]||'Not reported';
  const sourceTime=row.inferred_source_instant?p.instant(row.inferred_source_instant)+' (UTC inferred)':p.instant(row.source_instant);
  for(const [label,value]of [['Station',row.station_name],['Address',row.address],['Fuel type',fuel],['Displayed price',price.text+(price.unit?' '+price.unit:'')],[row.provider==='VIC'?'Price changed':'Source-report timestamp',sourceTime],['Cache retrieval timestamp',p.instant(row.acquired_utc)],['Price status',priceStatus],['Fuel availability',fuelAvailability]]){this.el('dt',label,dl);this.el('dd',value||'Not supplied',dl);}
  if(row.provider==='VIC')this.el('p',`Native fuel: ${row.native_fuel} — ${row.source_fuel_name}. FPA category: ${fuel}. Original price: ${row.compliance?.source_fields?.raw_price_cents_per_litre?.source_text||'See source information'} cents/L.`,parent).className='detail';
  if(row.provider==='WA'&&row.station_brand){this.el('dt',row.brand_last_reported?'Last reported brand':'Brand',dl);this.el('dd',row.station_brand,dl);}
  if(row.provider==='WA'&&row.source_selection){this.el('dt','FuelWatch selection',dl);this.el('dd',row.source_selection,dl);}
  const advanced=this.el('details','',parent);advanced.className='technical-diagnostics';
  this.el('summary','Advanced / Technical diagnostics',advanced);
  this.el('p','FPA retrieval is when this saved price response was downloaded; it is not the time the price was checked at the pump.',advanced).className='detail';
  if(row.inferred_source_instant)this.el('p','The source-report time zone is inferred as UTC; the source has not confirmed it. The source did not specify what this time represents.',advanced).className='detail';
  else if(row.interpretation==='provisional')this.el('p','The source-report timestamp describes a provider event; its meaning is not fully verified.',advanced).className='detail';
  if(row.interpretation==='provisional')this.el('p','The source price has not been independently confirmed. See Advanced diagnostics for station source details.',parent).className='detail';
  if(row.interpretation==='delayed')this.el('p','This source publishes delayed observations. Its reported price and availability describe that delayed source, not the pump now.',parent).className='detail';
  if(!row.availability||['unknown','not_provided'].includes(row.availability))this.el('p','Current fuel availability is not established. Check with the station before travelling.',parent).className='detail';
  parent.append(advanced);
  this.el('p','Local evidence for this authorised result. No automatic upload or provider request.',advanced).className='detail';
  this.el('p',row.interpretation_evidence||'Source semantics remain unverified.',advanced);
  this.el('p','Local diagnostic times: source '+p.instant(row.source_instant)+'; retrieved '+p.instant(row.acquired_utc)+'.',advanced);
  this.el('p','Original provenance values (unaltered source evidence):',advanced);
  this.el('pre',JSON.stringify({price_exact:row.price_exact,price_basis:row.price_basis,canonical_fuel:row.canonical_fuel,native_fuel:row.native_fuel,original_source_update:row.source_update_original,original_zone:row.source_timezone_interpretation?.status==='inferred'?'unknown':row.source_update_zone,interpreted_zone:row.source_update_zone,source_instant:row.source_instant,inferred_source_instant:row.inferred_source_instant,source_timezone_interpretation:row.source_timezone_interpretation,acquired_utc:row.acquired_utc,source_domain:row.source_domain,geographical_jurisdiction:row.geographical_jurisdiction,source_fields:row.compliance?.source_fields,source_reference_metadata:row.compliance?.source_reference_metadata,source_documents:row.compliance?.source_documents,transformation:row.compliance?.transformation},null,2),advanced);
 }
 stationPhone(parent,row,label=true){
  const phone=row.station_phone;if(typeof phone!=='string'||!phone.trim()||phone.length>40)return;
  const p=this.el('p',label?'Phone: ':'',parent);p.className='detail station-phone';
  if(/^\+?[\d ()-]{5,25}$/.test(phone)){
   const link=this.link(phone,'tel:'+phone.replace(/[ ()-]/g,''),p);
   if(!label)link.setAttribute('aria-label','Call station '+phone);
  }
  else this.el('span',phone,p);
 }
 renderProviderStatus(code,d,parent,providerOpen){
  const explanation=this.providerExplanation(d),card=this.el('article','',parent);card.className='section-card';card.dataset.providerCode=code;
  const details=this.el('details','',card);details.dataset.providerCode=code;details.open=providerOpen.has(code);
  this.el('summary',(this.catalog.provider_labels?.[code]||code)+' — '+explanation.label,details).style.minHeight='44px';
  const brief=this.el('p',d.cache_state==='expired'?'Saved prices expired':d.cache_state==='missing'?'No saved prices':d.acquisition_finished_at?'Retrieved '+this.presentation().instant(d.acquisition_finished_at):'Retrieval time unverified',card);brief.className='provider-brief';
  this.el('p',explanation.text,details).setAttribute('role','status');
  if(d.recovery?.affected_members?.length){
   const r=d.recovery,info=this.el('dl','',details);
   for(const [label,value]of [['Recovery attempts',`${r.attempts_used} unsuccessful; ${r.attempts_remaining} remaining`],['Next permitted attempt',r.next_permitted_attempt?this.presentation().instant(r.next_permitted_attempt):'Not scheduled']]){this.el('dt',label,info);this.el('dd',value,info);}
   const active=(r.constraints||[]).filter(c=>c.until&&Date.parse(c.until)>Date.parse(r.evaluated_at));
   const constraint=active.sort((a,b)=>Date.parse(b.until)-Date.parse(a.until))[0];
   if(constraint)this.el('p','Waiting for '+constraint.reason+'.',details).className='detail';
  }
  this.renderAdmissionStatus(code,d,details);
  if(code==='VIC')this.el('p',d.price_status_message||'Victoria — 24-hour-delayed public data. Live pump price & availability is not confirmed.',card).className='detail';
  if(code==='VIC'){
   const progress=d.bootstrap_progress,latest=d.last_processing_diagnostic;
   if(progress&&!progress.has_published_snapshot){this.el('p',`${progress.completed_operations.length} of 4 initial operations validated. ${progress.message}`,details).className='detail';}
   if(latest&&latest.validation_success!==true&&!['vic_snapshot_accepted','vic_reference_staged'].includes(latest.reason_code)){
    this.el('p',`${latest.http_status===200?'HTTP 200 received, but the data was not accepted. ':'Acquisition did not publish prices. '}Saved references and historical charges are retained. Review Advanced provider diagnostics before authorising another request.`,details).setAttribute('role','status');
   }
  }
  const access=({configured_unvalidated:'Connection details saved; not checked in this Home Assistant process. Saving is not validation.',validated:'Connection validated in this Home Assistant process; this does not guarantee the next request.',not_configured:'No connection details configured.',not_required:'This source requires no credentials.',invalid:'Provider sign-in rejected. Review the saved connection.'})[d.credential_status]||'Connection validation status unavailable.';
  const review=({
   confirmation_required:'Confirm the personal-use conditions under Provider details.',
   personal_use_confirmed:'Personal-use confirmation saved. Updates are off.',
   owner_review_required:'The Home Assistant owner changed. Review the saved confirmation.',
   review_unavailable:'The saved personal-use confirmation could not be verified. Check FPA diagnostics.',
  })[d.personal_use_status];
  const cache=({missing:'No saved price response available.',expired:'Saved prices are too old for current-result eligibility.',stale:'Saved prices are stale; eligibility depends on the selected view.',unknown_acquisition:'Saved prices have no verified retrieval time.',future_acquisition:'The recorded retrieval is in the future; it cannot establish current eligibility.',acquired_cache:'A saved price response is available; search eligibility still applies.',eligible_by_review_policy:'Saved prices pass the local cache-age check; this does not confirm the pump price.'})[d.cache_state]||'Saved-price eligibility is not established by this response.';
  const dl=this.el('dl','',details);
  for(const [label,value]of [['Access',access],['Saved prices',cache],['Latest retained price retrieval',this.presentation().instant(d.acquisition_finished_at)]]){this.el('dt',label,dl);this.el('dd',value,dl);}
  if(review){this.el('dt','Personal use',dl);this.el('dd',review,dl);}
  this.el('p','Retrieval is when FPA downloaded the retained price response. It is separate from provider timestamps and does not confirm a price at the pump.',details).className='detail';
  if(this._hass?.user?.is_admin===true){this.el('p','Open the integration overview below, choose this provider entry, then Configure / Options. Review its connection and update controls.',details).className='detail';this.link('Open provider settings','/config/integrations/integration/fuel_prices_atlas',details).className='action';}
  else this.el('p','Ask a Home Assistant administrator to review this provider connection and its update settings.',details).className='detail';
  const advanced=this.el('details','',details);advanced.className='provider-diagnostics';this.el('summary','Advanced provider diagnostics',advanced);
  const evidence=this.el('dl','',advanced);
  if(code==='VIC'&&d.last_processing_diagnostic){
   const v=d.last_processing_diagnostic;
   for(const [label,value]of [['Operation',v.operation],['HTTP status',v.http_status??'No response recorded'],['Validation stage',v.validation_stage],['Reason code',v.reason_code],['Cause',v.cause==='undetermined'?'Earlier build did not record the cause; offline replay is needed.':v.cause],['Data action',v.data_action],['Accepted records',v.accepted_records??'Not recorded'],['Rejected records',v.rejected_records??'Not recorded'],['Relevant fields',(v.field_names||[]).join(', ')||'Not recorded']]){this.el('dt',label,evidence);this.el('dd',String(value??'Not recorded'),evidence);}
  }
  for(const [label,value]of [['Last processing status',(d.fetch_status==='incomplete_or_malformed'?(d.admission_status?.assessment_complete?d.admission_status.explanation:'Not accepted; reason was not recorded'):d.fetch_status||'Not established').replaceAll('_',' ')],['Provisional observations',d.validated_provisional??'Not established'],['Verified canonical observations',d.verified_canonical_prices??'Not established'],['Source-event timezone',d.source_timezone_interpretation?.status==='inferred'?'UTC (strong inference, not provider-confirmed)':d.source_timezone||'Unknown'],['Legacy one-off acquisition',d.legacy_acquisition_enabled===true?'Enabled':d.legacy_acquisition_enabled===false?'Disabled':'Not established']]){this.el('dt',label,evidence);this.el('dd',value,evidence);}
  if(code!=='VIC'&&d.price_status_message)this.el('p',d.price_status_message,advanced);
 }
 sectionLink(text,id,parent){const a=this.link(text,'#fpa-'+id,parent);a.addEventListener('click',event=>{event.preventDefault();this.showSection(id);});return a;}
 pageSize(){return matchMedia('(max-width:700px)').matches?4:6;}
 // Live announcements stay available to assistive technology without repeating
 // the visible legend in the card layout.
 stationKey(row){return JSON.stringify(row.consumer_identity||[row.provider,row.source_domain,row.station_code,row.native_fuel,row.canonical_fuel]);}
 sourcePresentation(row){
  const view=this.catalog?.source_presentations?.[row.provider];
  return view&&typeof view.id==='string'&&view.id&&typeof view.label==='string'&&view.label&&
   Array.isArray(view.colours)&&view.colours.length===2&&view.colours.every(c=>/^#[0-9a-f]{6}$/i.test(c))?view:null;
 }
 sourceContrast(a,b){
  const rgb=c=>{const values=c.match(/[\d.]+/g);if(!values||values.length<3||(values.length>3&&Number(values[3])!==1))return null;return values.slice(0,3).map(Number).map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;});};
  const x=rgb(a),y=rgb(b);if(!x||!y)return 0;
  const lum=v=>v[0]*.2126+v[1]*.7152+v[2]*.0722,one=lum(x),two=lum(y);
  return (Math.max(one,two)+.05)/(Math.min(one,two)+.05);
 }
 renderSourceLegend(){
  if(!this.sourceLegend)return;
  this.sourceAnnouncement.style.cssText='position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap;border:0';
  this.sourceLegend.replaceChildren();for(const card of this.results.querySelectorAll('.result')){card.style.removeProperty('border-color');delete card.dataset.sourceIdentity;}
  const verified=new Map();let unresolved=false;
  for(const row of this.rows){const view=this.sourcePresentation(row);if(view)verified.set(view.id,view);else unresolved=true;}
  const count=verified.size,mixed=count>=2,forced=matchMedia('(forced-colors:active)').matches;
  this.sourceLegend.hidden=!mixed;
  if(count!==this.sourceCount){this.sourceAnnouncement.textContent=mixed?count+' sources in these results.':'';this.sourceCount=count;}
  if(!mixed)return;
  this.el('h3','Sources in these results',this.sourceLegend);
  const list=this.el('ul','',this.sourceLegend);list.setAttribute('aria-label','Sources in these results');
  const probe=this.el('span','',this.sourceLegend);
  probe.style.cssText='position:absolute;visibility:hidden;background:var(--surface);color:var(--ink)';
  const surface=getComputedStyle(probe).backgroundColor,ink=getComputedStyle(probe).color;
  const outer=getComputedStyle(this).backgroundColor;
  let coloured=!forced&&this.sourceContrast(ink,surface)>=4.5;
  const colours=new Map();
  for(const view of verified.values()){
   // Choose the connector's paired token by actual contrast, not OS theme.
   const candidates=view.colours.map(c=>{probe.style.color=c;const colour=getComputedStyle(probe).color;return {colour,score:Math.min(this.sourceContrast(colour,surface),this.sourceContrast(colour,outer))};}).sort((a,b)=>b.score-a.score);
   colours.set(view.id,candidates[0].colour);if(candidates[0].score<3)coloured=false;
  }
  probe.remove();
  for(const view of verified.values()){
   const li=this.el('li','',list),swatch=this.el('span','',li);swatch.className='source-swatch';swatch.setAttribute('aria-hidden','true');
   li.style.maxWidth='100%';swatch.style.background=coloured?colours.get(view.id):'CanvasText';
   const label=this.el('span',view.label,li);label.style.minWidth='0';label.style.overflowWrap='anywhere';
  }
  if(!coloured||unresolved)this.el('span','Use source text labels where colours are unavailable.',this.sourceLegend).className='sr-only';
  if(coloured)for(const [index,node]of [...this.results.querySelectorAll('.result')].entries()){
   const view=this.sourcePresentation(this.rows[index]);if(view){node.style.borderColor=colours.get(view.id);node.dataset.sourceIdentity=view.id;}
  }
 }
 renderResults(){
  this.closeDirections(false);
  this.sourceSummary.style.overflowWrap='anywhere';
  const expanded=new Map([...this.results.querySelectorAll('.result')].map(card=>[card.dataset.stationKey,{details:card.querySelector('.details-toggle')?.getAttribute('aria-expanded')==='true',advanced:card.querySelector('.technical-diagnostics')?.open}]));
  const active=this.shadowRoot.activeElement,activeCard=active?.closest('.result'),focusKey=activeCard?.dataset.stationKey;
  const focusSelector=active?.matches('.details-toggle')?'.details-toggle':active?.matches('.technical-diagnostics summary')?'.technical-diagnostics summary':null;
  this.results.replaceChildren();this.resultNotices.replaceChildren();this.sourceSummary.replaceChildren();const p=this.presentation(),groups=new Map(),sources=new Set();
  this.updateUseHome();this.renderSearchSelection();
  this.renderPriceStatus();
  if(!this.rows.length){const empty=this.el('p',this.emptyOverviewExplanation(this.data||{}),this.results);empty.className='empty';}
  this.rows.forEach((row,i)=>{
   const info=this.rowInformation(row),rule=this.collectionRule(info);
   const groupKey=rule?JSON.stringify([rule.id,info.source,info.licence_url,info.notices]):'station-'+i;
   sources.add(this.catalog.notice_presentation?.sources?.[row.provider]?.short_source||info.source||row.source_domain||'Source not supplied');
   if(groupKey&&!groups.has(groupKey))groups.set(groupKey,{id:'price-notices-'+groups.size,info,count:0,rows:[]});
   const group=groupKey?groups.get(groupKey):null;if(group){group.count++;group.rows.push(row);}
   const card=this.el('article','',this.results);card.className='result';card.dataset.station=row.station_code;card.dataset.stationKey=this.stationKey(row);
   const head=this.el('div','',card);head.className='headline';const station=this.el('div','',head);station.className='station-heading';
   this.el('span',String(i+1).padStart(2,'0'),station).className='rank-number';this.stationName('h3',row,station).className='station';this.el('span',this.distance(row.distance_km),station).className='station-distance';
   const price=this.price(row),amount=this.el('div',price.text,head);amount.className='price';amount.setAttribute('aria-label',price.label);if(price.unit)this.el('small',' '+price.unit,amount);
   const place=this.el('p','',card);place.className='place';this.icon('location',place);this.el('span',row.address,place);
   this.stationPhone(card,row);
   const meaning=this.el('p','',card);meaning.className='meaning';
   this.el('span',this.catalog.products.find(product=>product.code===row.canonical_fuel)?.label||row.canonical_fuel,meaning).className='result-fuel';
   if(this.isDelayed(row))this.delayedIndicator(meaning,row);else if(row.interpretation!=='provisional')this.el('span',(row.interpretation||'Saved price').replaceAll('_',' '),meaning).className='meaning-label';
   if(row.availability&&row.availability!=='unknown')this.el('span',row.availability,meaning).className='availability-label';
   const sourceLine=this.el('p','',card);sourceLine.className='result-source';
   const sourceName=this.catalog.notice_presentation?.sources?.[row.provider]?.short_source||info.source||row.source_domain||'Source not supplied';
   const sourceLink=this.link('Source: '+sourceName,group?'#'+group.id:info.licence_url||'#result-source-notices',sourceLine);
   if(group)sourceLink.addEventListener('click',event=>{event.preventDefault();const target=this.shadowRoot.getElementById(group.id);target?.scrollIntoView({block:'start'});target?.focus({preventScroll:true});});
   const foot=this.el('div','',card);foot.className='result-foot';foot.append(meaning);this.directionsAction(foot,row,true);
   const toggle=this.button('Details',foot,()=>{const expanded=toggle.getAttribute('aria-expanded')!=='true';toggle.setAttribute('aria-expanded',String(expanded));evidence.hidden=!expanded;});
   this.icon('chevron',toggle);toggle.className='details-toggle';toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-controls','price-evidence-'+i);
   const evidence=this.el('section','',card);evidence.id='price-evidence-'+i;evidence.className='evidence';evidence.hidden=true;evidence.setAttribute('aria-label','Station details for '+row.station_name);
   this.stationDetails(evidence,row);const saved=expanded.get(card.dataset.stationKey);if(saved?.details){evidence.hidden=false;toggle.setAttribute('aria-expanded','true');}if(saved?.advanced)evidence.querySelector('.technical-diagnostics').open=true;
   const attribution=this.el('section','',evidence);attribution.className='detail-source';if(rule){const link=this.link('Attributions','#'+group.id,attribution);link.addEventListener('click',event=>{event.preventDefault();const target=this.shadowRoot.getElementById(group.id);target?.scrollIntoView({block:'start'});target?.focus({preventScroll:true});});}else this.renderNotices(attribution,info);if(row.effective_from)this.el('p','Effective: '+p.instant(row.effective_from)+' to '+p.instant(row.effective_until),evidence).className='detail';
   // No declaration means no sharing or hiding of compulsory text.
   if(!group&&(info.notices?.length||info.licence_url))this.renderNotices(card,info);
  });
  if(groups.size){
   this.el('h3','Attributions',this.resultNotices);
   this.el('p','Full notices apply to the displayed results. Station source records are available in Details → Advanced / Technical diagnostics.',this.resultNotices).className='detail';
   for(const group of groups.values()){
    const block=this.el('article','',this.resultNotices);block.id=group.id;block.className='notice-group';block.setAttribute('tabindex','-1');
    this.el('p','Applies to '+group.count+' displayed '+(group.count===1?'result':'results')+' from this source.',block).className='notice-scope';this.renderNotices(block,group.info);
    // The labelled licence hyperlink already exposes this exact destination.
    block.querySelector('.source-url')?.remove();
   }
  }
  if(sources.size){this.el('span','Source: '+[...sources].join(' · ')+' · ',this.sourceSummary);const info=this.link('Attribution & licences','#result-source-notices',this.sourceSummary);info.addEventListener('click',e=>{e.preventDefault();this.resultNotices.scrollIntoView({block:'start'});this.resultNotices.focus({preventScroll:true});});}this.resultNotices.id='result-source-notices';this.resultNotices.tabIndex=-1;
  this.renderSourceLegend();if(focusKey&&focusSelector)[...this.results.querySelectorAll('.result')].find(card=>card.dataset.stationKey===focusKey)?.querySelector(focusSelector)?.focus({preventScroll:true});
  const total=this.data?.page?.total??this.data?.eligible??this.data?.matched_records??this.rows.length;
  this.count.textContent=total===this.rows.length?total+' stations':this.rows.length+' of '+total+' stations';
  this.more.hidden=!this.catalog.paged_results||total===0;this.more.disabled=false;this.more.setAttribute('aria-disabled',String(this.rows.length>=total));
  this.end.textContent=!this.catalog.paged_results&&this.rows.length<total?'This legacy cache exposes a capped result list; complete browsing requires the consolidated local cache.':this.rows.length&&this.rows.length>=total?'All eligible results shown.':'';
 }
 isDisplayEligible(row){
  return !Object.hasOwn(row,'display_until')||row.display_until===null||FpaDateTime.parse(row.display_until)?.getTime()>Date.now();
 }
 async search(append=false,{refresh=false,fill}={}){
  if(!this.ready||this.searchFallback)return;
  if(this.origin.value==='device'&&!this.usableDeviceFix()){
   if(!refresh){this.editor.open=true;this.message.textContent='Refresh location or choose Home, a saved place or a temporary location.';}
   return;
  }
  const key=this.searchKeyForResults(),rank=this.rank;
  if(!key){
   try{this.context();}catch(error){this.invalidate();this.message.textContent=error.message;this.editor.open=true;}
   return;
  }
  if(append&&(this.busy||this.appliedKey!==key||this.appliedRank!==rank||!this.revision||this.rows.length>=this.data?.page?.total))return;
  if(this.searchRequest?.key===key&&this.searchRequest.rank===rank)return;
  this.expireDisplayedPrices();
  const same=this.appliedKey===key&&this.appliedRank===rank;
  const layout=this.stationLayout();
  const visible=append?fill??layout.more:
   refresh&&same?Math.max(layout.initial,this.rows.length):layout.initial;
  const previous=append?this.rows:[];
  const revision=this.revision;
  const retain=same&&this.rows.every(row=>Object.hasOwn(row,'display_until')&&this.isDisplayEligible(row));
  if(!retain&&!append){this.discardCachedSearch();this.renderResults();}
  const seq=++this.sequence, context=JSON.parse(key);
  const request=this.searchRequest={key,rank};
  const device=this.origin.value==='device';
  this.setSearchBusy(true);
  if(!retain&&!append){
   this.count.textContent='Checking eligible saved prices…';
   this.overviewFreshness.textContent=this.count.textContent;
  }
  this.message.textContent='';
  try{
   if(device&&navigator.permissions?.query){
    let permission;try{permission=await navigator.permissions.query({name:'geolocation'});}catch{/* WebKit may omit this API. */}
    if(seq!==this.sequence)return;
    if(permission?.state==='denied'){this.resetDeviceLocation('denied');return;}
   }
   if(device&&!this.usableDeviceFix()){this.expireDeviceFix();return;}
   const paged=this.catalog.paged_results, compact=this.catalog.compact_results;
   const fetchPage=(offset,limit)=>this.api('query',{...context,...(paged?{browse:{ranking:rank,offset,limit,...(compact?{compact:true}:{})}}:{})});
   const rows=[...previous], keys=new Set(previous.map(row=>this.stationKey(row)));
   let offset=previous.length, data;
   const end=offset+visible;
   do{
    const limit=Math.min(100,end-offset);
    const page=await fetchPage(offset,limit);
    if(seq!==this.sequence)return;
    const incoming=page.results||page[rank]||[];
    if(!Array.isArray(incoming)||paged&&(page.page?.offset!==offset||page.page?.ranking!==rank||
       !Number.isSafeInteger(page.page?.total)||page.page.total<0||incoming.length!==Math.min(limit,Math.max(0,page.page.total-offset))))throw Error('page_mismatch');
    if(offset&&page.page?.revision!==(append?revision:data?.page?.revision)){
     if(!append)throw Error('search_inputs_changed');
     // Revalidate the first batch once when publication changed between pages.
     this.searchRequest=null;this.busy=false;this.cacheChanged=true;
     return this.search();
    }
    for(const row of incoming){
     const station=this.stationKey(row);
     if(keys.has(station))throw Error('duplicate_page');
     if(compact&&!Object.hasOwn(row,'display_until'))throw Error('missing_price_deadline');
     keys.add(station);rows.push(row);
    }
    data=page;offset+=incoming.length;
   }while(paged&&offset<Math.min(end,data.page.total));
   const opened=this.stationDialog;
   if(opened&&!rows.some(row=>this.stationKey(row)===this.stationKey(opened.row)&&JSON.stringify(row)===JSON.stringify(opened.row)))this.closeStationDetails(false);
   this.data=data;this.revision=data.page?.revision;this.applied=context;this.appliedKey=key;this.appliedRank=rank;this.rows=rows;
   if(context.origin.place&&data.origin_label&&this.addressMatches.selectedOptions[0])this.addressMatches.selectedOptions[0].textContent=data.origin_label;
   if(device&&!append)this.comparison={searchedAt:Date.now(),accuracy:this.deviceFix.accuracy,approximate:this.deviceFix.accuracy>200};
   if(!this.sourceDomains)this.renderSources(data.source_licences||this.catalog.source_licences||[],data.domains||{});
   this.updatePeriod(data);
   if(context.mode==='tomorrow'&&data.price_period?.state!=='available'){
    this.mode.value='unified';this.searchRequest=null;return this.search();
   }
   this.summary.textContent='Change search';this.editor.open=false;
   for(const [kind,b]of Object.entries(this.rankButtons))b.setAttribute('aria-pressed',String(kind===rank));
   this.syncOverview();this.renderCachedSearch();this.expireDisplayedPrices();this.renderDeviceLocation();
   if(this.cacheChanged)this.message.textContent='Saved prices changed. Results restarted to preserve their order.';
   this.cacheChanged=false;
  }catch(error){
   if(seq!==this.sequence)return;
   this.discardCachedSearch();this.applied=null;this.comparison=null;this.renderCachedSearch();
   const changed=error.message==='search_inputs_changed';
   this.count.textContent=changed?'Saved prices changed while being read. Refresh to continue.':'Saved prices could not be read. Refresh to retry.';
   this.overviewFreshness.textContent=this.count.textContent;this.message.textContent=this.count.textContent;
  }finally{
   if(this.searchRequest===request){this.searchRequest=null;this.setSearchBusy(false);}
  }
 }

}
const FPA_STYLE=`
.source-legend{margin:10px 0;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:var(--surface);overflow-wrap:anywhere}.source-legend h3{font-size:1rem;margin:0 0 6px}.source-legend ul{display:flex;flex-wrap:wrap;gap:8px 20px;list-style:none;padding:0;margin:0}.source-legend li{display:flex;align-items:center;gap:8px;min-width:0}.source-legend p{font-size:.85rem;margin:6px 0 0}.source-swatch{width:14px;height:14px;flex:0 0 14px;border:1px solid currentColor;border-radius:3px}.provider-brief{font-size:.85rem;margin:4px 0;color:var(--muted)}.result{border-width:2px!important}@media(forced-colors:active){.result{border-color:CanvasText!important}.source-swatch{forced-color-adjust:auto}}
.usage-section{max-width:960px;overflow-wrap:anywhere}.usage-section>summary{font-weight:650}.usage-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:10px 0}.usage-metrics>div{padding:10px;border:1px solid var(--line);border-radius:10px}.usage-metrics span{display:block;font-size:.85rem}.usage-metrics strong{display:block;font-size:1.5rem}.usage-section label{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.usage-section dl{display:grid;grid-template-columns:minmax(100px,1fr) minmax(0,2fr);gap:4px 12px}.usage-section dd{margin:0}.usage-section summary{min-height:44px;display:flex;align-items:center}.usage-section button{margin-top:8px}@media(max-width:400px){.usage-metrics{gap:4px}.usage-metrics>div{padding:6px}.usage-metrics span{font-size:.8rem}}

#overview{max-width:1120px;margin:0 auto 18px}header h1{overflow-wrap:anywhere;font-size:clamp(1.45rem,4vw,2rem)}.overview-location{color:var(--muted);margin:0 0 10px}.overview-rank{display:flex;gap:8px}.overview-rank button[aria-pressed=true]{border:2px solid var(--accent-ink);font-weight:750;background:color-mix(in srgb,var(--fpa-blue) 12%,var(--surface))}.overview-freshness{font-size:.9rem;color:var(--muted);margin:10px 0}.overview-results{display:grid;gap:10px;grid-template-columns:repeat(3,minmax(0,1fr))}.overview-station{padding:16px;border:1px solid var(--line);border-radius:14px;background:var(--surface);min-width:0;overflow-wrap:anywhere;align-self:start}.overview-station h2{font-size:1.05rem;display:block;margin:0 0 4px}.overview-price{font-size:2.4rem;font-weight:750;line-height:1.2;color:var(--accent-ink);margin:6px 0}.overview-price small{font-size:1rem;font-weight:600}.overview-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.overview-notices,.overview-station .source-notice{font-size:.85rem;overflow-wrap:anywhere}.overview-notices:empty{display:none}.overview-notices{margin-top:10px}.overview-notices p{margin:4px 0}.overview-station .directions-actions{margin-bottom:0}.overview-station .directions-actions button{font-size:.9rem}#overview .supplied-metadata{font-size:.85rem}@media(max-width:700px){.overview-results{grid-template-columns:1fr}.overview-station{padding:12px}.overview-station h2{margin-bottom:2px}.overview-price{font-size:2.25rem}.overview-station p{margin:4px 0}}@media(min-width:701px) and (max-width:1000px){.overview-results{grid-template-columns:repeat(2,minmax(0,1fr))}}

.location-toolbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;max-width:960px;margin-bottom:10px}.location-toolbar h2{margin:0}.location-sections>.section-card{margin:0}.location-sections .location-management{padding:12px;margin-top:12px;background:var(--surface)}
.location-sections{display:flex;flex-direction:column;gap:10px;max-width:960px}.location-sections .section-card{padding:14px 16px;min-width:0}.location-sections h3{margin-bottom:6px}.location-sections p{margin:6px 0}.location-sections .saved-place{display:flex;flex-wrap:wrap;align-items:center;gap:8px 20px;margin-top:8px;padding:8px 0 0}.location-sections .saved-place h4{flex:1 1 180px;margin:0}.location-sections ul{display:flex;flex-wrap:wrap;gap:4px 12px;list-style:none;padding:0!important}.location-management{max-width:960px}#locations>p:empty{display:none}
.location-actions{display:flex;flex-wrap:wrap;gap:8px}.saved-place{padding:12px 0;border-top:1px solid var(--line);margin-top:12px}.saved-place h4{margin:0 0 8px;overflow-wrap:anywhere}.location-management{margin-top:16px}.location-management li{margin:10px 0;line-height:1.5}#locations .section-card>button{margin:4px 6px 4px 0}#locations summary{display:flex;align-items:center;min-height:44px}#locations ul{padding-left:20px}#locations li button{margin:4px 0;text-align:left}#locations .action{display:inline-flex;align-items:center;padding:10px 12px;border:1px solid var(--line);text-decoration:none}
.section-back{display:flex;align-items:center;gap:12px;margin:0 0 12px}.section-back button{min-width:72px;min-height:44px}.section-back span{font-size:16px;font-weight:650;min-width:0;overflow-wrap:anywhere}section[tabindex="-1"]:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
.directions-actions{display:flex;align-items:center;flex-wrap:wrap;gap:8px;margin:8px 0}.directions-button{display:inline-flex;align-items:center;box-sizing:border-box;min-height:44px;padding:8px 12px;border:1px solid var(--accent-ink);border-radius:8px;color:var(--accent-ink);font-weight:650;text-decoration:none}.directions-button[aria-disabled=true]{opacity:.6}.directions-actions button{min-height:44px}.navigation-dialog{box-sizing:border-box;width:min(480px,calc(100vw - 24px));max-height:calc(100dvh - 24px);overflow:auto;border:1px solid var(--line);border-radius:14px;padding:20px;background:var(--surface);color:var(--ink);overflow-wrap:anywhere}.navigation-dialog::backdrop{background:#0008}.navigation-dialog label{display:flex;align-items:center;gap:8px;margin:12px 0;flex-wrap:wrap}.navigation-dialog select{width:100%;min-height:44px}.navigation-dialog button,.navigation-open{margin:4px 6px 4px 0;min-height:44px}.navigation-open{display:inline-flex;align-items:center;padding:0 12px;border:1px solid var(--accent-ink);border-radius:8px}.navigation-open[aria-disabled=true]{opacity:.6}.navigation-dialog p{line-height:1.5}
.device-location{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px;padding:10px 12px;margin:8px 0;border:1px solid var(--divider-color);border-radius:12px;background:var(--card-background-color)}
.comparison-notice{flex-basis:100%!important;border-left:3px solid var(--fpa-amber);padding-left:10px}.device-location>p{flex:1 1 180px;margin:0;font-size:.875rem;line-height:1.4}.device-help{flex-basis:100%;font-size:.8125rem}.device-help>summary{min-height:44px;display:flex;align-items:center;cursor:pointer}.device-help p{margin:6px 0}

:host{display:block;height:100%;overflow:auto;box-sizing:border-box;color:var(--primary-text-color,#17283b);background:var(--primary-background-color,#f4f7fb);font:15px system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;--fpa-blue:#0284c7;--fpa-violet:#8b5cf6;--fpa-cyan:#0891b2;--fpa-amber:#d97706;--surface:var(--card-background-color,#fff);--ink:var(--primary-text-color,#17283b);--muted:var(--secondary-text-color,#526170);--line:color-mix(in srgb,var(--ink) 20%,var(--surface));--accent-ink:color-mix(in srgb,var(--ink) 80%,var(--fpa-blue))}
*,*::before,*::after{box-sizing:border-box}[hidden]{display:none!important}main{max-width:1800px;margin:auto;padding:16px max(16px,env(safe-area-inset-right)) max(24px,env(safe-area-inset-bottom)) max(16px,env(safe-area-inset-left));container-type:inline-size}p{line-height:1.5;margin:8px 0}a{color:inherit;text-underline-offset:3px}h1,h2,h3{line-height:1.25}h1{font-size:26px;margin:0}h2{font-size:23px;margin:0 0 16px}h3{font-size:18px;margin:0 0 10px}h2,h3:not(.station){display:flex;align-items:center;gap:10px}.fpa-icon{width:20px;height:20px;flex:none;vertical-align:middle}h2 .fpa-icon{width:26px;height:26px}header{display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-bottom:14px}header img{width:60px;height:60px;object-fit:contain;flex:none}header div{min-width:0;flex:1 1 140px}header button{background:var(--surface)}.integration-version{font-size:12px;color:var(--muted);overflow-wrap:anywhere;margin:4px 0 0}
button,input,select,summary,.sections a,.action{font:inherit;min-width:0;max-width:100%;min-height:44px;border-radius:10px}button,input,select{padding:10px 12px;border:1px solid var(--line);color:inherit;background:var(--surface)}button,summary{cursor:pointer}button{font-weight:550}button:disabled{cursor:default;opacity:.65}button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible,.notice-group:focus-visible{outline:3px solid var(--ink);outline-offset:3px}button[aria-disabled=true]{color:var(--muted)}
.sections{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:0 0 16px}.sections a{--accent:var(--fpa-blue);display:flex;gap:8px;align-items:center;justify-content:center;padding:10px;text-decoration:none;text-align:center;line-height:1.2;border:1px solid color-mix(in srgb,var(--accent) 34%,var(--line));color:color-mix(in srgb,var(--ink) 80%,var(--accent));background:color-mix(in srgb,var(--accent) 9%,var(--surface))}.sections a:nth-child(2){--accent:var(--fpa-violet)}.sections a:nth-child(3){--accent:var(--fpa-cyan)}.sections a:nth-child(4){--accent:var(--fpa-amber)}.sections a[aria-current=page]{font-weight:750;border:2px solid currentColor;background:color-mix(in srgb,var(--accent) 17%,var(--surface));box-shadow:inset 0 -2px 0 currentColor}
.section-card,.search{border:1px solid var(--line);border-radius:15px;background:var(--surface);margin:0 0 16px}.section-card{--accent:var(--fpa-cyan);padding:18px;border-top:3px solid color-mix(in srgb,var(--accent) 70%,var(--ink));background:linear-gradient(115deg,color-mix(in srgb,var(--accent) 8%,var(--surface)),var(--surface) 70%)}#locations{--accent:var(--fpa-violet)}#locations .section-card{--accent:var(--fpa-violet)}#settings .section-card{--accent:var(--fpa-amber)}#locations h2,#locations h3{color:color-mix(in srgb,var(--ink) 78%,var(--fpa-violet))}#settings h2,#settings h3{color:color-mix(in srgb,var(--ink) 78%,var(--fpa-amber))}#sources h2{color:color-mix(in srgb,var(--ink) 78%,var(--fpa-cyan))}
.search{border-color:color-mix(in srgb,var(--fpa-blue) 40%,var(--line));overflow:visible;background:color-mix(in srgb,var(--fpa-blue) 5%,var(--surface))}summary{padding:12px 16px;line-height:1.45}.search-summary{font-weight:650;color:var(--accent-ink)}.search form{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;padding:0 16px 16px}.search label{display:grid;gap:6px;align-content:start;min-width:0}.search label>span{font-size:13px;font-weight:650;color:var(--muted)}.search input,.search select{font-size:16px;width:100%;background:var(--surface);border-color:color-mix(in srgb,var(--ink) 35%,var(--surface));box-shadow:0 1px 2px #00000006}.search select{appearance:none;padding-right:36px}.select-field{position:relative}.select-field::after{content:"";position:absolute;right:16px;bottom:19px;width:8px;height:8px;border-right:2px solid var(--muted);border-bottom:2px solid var(--muted);transform:rotate(45deg);pointer-events:none}.search form>button{color:var(--accent-ink);background:color-mix(in srgb,var(--fpa-blue) 15%,var(--surface));border:1px solid var(--accent-ink);align-self:end}.advanced{grid-column:1/-1}.advanced-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;padding:12px 0}input[type=checkbox]{width:44px;height:44px}.muted,.detail{color:var(--muted)}.detail{font-size:13px;line-height:1.5}.error{color:var(--error-color,#a12721)}.error:empty{display:none}
.result-tools{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin:10px 0}.result-tools>p{font-size:13px;font-weight:550;color:var(--muted)}.rank{display:flex;gap:5px;padding:3px;border-radius:12px;background:color-mix(in srgb,var(--fpa-blue) 6%,var(--surface))}.rank button{border-color:transparent;background:transparent;padding:8px 12px}.rank button[aria-pressed=true]{border:2px solid var(--accent-ink);background:var(--surface);color:var(--accent-ink);font-weight:750}.results,.support-grid{display:grid;grid-template-columns:1fr;gap:12px}.result{min-width:0;overflow-wrap:anywhere;padding:16px;border:1px solid var(--line);border-radius:14px;background:var(--surface);box-shadow:0 2px 6px #00000004;border-top:3px solid color-mix(in srgb,var(--fpa-blue) 50%,var(--line))}.headline{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}.station-heading{display:flex;align-items:flex-start;gap:8px;min-width:0;flex:1}.rank-number{font-size:11px;font-weight:700;color:var(--muted);padding-top:4px;font-variant-numeric:tabular-nums}.station{font-size:17px;font-weight:750;margin:0;min-width:0;line-height:1.3}.price{font-size:30px;line-height:1.1;font-weight:780;font-variant-numeric:tabular-nums;color:var(--accent-ink);padding:7px 9px;border-radius:10px;background:color-mix(in srgb,var(--fpa-blue) 8%,var(--surface));max-width:53%;overflow-wrap:anywhere}.price small{display:block;font-size:11px;line-height:1.3;font-weight:600;text-align:right;white-space:nowrap}.place{display:flex;align-items:baseline;gap:7px;margin:9px 0 7px;line-height:1.4;font-size:14px}.place .fpa-icon{width:15px;height:15px;align-self:center;color:var(--accent-ink)}.place strong{font-size:14px;white-space:nowrap}.place>span{color:var(--muted)}.freshness{display:flex;flex-wrap:wrap;gap:5px 9px;align-items:center;font-size:12px;margin:6px 0}.freshness .fpa-icon{width:14px;height:14px}.freshness span{font-variant-numeric:tabular-nums}.meaning{display:flex;flex-wrap:wrap;gap:5px;margin:9px 0;font-size:11px;line-height:1.5}.meaning-label,.availability-label{padding:2px 7px;border-radius:5px;border:1px solid var(--line)}.meaning-label{color:var(--accent-ink);background:color-mix(in srgb,var(--fpa-blue) 6%,var(--surface))}.availability-label{color:var(--muted)}.result-foot{display:flex;align-items:center;justify-content:space-between;gap:8px;border-top:1px solid var(--line);padding-top:3px}.result-source{font-size:12px;color:var(--muted);min-width:0;line-height:1.4}.result-foot a{min-height:44px;display:flex;align-items:center;max-width:75%}.details-toggle{display:flex;gap:5px;align-items:center;flex:none;font-size:12px;background:transparent;border-color:transparent;padding:8px 4px;color:var(--accent-ink)}.details-toggle .fpa-icon{width:13px;height:13px}.details-toggle[aria-expanded=true] .fpa-icon{transform:rotate(90deg)}.evidence{margin-top:8px;border-top:1px solid var(--line);padding-top:8px;font-size:13px;line-height:1.5}.evidence pre{font-size:12px;white-space:pre-wrap;overflow-wrap:anywhere;max-width:100%}
.pager{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin:14px 0}.pager>span{font-size:13px;color:var(--muted)}.collection-notices:empty{display:none}.collection-notices{margin-top:24px;border-top:1px solid var(--line);padding-top:16px}.collection-notices>h3{font-size:17px}.notice-group{border:1px solid var(--line);border-left:3px solid var(--fpa-cyan);border-radius:10px;padding:14px;background:var(--surface);margin:12px 0;scroll-margin-top:16px}.notice-group>p:first-child{font-weight:650}.notice-scope{font-size:12px;color:var(--muted)}.source-notice{font-size:13px;line-height:1.5;white-space:normal;color:var(--ink);overflow-wrap:anywhere}.notice-group>a{display:inline-flex;align-items:center;min-height:44px}.notice{font-size:13px;padding:10px 12px;border-left:3px solid var(--fpa-amber);border-radius:8px;background:var(--surface)}.action{display:inline-flex;align-items:center;padding:10px 0}.status-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:12px}article{min-width:0;overflow-wrap:anywhere}dl{margin:0}dt{font-size:12px;font-weight:650;color:var(--muted)}dd{margin:3px 0 12px}.empty{padding:24px;border:1px dashed var(--muted);border-radius:12px}
@container(min-width:680px){.results,.support-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@container(min-width:1120px){.results{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(max-width:1000px){.search form{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:600px){main{padding-top:12px}header{margin-bottom:10px}header img{width:48px;height:48px}h1{font-size:23px}.sections{grid-template-columns:repeat(2,minmax(0,1fr));gap:6px;margin-bottom:10px}.sections a{font-size:13px;padding:8px 6px;gap:6px}.sections .fpa-icon{width:17px;height:17px}.search{margin-bottom:0}.search form,.advanced-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.search form{padding:0 12px 12px}.search summary{font-size:14px;padding:10px 12px}.advanced-grid label{grid-column:1/-1}.result-tools{margin:8px 0}.rank button{font-size:13px}.result{padding:12px}.price{font-size:28px}.freshness{font-size:12px}.result-foot a{max-width:73%}header button{font-size:14px;padding:8px}.section-card{padding:16px}}@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}
.navigation-dialog h2{margin:0 0 12px}.navigation-dialog .navigation-station{font-weight:750;margin:0 0 4px}.navigation-dialog .navigation-address{margin:0 0 16px;color:var(--muted)}.navigation-dialog .navigation-remember{flex-wrap:nowrap;min-height:44px;margin:4px 0;cursor:pointer}.navigation-remember input{flex:none;width:20px;height:20px;min-height:20px;margin:0}.navigation-dialog .navigation-open{display:flex;justify-content:center;box-sizing:border-box;width:100%;margin:12px 0 4px;padding:10px 14px;background:var(--accent-ink);color:var(--surface);font-weight:750;text-decoration:none}.navigation-dialog>button{display:block;width:100%;margin:4px 0;background:transparent}.navigation-dialog>p[role=status]:empty{display:none}.navigation-dialog>details{margin-top:12px}.navigation-dialog summary{cursor:pointer;display:flex;align-items:center;min-height:44px}.navigation-dialog .detail{font-size:13px}.navigation-dialog [hidden]{display:none!important}
.result-tools>p{margin-inline-start:auto}
@media(max-width:600px){.result-tools{margin:4px 0;gap:2px}.rank{padding:0}.result-tools>p{flex-basis:100%;margin:0}header{margin-bottom:4px}main{padding-top:8px}}
.search form{padding-top:8px}
.station-facts{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:8px 12px}.station-facts dt,.station-facts dd{margin:0;overflow-wrap:anywhere}.technical-diagnostics{margin-top:12px}.technical-diagnostics summary{min-height:44px;box-sizing:border-box;cursor:pointer;padding:12px 0}.supplied-metadata{border-top:1px solid var(--line);margin-top:16px;padding-top:8px;overflow-wrap:anywhere}.supplied-metadata h4,.supplied-metadata h5{margin:8px 0}.source-fields{padding-inline-start:12px;border-inline-start:1px solid var(--line)}.source-fields dd{margin-bottom:8px}.source-fields dt{color:var(--ink)}
`;
const FPA_COMPACT_STYLE=`
.result-tools{display:grid;grid-template-columns:1fr auto;gap:4px 12px;margin:8px 0}.result-context{grid-column:1/-1;margin:0;font-size:14px;color:var(--ink)}.result-context .fuel-chip{font-weight:700;color:var(--accent-ink)}.result-tools .rank{grid-column:1;grid-row:2;justify-self:start}.result-tools>p:not(.result-context){margin:0;grid-column:2;grid-row:2;flex-basis:auto;font-size:13px}.source-summary{font-size:12px;line-height:1.4;margin:0 0 8px;color:var(--muted)}.source-summary:empty,.result-context:empty{display:none}.source-summary a{color:inherit;text-underline-offset:3px}
.results{gap:8px;align-items:start}.results .result{padding:10px 12px;border-top-width:1px;border-radius:10px}.results .rank-number{display:none}.results .headline{gap:8px;align-items:center}.results .station{font-size:15px;line-height:1.25}.results .price{font-size:25px;padding:3px 6px;max-width:55%;white-space:nowrap;flex-shrink:0}.results .price small{display:inline;font-size:12px}.results .place{font-size:12px;line-height:1.3;margin:5px 0;gap:5px}.results .place strong{font-size:12px}.results .place>span{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}.results .meaning{margin:4px 0;font-size:10px;gap:4px}.results .meaning span{padding:0 5px}.results .availability-label{display:none}.results .result-foot{padding-top:0;gap:4px}.results .directions-actions{margin:0;display:flex;min-width:0;flex:1;flex-wrap:wrap}.results .directions-button,.results .details-toggle{min-height:44px;box-sizing:border-box;font-size:13px;padding:8px}.results .directions-button[aria-disabled=true]{font-size:12px}.results .directions-actions>.detail{font-size:11px}.results .directions-button{border:0;background:transparent}.results .evidence{grid-column:1/-1}.detail-source{margin-top:12px;border-top:1px solid var(--line)}
.results .result{padding-block:8px}.results .result-foot .meaning{margin:0;flex-shrink:0;max-width:45%}.results .result-foot .meaning-label{max-width:100px}.results .availability-label{display:inline}.results .directions-button{max-width:none}.results .directions-actions{justify-content:flex-end}.results .details-toggle{margin-left:auto}
@container(min-width:680px){.results{grid-template-columns:repeat(2,minmax(0,1fr))}}
@container(min-width:1200px){.results{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:360px){.results .price{font-size:22px}.results .station{font-size:14px}}

/* Find fuel summary and existing search editor controls. */
.result-source{font-size:.8125rem;margin:4px 0;overflow-wrap:anywhere}.result-source a{display:inline-flex;align-items:center;min-height:44px;box-sizing:border-box}.notice-group .source-terms-link{display:inline-flex;align-items:center;min-height:44px}.collection-notices:empty{display:none}
.result-tools .rank button[hidden]{display:none}
.result-tools{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px 12px;margin:0 0 10px;min-width:0}
.result-tools .result-context{display:block;flex:0 0 100%;font-size:1.125rem;font-weight:650;line-height:1.4;color:var(--ink);overflow-wrap:anywhere;min-width:0;margin:0 0 4px}
.result-context:empty::before{content:'Choose search criteria'}
.result-tools .result-context .fuel-chip{font-weight:inherit;color:inherit}
.result-tools .rank{display:flex;flex-wrap:wrap;gap:6px;max-width:100%;box-sizing:border-box;padding:3px;min-width:0}
.result-tools .rank button{min-height:44px;box-sizing:border-box;font-size:.875rem;line-height:1.3;padding:8px 10px;white-space:normal;overflow-wrap:anywhere;max-width:100%}
.result-tools .rank .change-search{border:1px solid var(--line);background:var(--surface);color:var(--accent-ink);font-weight:600}
.result-tools>p:not(.result-context){flex:0 1 auto;min-width:0;overflow-wrap:anywhere;font-size:.8125rem;margin:0}
.search>summary[hidden]{display:none}
.search:not([open]){display:none}
`;
const FPA_IPAD_STYLE=`
.results .result{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:8px}
.results .headline{display:contents}
.results .station-heading{grid-column:1/-1}
.results .station-heading{display:flex;align-items:baseline;justify-content:space-between;gap:8px;width:100%;min-width:0}
.results .station{flex:1;min-width:0;overflow-wrap:anywhere}
.station-distance{flex:none;white-space:nowrap;font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums}
.results .price{grid-column:2;grid-row:2;align-self:center;max-width:100%}
.results .place{grid-column:1;grid-row:2;min-width:0}
.results .result-foot{grid-column:1/-1}
.source-terms-link{display:inline-flex;align-items:center;min-height:44px}
.source-url{font-size:12px;color:var(--muted);overflow-wrap:anywhere;user-select:text}
`;
fpaInstallConsumerUx(FpaFuelCheckReview);
fpaInstallAtlasUx(FpaFuelCheckReview);
fpaInstallMonitorUx(FpaFuelCheckReview);
if (!customElements.get('fuel-prices-atlas')) {
  customElements.define('fuel-prices-atlas',FpaFuelCheckReview);
}

const FPA_HEADER_STYLE=`header{flex-wrap:nowrap;gap:10px;margin-bottom:14px}header img{width:40px;height:40px}header .product-identity{flex:1 1 0;min-width:0}header .product-title{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;min-width:0}header h1{font-size:clamp(1.15rem,3.5vw,1.5rem);line-height:1.25;margin:0;overflow-wrap:anywhere}.lifecycle-badge{display:inline-flex;align-items:center;flex:none;background:#b71c1c;color:#fff;border-radius:999px;padding:3px 6px;font-size:10px;line-height:1.2;font-weight:750;letter-spacing:.04em}header button{flex:none;min-height:44px;min-width:44px}.overview-title{font-size:1.15rem;margin:0 0 4px;overflow-wrap:anywhere}@media(max-width:600px){header{gap:8px;margin-bottom:10px}header img{width:32px;height:32px}header h1{font-size:1.125rem}header button{font-size:12px;padding:8px}.overview-title{font-size:1rem}}
header .release-meta{display:inline-flex;align-items:baseline;gap:6px;min-width:0;max-width:100%}
header .header-version{font-size:.75rem;line-height:1.3;color:var(--muted);font-weight:400;min-width:0;overflow-wrap:anywhere}
header .lifecycle-badge{align-self:baseline}
`;

const FPA_USER_UX_STYLE=`
.overview-freshness{overflow-wrap:anywhere}.provider-diagnostics{margin-top:12px}.provider-diagnostics summary{min-height:44px}#overview .detail a{display:inline-flex;align-items:center;min-height:44px}
@media(max-width:600px){.station-facts{grid-template-columns:minmax(0,1fr)}.station-facts dd{margin-bottom:8px}.usage-metrics{grid-template-columns:minmax(0,1fr)}.usage-section dl{grid-template-columns:minmax(0,1fr)}}
`;
const FPA_SOURCES_STYLE='.status-grid{align-items:start}.source-group{margin-bottom:12px}.source-group>summary{font-weight:700}';
const FPA_DEV44_STYLE=`
.results .result-foot{flex-wrap:wrap}.results .directions-actions{flex:0 1 auto;max-width:100%;min-width:0}.results .directions-button{white-space:nowrap}.station-phone a{display:inline-flex;align-items:center;min-height:44px}
.usage-section summary::before{content:'▸';display:inline-block;margin-right:.5em;transition:transform .15s}
.usage-section details[open]>summary::before,.usage-section[open]>summary::before{transform:rotate(90deg)}
.usage-history label,.delayed-victoria label{display:flex;align-items:center;gap:10px;min-height:44px}
.usage-history input[type=checkbox],.delayed-victoria input[type=checkbox]{width:20px;height:20px;min-width:20px;min-height:20px;flex:none}
`;


