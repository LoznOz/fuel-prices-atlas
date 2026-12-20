"""Authenticated POST search; no URL coordinates, WS debug payloads or action traces."""
from pathlib import Path
from .const import DOMAIN
from .frontend_datetime import script
import json
from functools import partial
from aiohttp import web
from homeassistant.components import frontend
from homeassistant.components.http import HomeAssistantView
from .fuelcheck_consumer import DATA
from .status_projection import async_status
from .settings_backup_view import SettingsBackup

MANIFEST=Path(__file__).with_name('manifest.json')
PANEL_ASSET_VERSION='v0.2.0b6.dev5'
PANEL_REGISTERED = '_fpa_atlas_panel_registered'
PANEL_ASSETS_REGISTERED = '_fpa_atlas_panel_assets_registered'
PANEL_PATH = 'fuel-prices-atlas'
PANEL_OPTION = 'interface_enabled'
BACKUP_PANEL_PATH = 'fpa-settings-backup'
BACKUP_PANEL_REGISTERED = '_fpa_settings_backup_panel_registered'

def installed_version():
    """Public installed build metadata only; unavailable values stay absent."""
    try:
        manifest=json.loads(MANIFEST.read_text(encoding='utf-8'))
        version=manifest.get('version') if type(manifest) is dict else None
        if type(version) is str and version and version==version.strip() and version.isprintable():return version
    except (OSError,ValueError):pass
    return None

