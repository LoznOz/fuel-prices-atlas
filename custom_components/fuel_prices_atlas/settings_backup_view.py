"""Authenticated export and restore planning for portable FPA settings."""
from aiohttp import web
from homeassistant.components.http import HomeAssistantView

from .const import DOMAIN
from . import settings_backup, settings_restore
from .monitoring import KEY as MONITORS

HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}



class SettingsBackup(HomeAssistantView):
    url = f"/api/{DOMAIN}/settings_backup"
    name = f"{DOMAIN}:settings_backup"
    requires_auth = True

    async def post(self, request):
        user = request.get("hass_user")
        if user is None or not user.is_active:
            raise web.HTTPUnauthorized()
        if not user.is_admin or request.headers.get("Origin") not in (None, str(request.url.origin())):
            raise web.HTTPForbidden()
        if (request.content_type != "application/json" or request.content_length is None
                or request.content_length > 8 * settings_backup.MAX_BYTES):
            raise web.HTTPBadRequest()
        hass = request.app["hass"]
        try:
            body = await request.json()
            if type(body) is not dict:
                raise settings_backup.BackupError("invalid_backup_request")
            operation = body.get("operation")
            if (operation == "export" and set(body) != {"operation", "browser"}
                    or operation == "preview" and set(body) != {"operation", "browser", "yaml"}
                    or operation == "apply" and set(body) != {"operation", "browser", "yaml", "fingerprint"}
                    or operation not in ("export", "preview", "apply")):
                raise settings_backup.BackupError("invalid_backup_request")
            coordinator = hass.data.get(MONITORS)
            if coordinator is None:
                raise settings_backup.BackupError("settings_unavailable")
            async with coordinator.lock:
                current = settings_restore.snapshot(hass, coordinator, body["browser"])
                if operation == "export":
                    text = await hass.async_add_executor_job(settings_backup.dumps, current)
                    return web.json_response({"yaml": text}, headers=HEADERS)
                incoming = await hass.async_add_executor_job(settings_backup.loads, body["yaml"])
                desired, preview = settings_restore.preview(hass, current, incoming)
                if operation == "apply":
                    if not preview["can_apply"] or body["fingerprint"] != preview["fingerprint"]:
                        raise settings_backup.BackupError("restore_preview_changed")
                    await settings_restore.apply(hass, coordinator, current, desired)
                    return web.json_response({"browser": desired["browser"]}, headers=HEADERS)
                return web.json_response(preview, headers=HEADERS)
        except (TypeError, ValueError, OverflowError, RecursionError) as error:
            code = str(error) if isinstance(error, settings_backup.BackupError) else "invalid_settings_values"
            return web.json_response({"error": code}, status=400, headers=HEADERS)

