"""Admin-only request-limit settings, using existing native configuration entries."""
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from .const import DOMAIN
from . import request_safety as safety
from .routine_policy import KEY
from .settings_backup_view import HEADERS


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