class Search(HomeAssistantView):
    url=f'/api/{DOMAIN}/fuelcheck_review';name=f'{DOMAIN}:fuelcheck_review';requires_auth=True
    async def post(self,request):
        user=request.get('hass_user')
        if user is None or not user.is_active:raise web.HTTPUnauthorized()
        if request.headers.get('Origin') not in (None,str(request.url.origin())):raise web.HTTPForbidden()
        if request.content_type!='application/json' or request.content_length is None or request.content_length>4096:
            raise web.HTTPBadRequest()
        cache=request.app['hass'].data.get(DATA)
        if cache is None:return web.json_response({'error':'offline_source_unavailable'},status=503)
        try:
            # Duplicate request members must not silently replace the selected context.
            def unique(items):
                result={}
                for key,value in items:
                    if key in result:raise ValueError()
                    result[key]=value
                return result
            message=json.loads(await request.text(),object_pairs_hook=unique)
            if type(message) is not dict or set(message)!={'operation','payload'}:raise ValueError()
            payload=message['payload']
            if type(payload) is not dict:raise ValueError()
            stable_generation=(cache.compact_generation(user.id)
                if message['operation'] in ('catalog','lookup','query','status') and hasattr(cache,'compact_generation') else None)
            if message['operation']=='status' and stable_generation is not None:
                from .status_projection import signature as status_signature
                stable_generation=(stable_generation,status_signature(cache))
            if message['operation']=='catalog':
                if payload:raise ValueError()
                value=await request.app['hass'].async_add_executor_job(cache.catalog_private,user.id) if hasattr(cache,'catalog_private') else await request.app['hass'].async_add_executor_job(cache.catalog)
                value=dict(value)
                value.pop('integration_version',None)
                version=await request.app['hass'].async_add_executor_job(installed_version)
                if version is not None:value['integration_version']=version
                from .managed_profiles import ACCOUNT_FOR_SERVICE
                value['provider_entries']=[{'provider':ACCOUNT_FOR_SERVICE.get(e.data.get('service')),'entry_id':e.entry_id}
                    for e in request.app['hass'].config_entries.async_entries(DOMAIN) if e.data.get('kind')=='provider' and e.data.get('service') in ACCOUNT_FOR_SERVICE]
                from .provider_onboarding import catalog as onboarding_catalog
                from .data import runtime
                try:
                    value['provider_setup']=await request.app['hass'].async_add_executor_job(
                        onboarding_catalog, runtime(request.app['hass']).definitions)
                except (OSError, ValueError, KeyError, TypeError):
                    # Optional guidance cannot interrupt cached searches or turn
                    # unknown setup metadata into selectable providers.
                    value['provider_setup']=[]
                    value['provider_setup_unavailable']=True
                from .home_compatibility import legacy_point
                owner=getattr(cache,'owner',None)
                legacy=legacy_point(request.app['hass'],owner) if owner else None
                value['legacy_home_preset']='saved:'+legacy[0] if legacy else None
            elif message['operation']=='status':
                if payload:raise ValueError()
                from datetime import UTC,datetime
                if not hasattr(cache,'domain_status'):raise ValueError()
                value={'domains':await async_status(request.app['hass'],cache,user.id,include_counts=True)}
            elif message['operation']=='api_usage':
                if not user.is_admin:raise web.HTTPForbidden()
                if set(payload)!={'time_zone'} or type(payload['time_zone']) is not str or len(payload['time_zone'])>128:raise ValueError()
                from .api_usage import history
                value=await request.app['hass'].async_add_executor_job(partial(history,request.app['hass'],zone=payload['time_zone']))
            elif message['operation']=='support':
                if not user.is_admin:raise web.HTTPForbidden()
                if set(payload)!={'profile'} or type(payload['profile']) is not bool:raise ValueError()
                from .support import snapshot
                value=await snapshot(request.app['hass'],user.id,profile=payload['profile'])
            elif message['operation'] in ('issues','issue_action'):
                from .operational_issues import manager
                issues=manager(request.app['hass'])
                if message['operation']=='issues':
                    if payload:raise ValueError()
                    await issues.load()
                    value=issues.public()
                else:
                    if not user.is_admin:raise web.HTTPForbidden()
                    value=await issues.action(payload)
            elif message['operation']=='recovery_authorise':
                if not user.is_admin:raise web.HTTPForbidden()
                if not {'provider'}<=set(payload) or set(payload)-{'provider','validation_reviewed','authentication_reviewed','processing_reviewed'} or payload['provider'] not in ('NSW','QLD','VIC','WA','NT'):raise ValueError()
                if 'validation_reviewed' in payload and payload['validation_reviewed'] is not True:raise ValueError()
                if 'authentication_reviewed' in payload and payload['authentication_reviewed'] is not True:raise ValueError()
                if 'processing_reviewed' in payload and payload['processing_reviewed'] is not True:raise ValueError()
                from .routine_policy import KEY as ROUTINE
                host=request.app['hass'].data.get(ROUTINE)
                if host is None:raise ValueError()
                value=await host.authorise_recovery(payload['provider'],validation_reviewed=payload.get('validation_reviewed',False),authentication_reviewed=payload.get('authentication_reviewed',False),processing_reviewed=payload.get('processing_reviewed',False))
            elif message['operation']=='entity_mapping':
                if not user.is_admin:raise web.HTTPForbidden()
                if payload:raise ValueError()
                from .entity_naming import mapping
                value={'entries':await mapping(request.app['hass'])}
            elif message['operation'] in ('monitors','monitor_history'):
                if payload and not (message['operation']=='monitors' and payload=={'locations_only':True} and payload['locations_only'] is True):raise ValueError()
                from .monitoring import KEY as MONITORS
                coordinator=request.app['hass'].data.get(MONITORS)
                if coordinator is None:raise ValueError()
                generation=coordinator.public_generation(user.id)
                value=(coordinator.public_locations(user.id) if payload.get('locations_only') is True else
                       await coordinator.public_snapshot(user.id,include_history=message['operation']=='monitor_history'))
            elif message['operation'] in ('identity_options','identity_review','identity_rollback','identity_retire'):
                if not user.is_admin:raise web.HTTPForbidden()
                from .monitoring import KEY as MONITORS
                coordinator=request.app['hass'].data.get(MONITORS)
                if coordinator is None:raise ValueError()
                value=await coordinator.identity_action(message['operation'],payload)
            elif message['operation'] in ('monitor_save','monitor_delete','favourite_save','favourite_delete','statistics_save'):
                if not user.is_admin:raise web.HTTPForbidden()
                from .monitoring import KEY as MONITORS, FavouriteSaveRejected
                coordinator=request.app['hass'].data.get(MONITORS)
                if coordinator is None:raise ValueError()
                try:
                    await coordinator.mutate(message['operation'],payload)
                except FavouriteSaveRejected as error:
                    return web.json_response({'error':str(error)},status=400,headers={'Cache-Control':'no-store'})
                generation=coordinator.public_generation(user.id)
                value=await coordinator.public_snapshot(user.id,include_history=message['operation']=='monitor_history')
            elif message['operation']=='statistics_preview':
                from .monitoring import KEY as MONITORS
                coordinator=request.app['hass'].data.get(MONITORS)
                if coordinator is None:raise ValueError()
                value=await request.app['hass'].async_add_executor_job(coordinator.preview_statistics,payload,user.id)
            elif message['operation']=='lookup':
                if set(payload)!={'text'}:raise ValueError()
                value=await request.app['hass'].async_add_executor_job(cache.lookup_private,payload['text'],user.id) if hasattr(cache,'lookup_private') else await request.app['hass'].async_add_executor_job(cache.lookup,payload['text'])
            elif message['operation']=='query':
                query=partial(cache.query,payload,viewer_id=user.id) if hasattr(cache,'source_licences') else partial(cache.query,payload)
                value=await request.app['hass'].async_add_executor_job(query)
            else:raise ValueError()
        except (ValueError,TypeError,KeyError,RecursionError) as error:
            if str(error) in ('identity_episode_requires_new_favourite','identity_location_confirmation_required','identity_review_changed','identity_retirement_plan_changed','status_inputs_changed'):
                return web.json_response({'error':str(error)},status=409,headers={'Cache-Control':'no-store'})
            return web.json_response({'error':'invalid_search'},status=400)
        if stable_generation is not None:
            hass=request.app['hass']
            try:text=await hass.async_add_executor_job(json.dumps,value)
            except (ValueError,TypeError,KeyError,RecursionError):return web.json_response({'error':'invalid_search'},status=400)
            if not user.is_active or hass.data.get(DATA) is not cache:
                return web.json_response({'error':'search_inputs_changed'},status=409,headers={'Cache-Control':'no-store'})
            current_generation=cache.compact_generation(user.id)
            if message['operation']=='status':current_generation=(current_generation,status_signature(cache))
            if current_generation!=stable_generation:
                return web.json_response({'error':'search_inputs_changed'},status=409,headers={'Cache-Control':'no-store'})
            return web.Response(text=text,content_type='application/json',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
        if message['operation'] in ('monitors','monitor_history','monitor_save','monitor_delete','favourite_save','favourite_delete','statistics_save'):
            text=await request.app['hass'].async_add_executor_job(json.dumps,value)
            if coordinator._closed or coordinator.public_generation(user.id)!=generation:
                return web.json_response({'error':'search_inputs_changed'},status=409,headers={'Cache-Control':'no-store'})
            return web.Response(text=text,content_type='application/json',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
        return web.json_response(value,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

class Script(HomeAssistantView):
    url='/fuel-prices-atlas.js';name=f'{DOMAIN}:fuelcheck_review_script';requires_auth=False
    async def get(self,request):
        # Public code only. No data, paths, search context or secret is embedded.
        text=await request.app['hass'].async_add_executor_job(script,'fuelcheck_panel.js')
        return web.Response(text=text,
                            content_type='application/javascript',headers={'Cache-Control':'no-store',
                            'X-Content-Type-Options':'nosniff'})

class Icon(HomeAssistantView):
    url='/fuel-prices-atlas-icon.png';name=f'{DOMAIN}:fuelcheck_review_icon';requires_auth=False
    async def get(self,request):
        data=await request.app['hass'].async_add_executor_job((Path(__file__).parent/'brand/icon@2x.png').read_bytes)
        return web.Response(body=data,content_type='image/png',headers={'X-Content-Type-Options':'nosniff','Cache-Control':'no-store'})

def panel_enabled(hass):
    """One owner option controls navigation; never acquisition or HTTP authority."""
    owners = [entry for entry in hass.config_entries.async_entries(DOMAIN)
              if entry.data.get('kind') == 'owner']
    return (not owners or len(owners) == 1
            and owners[0].options.get(PANEL_OPTION, True) is True)


def register_panel(hass):
    """Register shared routes independently of the optional panel navigation."""
    if hasattr(hass,'http') and not hass.data.get(PANEL_ASSETS_REGISTERED):
        hass.http.register_view(Script())
        hass.http.register_view(Search())
        hass.http.register_view(Icon())
        hass.data[PANEL_ASSETS_REGISTERED] = True
    owners = [entry for entry in hass.config_entries.async_entries(DOMAIN)
              if entry.data.get('kind') == 'owner']
    if len(owners) != 1:
        remove_backup_panel(hass)
    elif not hass.data.get(BACKUP_PANEL_REGISTERED):
        frontend.async_register_built_in_panel(
            hass, 'custom', frontend_url_path=BACKUP_PANEL_PATH, require_admin=True,
            config={'_panel_custom': {'name': BACKUP_PANEL_PATH, 'embed_iframe': False,
                                      'trust_external': False,
                                      'module_url': '/fuel-prices-atlas.js?v='+PANEL_ASSET_VERSION}},
        )
        hass.data[BACKUP_PANEL_REGISTERED] = True
    if not panel_enabled(hass):
        remove_panel(hass)
        return
    if hass.data.get(PANEL_REGISTERED):
        return
    frontend.async_register_built_in_panel(hass,'custom',sidebar_title='Fuel Prices Atlas',
        sidebar_icon='mdi:gas-station',frontend_url_path=PANEL_PATH,
        config={'_panel_custom':{'name':PANEL_PATH,'embed_iframe':False,'trust_external':False,
                                'module_url':'/fuel-prices-atlas.js?v='+PANEL_ASSET_VERSION}})
    hass.data[PANEL_REGISTERED] = True


def remove_panel(hass):
    """Remove navigation while leaving Core-lifetime HTTP routes registered."""
    if hass.data.pop(PANEL_REGISTERED, False):
        frontend.async_remove_panel(hass, PANEL_PATH, warn_if_unknown=False)


def remove_backup_panel(hass):
    if hass.data.pop(BACKUP_PANEL_REGISTERED, False):
        frontend.async_remove_panel(hass, BACKUP_PANEL_PATH, warn_if_unknown=False)


def register(hass):
    register_panel(hass)
    if hasattr(hass, 'http'):
        hass.http.register_view(SettingsBackup())
        from .request_safety_view import RequestSafety
        hass.http.register_view(RequestSafety())
