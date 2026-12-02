"""Loopback-only HA card for the existing FPA integration's development source."""
import ipaddress
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from .const import DOMAIN
from .data import runtime
from .development_presentation import presentation,SCRIPT

def local(request):
    try:allowed=ipaddress.ip_address(request.remote).is_loopback
    except (ValueError,TypeError):allowed=False
    if not allowed:raise web.HTTPForbidden()

def visible(coordinator):
    data=coordinator.data
    if coordinator.settings.mode=='current' and coordinator.source is not None:
        phase=coordinator.source.phase(coordinator.settings,coordinator.clock())
        if phase in ('expired','future_acquisition'):
            return {**data,'nearest':[],'cheapest':[],'diagnostics':{**data['diagnostics'],
                'mode':'current','historical':False,'cache_state':phase,'current_as_of_cache_state':phase,
                'outcome':'expired_no_results','eligible_in_radius':0}}
    return data

class Card(HomeAssistantView):
    url='/fuel-prices-atlas-development';name=f'{DOMAIN}:development';requires_auth=False
    async def get(self,request):
        local(request)
        return web.Response(text=HTML,content_type='text/html',headers={'Cache-Control':'no-store',
            'Content-Security-Policy':"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'",'X-Content-Type-Options':'nosniff'})
class State(HomeAssistantView):
    url=f'/api/{DOMAIN}/development';name=f'{DOMAIN}:development_state';requires_auth=False
    async def get(self,request):
        local(request);hass=request.app['hass'];c=runtime(hass).snapshot_coordinator
        data=visible(c)
        entities=[{'entity_id':s.entity_id,'state':s.state,'attributes':dict(s.attributes)}
            for s in hass.states.async_all('sensor') if s.entity_id.startswith('sensor.fpa_development_')]
        display=presentation(data,time_zone=hass.config.time_zone,
            language=getattr(hass.config,'language',None),country=getattr(hass.config,'country',None))
        from .fuel_names import selected_label
        return web.json_response({**data,'entities':entities,'presentation':display,
            'fuel_presentation':{'selected_label':selected_label(c)}},headers={'Cache-Control':'no-store'})
class Configure(HomeAssistantView):
    url=f'/api/{DOMAIN}/development/configure';name=f'{DOMAIN}:development_configure';requires_auth=False
    async def post(self,request):
        local(request)
        if request.headers.get('Origin') not in (None,str(request.url.origin())) or request.content_type!='application/json':
            raise web.HTTPForbidden()
        if request.content_length is None or request.content_length>2048:raise web.HTTPBadRequest()
        try:
            values=await request.json()
            if type(values) is not dict:raise ValueError()
            await request.app['hass'].services.async_call(DOMAIN,'configure_development_snapshot',values,blocking=True)
        except Exception:return web.json_response({'error':'invalid_development_settings'},status=400)
        return web.json_response({'configured':True})
def register(hass):
    for view in (Card(),State(),Configure()):hass.http.register_view(view)

