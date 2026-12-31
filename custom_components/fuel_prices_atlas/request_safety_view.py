"""Admin-only request-limit settings, using existing native configuration entries."""
import asyncio
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from .const import DOMAIN
from . import request_safety as safety
from .routine_policy import KEY
from .settings_backup_view import HEADERS


def remember_storage_review(host,provider,store,result):
    """Keep only the last non-secret marker observation for this loaded store."""
    from datetime import UTC,datetime
    if (type(result) is not dict or type(result.get('legacy_retirement_marker')) is not bool
            or type(result.get('recurring_body_marker')) is not bool):return
    reviews=getattr(host,'_storage_marker_reviews',None)
    if reviews is None:reviews={};host._storage_marker_reviews=reviews
    reviews[provider]=(store,{'reviewed_at':datetime.now(UTC).isoformat(),
        'legacy_retirement_marker':result['legacy_retirement_marker'],
        'recurring_body_marker':result['recurring_body_marker']})


class RequestSafety(HomeAssistantView):
    url=f'/api/{DOMAIN}/request_safety'
    name=f'{DOMAIN}:request_safety'
    requires_auth=True

    async def post(self,request):
        user=request.get('hass_user')
        if user is None or not user.is_active:raise web.HTTPUnauthorized()
        if not user.is_admin or request.headers.get('Origin') not in (None,str(request.url.origin())):
            raise web.HTTPForbidden()
        if request.content_type!='application/json' or request.content_length is None or request.content_length>4096:
            raise web.HTTPBadRequest()
        hass=request.app['hass'];host=hass.data.get(KEY)
        if host is None:return web.json_response({'providers':[]},headers=HEADERS)
        try:
            body=await request.json()
            if type(body) is not dict:raise ValueError('invalid_request_safety')
            if body=={'operation':'read'}:
                result=await hass.async_add_executor_job(host.request_safety_snapshot)
            elif body=={'operation':'storage_statistics'}:
                from .storage_statistics import measure
                from .storage_inventory import Inventory
                async with host.lock:
                    if hass.data.get(KEY) is not host or not host.running:raise ValueError('storage_statistics_unavailable')
                    result=await host.drained_io(measure,dict(host.stores))
                    if hass.data.get(KEY) is not host or not host.running or not user.is_active or not user.is_admin:
                        raise ValueError('storage_statistics_unavailable')
                    reviews=getattr(host,'_storage_marker_reviews',{})
                    for row in result['providers']:
                        saved=reviews.get(row['provider']);store=host.stores.get(row['provider'])
                        if saved and store is not None and saved[0] is store:row['last_marker_review']=dict(saved[1])
                # The inventory owns its own pinned descriptors, so no HA host
                # lock is held across its incremental read-only scan.
                if getattr(host,'_storage_inventory_active',False):
                    raise ValueError('storage_statistics_busy')
                inventory=Inventory(hass.config.path('.storage'))
                host._storage_inventory_active=True
                try:
                    while not await host.drained_io(inventory.step):
                        if hass.data.get(KEY) is not host or not host.running or not user.is_active or not user.is_admin:
                            raise ValueError('storage_statistics_unavailable')
                        await asyncio.sleep(0)
                    if hass.data.get(KEY) is not host or not host.running or not user.is_active or not user.is_admin:
                        raise ValueError('storage_statistics_unavailable')
                    result['inventory']=inventory.result()
                    try:
                        from .storage_sensor import publish
                        publish(hass, result['inventory'])
                    except Exception:
                        # A diagnostic sensor must not prevent the measured
                        # result being returned to the administrator.
                        import logging
                        logging.getLogger(__name__).warning('FPA storage sensor update unavailable')
                finally:
                    try:
                        await host.drained_io(inventory.close)
                    finally:
                        host._storage_inventory_active=False
                return web.json_response({'storage_statistics':result},headers=HEADERS)
            elif body=={'operation':'storage_inventory'}:
                async with host.lock:
                    providers=sorted(provider for provider,store in host.stores.items()
                                     if callable(getattr(store,'checkpoint_activation_preview',None)))
                return web.json_response({'providers':[{'provider':provider} for provider in providers]},headers=HEADERS)
            elif set(body)=={'operation','provider'} and body['operation']=='storage_preview':
                # An admin-only, read-only preview. It neither creates a journal
                # nor authorises checkpoint activation or legacy retirement.
                provider=body['provider']
                async with host.lock:
                    store=host.stores.get(provider) if type(provider) is str else None
                    preview=getattr(store,'checkpoint_activation_preview',None)
                    if not callable(preview):raise ValueError('storage_preview_unavailable')
                    result=await host.drained_io(preview)
                    if hass.data.get(KEY) is not host or host.stores.get(provider) is not store or not user.is_active or not user.is_admin:
                        raise ValueError('storage_preview_unavailable')
                    remember_storage_review(host,provider,store,result)
                return web.json_response({'storage_preview':result},headers=HEADERS)
            elif set(body)=={'operation','provider','review_token'} and body['operation']=='storage_activate':
                # The operator must review this provider's current preview and
                # separately authorise the live operation before invoking this.
                # Recheck under both the host and store locks. Recurring body
                # housekeeping is separate from legacy-backlog retirement.
                provider,token=body['provider'],body['review_token']
                if type(provider) is not str or type(token) is not str or len(token)!=64:
                    raise ValueError('storage_activation_invalid')
                async with host.lock:
                    store=host.stores.get(provider)
                    owner=host.owner
                    def owner_current():
                        return (host.running and owner is not None and host.owner is owner
                                and host.stores.get(provider) is store and provider not in host.refreshing
                                and user.is_active and user.is_admin)
                    preview=getattr(store,'checkpoint_activation_preview',None)
                    activate=getattr(store,'activate_checkpoint',None)
                    housekeeping=getattr(store,'authorise_body_retirement',None)
                    if (not owner_current() or not callable(preview) or not callable(activate)
                            or not callable(housekeeping)):
                        raise ValueError('storage_activation_unavailable')
                    before=await host.drained_io(preview)
                    if not owner_current():raise ValueError('storage_activation_owner_changed')
                    if (before.get('state') not in ('legacy','activation_incomplete','active') or not before.get('eligible_to_review')
                            or before.get('review_token')!=token):
                        raise ValueError('storage_activation_review_changed')
                    if before['state']!='active':
                        await host.drained_io(lambda:activate(review_token=token))
                        if not owner_current():raise ValueError('storage_activation_owner_changed')
                        before=await host.drained_io(preview)
                        if not owner_current():raise ValueError('storage_activation_owner_changed')
                    if before.get('state')!='active':
                        raise ValueError('storage_housekeeping_review_required')
                    if not before.get('routine_housekeeping_authorised'):
                        if not before.get('eligible_to_review'):
                            raise ValueError('storage_housekeeping_review_required')
                        await host.drained_io(lambda:housekeeping(review_token=before['review_token']))
                        if not owner_current():raise ValueError('storage_activation_owner_changed')
                    result=await host.drained_io(preview)
                    if not owner_current():raise ValueError('storage_activation_owner_changed')
                    remember_storage_review(host,provider,store,result)
                return web.json_response({'storage_preview':result},headers=HEADERS)
            elif set(body)=={'operation','provider','settings'} and body['operation']=='estimate':
                provider=body['provider']
                from .routine_options import accounting_summary,native_input
                from .routine_policy import OPTION,POLICIES,parse
                if provider not in POLICIES:raise ValueError('estimate_unavailable')
                current=parse(provider,host.entry(provider).options.get(OPTION))
                values=native_input(provider,body['settings'],current)
                required={'enabled','rolling_limit','resume_after_review'} | (set() if provider=='WA' else {'price_minutes','catalogue_hours'})
                if type(values) is not dict or set(values)!=required:
                    raise ValueError('estimate_invalid')
                if type(values['resume_after_review']) is not bool:raise ValueError('estimate_invalid')
                proposed=parse(provider,{**current,**{k:v for k,v in values.items() if k!='resume_after_review'}})
                store=host.stores.get(provider)
                if store is not None and proposed['rolling_limit']>store.ceiling:raise ValueError('immutable_limit_exceeded')
                return web.json_response({'estimate':accounting_summary(provider,proposed,proposed=True)},headers=HEADERS)
            elif set(body)=={'operation','provider','settings'} and body['operation']=='save':
                provider=body['provider']
                if provider not in host.stores:raise ValueError('provider_not_configured')
                value=safety.parse(provider,body['settings'])
                if value['limit']>host.stores[provider].ceiling:raise ValueError('immutable_limit_exceeded')
                async with host.lock:
                    entry=host.entry(provider)
                    # This operation never modifies grants, schedule, enablement or counts.
                    pending=getattr(host,'_safety_only_updates',{})
                    pending[entry.entry_id]={**entry.options,safety.OPTION:value}
                    host._safety_only_updates=pending
                    hass.config_entries.async_update_entry(entry,options=pending[entry.entry_id])
                result=await hass.async_add_executor_job(host.request_safety_snapshot)
            else:raise ValueError('invalid_request_safety')
            return web.json_response({'providers':result},headers=HEADERS)
        except (ValueError,KeyError,TypeError):
            return web.json_response({'error':'invalid_request_safety'},status=400,headers=HEADERS)
