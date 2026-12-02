/* Native HA panel. Search context belongs to this element/client only. */
class FpaNswReview extends HTMLElement {
 constructor(){super();this.attachShadow({mode:'open'});this.sequence=0;this.lookupSequence=0;this.userId=null;}
 set hass(value){
  const changed=this.userId!==value?.user?.id;
  this._hass=value;
  if(changed){this.clear();this.userId=value?.user?.id;if(this.userId)this.initialize();}
 }
 disconnectedCallback(){this.clear();this.userId=null;}
 clear(){this.sequence++;this.lookupSequence++;this.shadowRoot.replaceChildren();this.ready=false;this.place=null;clearInterval(this.timer);}
 el(tag,text='',parent=this.shadowRoot){const n=document.createElement(tag);n.textContent=text;parent.append(n);return n;}
 async api(operation,payload={}){
  if(!this._hass?.user?.id)throw Error('signed_out');
  return this._hass.callApi('POST','fuel_prices_atlas/nsw_review',{operation,payload});
 }
 async initialize(){
  const generation=++this.sequence;
  try{
   const catalog=await this.api('catalog');if(generation!==this.sequence)return;
   this.catalog=catalog;
   this.el('style',`:host{display:block;color:var(--primary-text-color,#17283b);background:var(--primary-background-color,#f1f5f8);height:100%;overflow:auto;font:15px system-ui}main{max-width:1160px;margin:auto;padding:24px}header{display:flex;align-items:center;gap:16px}header img{width:70px;height:70px;object-fit:contain}h1{font-size:28px}h2{font-size:20px}p{line-height:1.55}form{display:flex;flex-wrap:wrap;gap:16px;padding:20px;background:var(--card-background-color,white);border:1px solid #a7b9c6;border-radius:12px}label{display:grid;gap:6px}input,select,button{font:inherit;padding:9px;border:1px solid #a7b9c6;border-radius:6px;max-width:100%;color:inherit;background:var(--card-background-color,white)}button{cursor:pointer}input[type=number]{width:130px}.notice{background:#fff1cc;color:#17283b;padding:16px;border-radius:10px;margin:18px 0}.columns{display:grid;grid-template-columns:1fr 1fr;gap:20px}article{padding:16px;border:1px solid #b7c6d0;border-radius:10px;margin:10px 0;background:var(--card-background-color,white)}b{font-size:22px}.detail{font-size:13px;line-height:1.5}.error{color:var(--error-color,#a12721)}@media(max-width:720px){main{padding:16px}.columns{grid-template-columns:1fr}h1{font-size:23px}}`);
   const main=this.el('main'),header=this.el('header','',main),image=this.el('img','',header);
   image.src='/fuel-prices-atlas-nsw-review-icon.png';image.alt='Fuel Prices Atlas';
   const title=this.el('div','',header);this.el('h1','NSW fuel review',title);
   this.el('p','Genuine retained prices / provisional interpretation / local cached search',title);
   this.el('p',catalog.geocoding,main);
   const form=this.el('form','',main);
   const input=(caption,tag='input')=>{const l=this.el('label',caption,form);return this.el(tag,'',l);};
   this.enabled=input('Show provisional results');this.enabled.type='checkbox';this.enabled.checked=false;
   this.mode=input('Price view','select');this.option(this.mode,'archive','Archived as-of capture');this.option(this.mode,'current','Current eligibility');
   this.origin=input('Search origin','select');for(const p of catalog.presets)this.option(this.origin,p.id,p.label);
   this.option(this.origin,'coordinates','Manual latitude / longitude');this.option(this.origin,'lookup','Selected retained station address');
   this.lat=input('Latitude');this.lat.type='number';this.lat.min='-90';this.lat.max='90';this.lat.step='any';
   this.lon=input('Longitude');this.lon.type='number';this.lon.min='-180';this.lon.max='180';this.lon.step='any';
   this.fuel=input('Fuel','select');for(const p of catalog.products)this.option(this.fuel,p.code,p.label);
   this.fuel.value=catalog.products.some(p=>p.code==='PDL')?'PDL':catalog.products[0]?.code||'';
   this.radius=input('Straight-line radius (km)');this.radius.type='number';this.radius.min='0';this.radius.max='500';this.radius.step='any';this.radius.value='30';
   this.address=input('Station name, address or suburb text');this.address.type='text';this.address.maxLength=120;
   const find=this.el('button','Find retained addresses',form);find.type='button';
   this.matches=input('Choose a specific retained station point','select');
   const submit=this.el('button','Search cached prices',form);submit.type='submit';
   this.notice=this.el('div','',main);this.notice.className='notice';
   this.message=this.el('p','',main);this.message.className='error';
   const columns=this.el('div','',main);columns.className='columns';
   this.lists={};for(const [key,name] of [['nearest','Five nearest'],['cheapest','Five cheapest']]){const s=this.el('section','',columns);this.el('h2',name,s);this.lists[key]=this.el('div','',s);}
   this.el('p',catalog.coverage+' Live pump price & availability are not confirmed.',main);
   this.el('p','Temporary client selections do not change Home, saved places or another client. No provider calls or general geocoder. Browser current-location selection remains outside this review.',main);
   for(const control of [this.enabled,this.mode,this.origin,this.lat,this.lon,this.fuel,this.radius])control.addEventListener('change',()=>{this.invalidate();this.search();});
   for(const control of [this.lat,this.lon,this.radius])control.addEventListener('input',()=>this.invalidate());
   this.address.addEventListener('input',()=>{this.lookupSequence++;this.place=null;this.matches.replaceChildren();if(this.origin.value==='lookup')this.invalidate();});
   this.matches.addEventListener('change',()=>{this.place=this.matches.value;this.origin.value='lookup';this.invalidate();this.search();});
   find.addEventListener('click',()=>this.lookup());
   form.addEventListener('submit',event=>{event.preventDefault();this.invalidate();this.search();});
   this.ready=true;this.search();
   this.timer=setInterval(()=>{if(this.ready&&this.mode.value==='current')this.search();},60000);
  }catch(error){if(generation===this.sequence)this.el('p','Local HA review unavailable. Check the approved offline host and profile option.');}
 }
 option(select,value,label){const n=this.el('option',label,select);n.value=value;}
 invalidate(){this.sequence++;if(this.lists)for(const list of Object.values(this.lists))list.replaceChildren();if(this.notice)this.notice.textContent='Selection changed; evaluating the local cache.';}
 async lookup(){
  const seq=++this.lookupSequence;this.message.textContent='';
  try{const value=await this.api('lookup',{text:this.address.value});if(seq!==this.lookupSequence)return;
   this.matches.replaceChildren();this.option(this.matches,'','Select a match');
   for(const row of value.matches)this.option(this.matches,row.id,row.label);
   this.message.textContent=value.total_matches?`${value.total_matches} retained matches${value.limited?' / first 12 shown; refine the text':''}. Select a station point.`:'No retained match. Use coordinates or a preset; nothing was sent to a geocoder.';
  }catch(error){if(seq===this.lookupSequence)this.message.textContent='Address lookup rejected or unavailable.';}
 }
 context(){
  let origin;
  if(this.origin.value==='coordinates'){
   if(!this.lat.value.trim()||!this.lon.value.trim())throw Error('coordinates_required');
   origin={latitude:Number(this.lat.value),longitude:Number(this.lon.value)};
  }else if(this.origin.value==='lookup'){
   if(!this.place)throw Error('select_a_match');origin={place:this.place};
  }else origin={preset:this.origin.value};
  if(!this.radius.value.trim())throw Error('radius_required');
  return {enabled:this.enabled.checked,mode:this.mode.value,fuel:this.fuel.value,radius_km:Number(this.radius.value),origin};
 }
 presentation(){return FpaDateTime.presentation(this._hass);}
 async search(){
  if(!this.ready)return;
  const seq=++this.sequence;
  try{const data=await this.api('query',this.context());if(seq!==this.sequence)return;
   const p=this.presentation();this.message.textContent='';
   const age=data.acquisition_age_seconds===null?'unknown':p.number(data.acquisition_age_seconds/3600,1)+' hours';
   this.notice.textContent=`${data.status.replaceAll('_',' ')} / ${data.source}. ${data.explanation} Acquired: ${p.instant(data.acquired_utc)}. Acquisition age now: ${age}. Current cache: ${data.current_cache}. ${data.mode==='archive'?'Archive as-of: '+p.instant(data.archive_as_of_utc)+'.':''} ${data.eligible} eligible in radius.`;
   for(const kind of ['nearest','cheapest']){
    const list=this.lists[kind];list.replaceChildren();
    if(!data[kind].length)this.el('p','No eligible results for this selection. Expired current data is not replaced with archived prices.',list);
    data[kind].forEach((row,i)=>{const card=this.el('article','',list);this.el('strong',`${i+1}. ${row.station_name}`,card);
     this.el('p',row.address,card);this.el('b',p.number(Number(row.price_exact))+' AUD/L / provisional',card);
     const detail=this.el('p',p.number(row.distance_km)+' km / Original source update: '+row.source_update_original+' / zone unknown / availability unknown',card);detail.className='detail';
    });
   }
  }catch(error){if(seq===this.sequence){for(const list of Object.values(this.lists))list.replaceChildren();this.notice.textContent='No results displayed.';this.message.textContent='Search rejected or unavailable. Check coordinates, selected address, radius, fuel and profile enablement.';}}
 }
}
customElements.define('fuel-prices-atlas-nsw-review',FpaNswReview);
