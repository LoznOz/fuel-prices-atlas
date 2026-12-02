"""Authenticated POST search; no URL coordinates, WS debug payloads or action traces."""
from pathlib import Path
from .const import DOMAIN
from .frontend_datetime import script
import json
from aiohttp import web
from homeassistant.components import frontend
from homeassistant.components.http import HomeAssistantView
from .nsw_consumer import DATA

class Search(HomeAssistantView):
    url=f'/api/{DOMAIN}/nsw_review';name=f'{DOMAIN}:nsw_review';requires_auth=True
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
            if message['operation']=='catalog':
                if payload:raise ValueError()
                value=cache.catalog()
            elif message['operation']=='lookup':
                if set(payload)!={'text'}:raise ValueError()
                value=cache.lookup(payload['text'])
            elif message['operation']=='query':value=await request.app['hass'].async_add_executor_job(cache.query,payload)
            else:raise ValueError()
        except (ValueError,TypeError,KeyError,RecursionError):
            return web.json_response({'error':'invalid_search'},status=400)
        return web.json_response(value,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

class Script(HomeAssistantView):
    url='/fuel-prices-atlas-nsw-review.js';name=f'{DOMAIN}:nsw_review_script';requires_auth=False
    async def get(self,request):
        # Public code only. No data, paths, search context or secret is embedded.
        text=await request.app['hass'].async_add_executor_job(script,'nsw_panel.js')
        return web.Response(text=text,
                            content_type='application/javascript',headers={'Cache-Control':'no-store',
                            'X-Content-Type-Options':'nosniff'})

class Icon(HomeAssistantView):
    url='/fuel-prices-atlas-nsw-review-icon.png';name=f'{DOMAIN}:nsw_review_icon';requires_auth=False
    async def get(self,request):
        data=await request.app['hass'].async_add_executor_job((Path(__file__).parent/'brand/icon@2x.png').read_bytes)
        return web.Response(body=data,content_type='image/png',headers={'X-Content-Type-Options':'nosniff'})

def register(hass):
    if hasattr(hass,'http'):
        hass.http.register_view(Script())
        hass.http.register_view(Search())
        hass.http.register_view(Icon())
    frontend.async_register_built_in_panel(hass,'custom',sidebar_title='FPA NSW review',
        sidebar_icon='mdi:gas-station',frontend_url_path='fuel-prices-atlas-nsw-review',
        config={'_panel_custom':{'name':'fuel-prices-atlas-nsw-review','embed_iframe':False,'trust_external':False,
                                'module_url':'/fuel-prices-atlas-nsw-review.js'}})