HTML='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FPA · Victorian delayed prices</title>
<style>:root{font:15px system-ui,sans-serif;color:#17283b;background:#f1f5f8}*{box-sizing:border-box}body{margin:0}main{max-width:1160px;margin:auto;padding:32px 24px}header{display:flex;justify-content:space-between;align-items:center;gap:24px}.eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:.14em;color:#45667c;font-weight:700}h1{font-size:30px;margin:6px 0 10px;letter-spacing:-.025em}h2{font-size:19px;margin:0}.muted{color:#526b7e;font-size:13px}.pill{font-size:12px;background:#dfeaf0;border-radius:30px;padding:8px 12px;font-weight:650;white-space:nowrap}.notice{padding:17px 20px;border-radius:12px;background:#fff1cc;border:1px solid #e7c375;margin:24px 0 18px;line-height:1.6}.notice.expired{background:#fff0ef;border-color:#e8b2ac}.notice strong{display:block}.controls{background:white;border-radius:14px;padding:18px;display:flex;gap:16px;align-items:end;flex-wrap:wrap;border:1px solid #d9e3eb}label{font-size:12px;color:#456176;display:grid;gap:6px}select,input,button{font:inherit;border:1px solid #bacbd8;border-radius:7px;padding:9px 11px;background:white;color:#17283b}input{width:110px}button{cursor:pointer;background:#183f58;color:white;border:1px solid #183f58;font-weight:600}.metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}.metric{padding:17px;background:#e7eef3;border-radius:12px}.metric b{display:block;font-size:24px;margin-top:5px}.columns{display:grid;grid-template-columns:1fr 1fr;gap:18px}.panel{background:white;border:1px solid #d9e3eb;border-radius:14px;overflow:hidden}.panel-head{padding:20px;border-bottom:1px solid #e5ebef}.station{padding:17px 20px;display:grid;grid-template-columns:28px 1fr auto;gap:12px;border-bottom:1px solid #edf1f4;align-items:center}.rank{color:#7390a4;font-size:17px}.station strong{font-size:14px}.detail{font-size:11px;color:#60798b;margin-top:5px}.price{font-variant-numeric:tabular-nums;font-size:22px;font-weight:700;text-align:right}.price small{display:block;font-size:10px;font-weight:400;color:#60798b;margin-top:3px}.empty{padding:38px 24px;color:#637a8a;min-height:190px}.foot{margin-top:20px;font-size:12px;color:#536e80;line-height:1.7}details{margin-top:20px;background:white;border-radius:12px;padding:16px}pre{white-space:pre-wrap;word-break:break-word;font-size:11px}#message{font-size:12px;color:#8d302a}@media(max-width:750px){main{padding:22px 14px}.columns{grid-template-columns:1fr}.metrics{grid-template-columns:1fr 1fr}header{align-items:start}h1{font-size:25px}.pill{white-space:normal}.station{padding:15px}.price{font-size:20px}}</style></head>
<body><main><p><a href="/fuel-prices-atlas-nsw-review">NSW provisional location and fuel review (authenticated HA panel)</a></p><header><div><div class="eyebrow">Fuel Prices Atlas · Development</div><h1 id="fuel-title">Fuel prices</h1><div class="muted">One FPA integration · Shared exact Core · <span id="radius-summary">Configured straight-line radius</span></div></div><div class="pill">OFFLINE SEALED SNAPSHOT</div></header>
<section id="notice" class="notice"><strong>Loading verified snapshot…</strong></section>
<form id="controls" class="controls"><label>Presentation<select id="mode"><option value="historical">Historical as-of capture</option><option value="current">Current-as-of · expiry enforced</option></select></label><label>Fresh for (seconds)<input id="fresh" type="number" min="0" required></label><label>Expire after (seconds)<input id="expire" type="number" min="1" required></label><label>Location<select id="location"><option value="torquay">Torquay catalogue station</option><option value="bangalow">Bangalow</option></select></label><button>Apply locally</button><span id="message"></span></form>
<section class="metrics"><div class="metric"><span id="fuel-count-label">Stations within radius</span><b id="eligible">—</b></div><div class="metric">Canonical delayed prices<b id="canonical">—</b></div><div class="metric">Rejected observations<b id="rejected">—</b></div><div class="metric">Current-as-of cache<b id="current">—</b></div></section>
<section class="columns"><article class="panel"><div class="panel-head"><h2>Five nearest</h2><div class="muted">Distance first · exact amount resolves ties</div></div><div id="nearest"></div></article><article class="panel"><div class="panel-head"><h2>Five cheapest</h2><div class="muted">Exact AUD/L first · distance resolves ties</div></div><div id="cheapest"></div></article></section>
<div class="foot">Provider publication is DELAYED (approximately 24 hours). Source-change time and genuine acquisition time are distinct. The configurable acquisition-cache limits here are development test settings, not a recommended VIC operational policy.</div><div class="foot" id="provenance"></div><details><summary>Home Assistant entities & provenance diagnostics (local times and original values)</summary><pre id="diagnostics"></pre></details></main>
<script>''' + SCRIPT + '''const $=id=>document.getElementById(id);let editing=false,busy=false,fuelLabel='Unidentified fuel';function text(tag,value,cls){const el=document.createElement(tag);el.textContent=value;if(cls)el.className=cls;return el}function stations(id,rows,d,displayRows){const box=$(id);box.replaceChildren();if(!rows.length){box.append(text('div',d.cache_state==='expired'?'Expired acquisition: priced rankings are suppressed.':'No eligible '+fuelLabel+' stations in this radius.','empty'));return}rows.forEach((r,i)=>{const p=displayRows[i];const line=text('div','','station');line.append(text('div',String(i+1),'rank'));const description=text('div','');description.append(text('strong',r.station_name),text('div',r.distance_km.toFixed(3)+' km · '+fuelLabel+' · '+r.temporal_class.toUpperCase(),'detail'),text('div','Source change '+p.source_changed_at,'detail'));const price=text('div',r.price_exact,'price');price.append(text('small','AUD / L · '+p.cache_label));line.append(description,price);box.append(line)})}async function load(){if(busy)return;try{const res=await fetch('/api/fuel_prices_atlas/development',{cache:'no-store'});const data=await res.json();const d=data.diagnostics;const context=resolvePresentationContext(document.querySelector('home-assistant')?.hass,data.presentation);const display=makePresentation(data,context);fuelLabel=data.fuel_presentation?.selected_label||'Unidentified fuel';const radius=formatRadius(data.settings.radius_km,context);$('fuel-title').textContent=fuelLabel;$('fuel-count-label').textContent=fuelLabel+' stations within '+radius;$('radius-summary').textContent='Strict '+radius+' straight-line radius';document.documentElement.lang=context.locale;const notice=$('notice');notice.replaceChildren();notice.className='notice'+(d.current_as_of_cache_state==='expired'?' expired':'');notice.append(text('strong',d.mode==='historical'?'HISTORICAL DEMONSTRATION · '+display.as_of:'CURRENT-AS-OF · '+d.outcome.replaceAll('_',' ').toUpperCase()));notice.append(text('div','DELAYED source prices. '+availabilityNotice()+' Acquisition cache now: '+d.current_as_of_cache_state+'.'));if(d.mode==='historical')notice.append(text('div','Displayed historical as-of is fixed. Acquisition age is never reset by loading, restart or replay.'));$('eligible').textContent=d.eligible_in_radius;$('canonical').textContent=d.canonical_prices;$('rejected').textContent=d.priced_rejected??'—';$('current').textContent=d.current_as_of_cache_state;stations('nearest',data.nearest,d,display.nearest);stations('cheapest',data.cheapest,d,display.cheapest);$('provenance').textContent='Provider: servo_saver_vic · Temporal class: DELAYED · Acquired: '+display.acquired_at+' · Cache policy: fresh ≤ '+(d.fresh_seconds??'—')+' s; expired > '+(d.expire_seconds??'—')+' s. Display time zone: '+display.time_zone+'. Physical jurisdiction unknown; provider service scope VIC. Completeness is unverified. No live retrieval.';$('diagnostics').textContent=JSON.stringify({display_time_zone:context.time_zone,display_locale:context.locale,local_times:localizeDiagnosticTimes({diagnostics:d,entities:data.entities},context),original_provenance_values:{diagnostics:d,entities:data.entities}},null,2);if(!editing){$('mode').value=data.settings.mode;$('fresh').value=data.settings.fresh_seconds;$('expire').value=data.settings.expire_seconds;$('location').value=data.settings.latitude===-28.686?'bangalow':'torquay'}}catch(e){$('message').textContent='Local HA state is unavailable.'}}$('controls').addEventListener('input',()=>editing=true);$('controls').onsubmit=async e=>{e.preventDefault();busy=true;$('message').textContent='Applying local settings…';const point=$('location').value==='bangalow'?[-28.686,153.520]:[-38.32405165395786,144.31739364327652];try{const res=await fetch('/api/fuel_prices_atlas/development/configure',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode:$('mode').value,fresh_seconds:Number($('fresh').value),expire_seconds:Number($('expire').value),latitude:point[0],longitude:point[1],radius_km:30})});$('message').textContent=res.ok?'Applied.':'Settings rejected.';if(res.ok)editing=false}catch(e){$('message').textContent='Local configuration failed.'}finally{busy=false;await load()}};load();setInterval(load,2000);</script></body></html>'''
