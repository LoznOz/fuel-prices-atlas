/* Development-only synthetic flow responses; actual native schemas tested in Python. */
function installProviderFixture(config){
 const original=hass.callApi.bind(hass);let code,step='menu',draft=null;
 window.reviewProviderMode='configured';window.reviewProviderState='configured';window.reviewFailure=false;window.reviewFlowCalls=[];
 window.reviewDomains=()=>Object.fromEntries(config.providers.map(p=>{
  const state=window.reviewProviderState,pending=['empty','initial','publication','failure'].includes(state);
  return [p.provider,{cache_state:pending?'missing':'acquired_cache',current_price_count:pending?0:1,
   credential_status:state==='empty'?'not_configured':state==='failure'?'invalid_auth':'saved',
   automatic_updates_configured:['initial','publication','failure','operational'].includes(state),acquisition_enabled:['initial','publication','operational'].includes(state),
   ...(state==='publication'?{refreshing_operation:'prices'}:{}),
   ...(p.provider==='NT'&&['initial','publication'].includes(state)?{nt_batch_progress:{state:state==='initial'?'scheduled':'downloading',received_price_batches:state==='initial'?0:1,expected_price_batches:2}}:{})}];
 }));
 const entries=()=>window.reviewProviderMode==='empty'?[]:config.providers.map(p=>({provider:p.provider,entry_id:p.service}));
 const base=(type,extra={})=>({type,flow_id:'synthetic-dev75',...extra});
 const menu=()=>base('menu',{menu_options:['routine_updates','provider_details']});
 const routine=()=>{
  const p=config.providers.find(p=>p.provider===code),d=p.defaults;
  const values=code==='WA'?{enabled:d.enabled,resume_after_review:false,rolling_limit:d.rolling_limit}:
   {enabled:d.enabled,price_minutes:d.price_minutes,catalogue_hours:d.catalogue_hours,rolling_limit:d.rolling_limit,resume_after_review:false};
  return base('form',{step_id:code==='WA'?'wa_dormant':'routine_updates',data_schema:Object.entries({...values,...draft}).map(([name,value])=>({name,type:typeof value==='boolean'?'boolean':'integer',required:true,default:value})),errors:{}});
 };
 const conditions=()=>{
  const policy=config.compliance.policies[config.compliance.bindings[code]];
  return base('form',{step_id:code==='WA'?'wa_use':policy?'provider_use':'provider_details',
   data_schema:code==='WA'||policy?[{name:'acknowledge',type:'boolean',required:true,default:false}]:[],errors:{},
   description_placeholders:{...(code==='WA'?config.wa:policy?{provider:policy.source,conditions:policy.acknowledgement.text,licence_url:policy.licence_url}:{connection_help:'Connection saved; access and usable prices are separate.'}),
    review_prompt:draft?'Review and submit the returned draft to apply settings.':''}});
 };
 hass.callApi=async(method,endpoint,body={})=>{
  if(endpoint.endsWith('/request_safety')&&body.operation==='storage_statistics'){
   const measured='2027-01-01T00:00:00+00:00';
   return {storage_statistics:{measured_at:measured,inventory:{measured_at:measured,coverage:'complete',issues:[],files:18,logical_bytes:9000000,allocated_bytes:9400000,categories:[
    {category:'Home Assistant FPA stores',files:8,logical_bytes:4000000,allocated_bytes:4100000},
    {category:'Routine provider data — source bodies',files:10,logical_bytes:5000000,allocated_bytes:5300000}]},
    providers:[{provider:'WA',coverage:'complete',files:10,other_files:2,logical_bytes:5000000,other_logical_bytes:4096,allocated_bytes:5300000,other_allocated_bytes:8192}]}};
  }
  if(endpoint.startsWith('config/config_entries/options/flow')){
   reviewFlowCalls.push({method,endpoint,body:structuredClone(body)});
   if(method==='DELETE')return {};
   if(window.reviewFailure)throw Error('Synthetic connection failure');
   if(endpoint.endsWith('/flow')){code=config.providers.find(p=>p.service===body.handler)?.provider;step='menu';draft=null;return menu();}
   if(body.next_step_id==='routine_updates'){step='routine';return routine();}
   if(body.next_step_id==='provider_details'){step='conditions';return conditions();}
   if(step==='routine'){
    if(body.enabled&&(code==='WA'||config.compliance.bindings[code])){draft=body;step='conditions';return conditions();}
    return base('create_entry');
   }
   if(step==='conditions'&&(code==='WA'||config.compliance.bindings[code])&&!body.acknowledge)return {...conditions(),errors:{base:'provider_use_confirmation_required'}};
   if(draft){step='routine';return routine();}
   return base('create_entry');
  }
  if(body.operation==='support'){
   const state=window.reviewProviderState,enabled=['operational','initial','publication','failure','issues'].includes(state),fault=['failure','issues'].includes(state),available=['configured','operational','issues'].includes(state);
   const background_updates_recovery={};
   for(const provider of config.providers)for(const region of provider.regions||[provider.provider])background_updates_recovery[region]={updates_configured:enabled,active_hold:fault,operator_intervention_required:fault,
    recovery_action:fault?'hold':enabled?'wait':null,recovery_state:fault?'processing_review_required':enabled?'scheduled':'operator_disabled',
    data_impact:available?'Saved prices remain available under their eligibility rules.':'There are no accepted saved prices for this source.',
    explanation:fault?'Synthetic connection or validation problem.':enabled?'Synthetic routine cadence.':'Automatic updates are off.',
    next_action:fault?'Review the synthetic provider scenario.':null,
    ...(enabled&&!fault?{next_permitted_attempt:new Date(Date.now()+3600000).toISOString()}:{}),
    ...(state==='publication'&&provider.provider==='NT'?{nt_batch_progress:{reference_staged:true}}:{})};
   return {schema:'fpa.support.v1',fixture:'Authored simulation; no operational measurements',health_performance:{event_loop_lag:'not_measured'},provider_api_activity:{},cache_data_quality:{},background_updates_recovery,integration_environment:{version:config.version||panel.catalog.integration_version},troubleshooting_support:{recent_safe_errors:fault?[{provider:'synthetic',category:'scenario_failure'}]:[]}};
  }
  const result=await original(method,endpoint,body);
  if(body.operation==='catalog')return {...result,provider_setup:config.providers,provider_entries:entries()};
  if(body.operation==='status'&&window.reviewProviderState!=='configured')return {domains:window.reviewDomains()};
  if(body.operation==='query'&&['empty','initial','publication','failure'].includes(window.reviewProviderState))return {...result,results:[],page:{...result.page,total:0},domains:window.reviewDomains(),search_state:'prices_unavailable'};
  return result;
 };
 const apply=()=>{if(!window.panel?.ready)return setTimeout(apply,20);panel.catalog.provider_setup=config.providers;panel.catalog.provider_entries=entries();};apply();
}
module.exports=installProviderFixture;
