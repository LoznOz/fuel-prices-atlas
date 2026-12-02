"""Native options updates with a non-secret, durable acknowledgement receipt.

HA batches its Config Entry writes and exposes no public flush API. This small
private HA Store holds only the bound review, never credentials or other options.
Read-back detects Store write errors (which HA logs instead of raising).
"""
import asyncio
from types import SimpleNamespace
from homeassistant.helpers.storage import Store
from homeassistant.helpers import issue_registry as ir
from .const import DOMAIN
from . import provider_compliance as compliance
from .managed_profiles import ACCOUNT_FOR_SERVICE
from .startup import report_options

LOCK='_fpa_provider_options_lock'

def receipt_store(hass,entry):
    return Store(hass,1,f'{DOMAIN}.provider_review_{entry.entry_id}',private=True,atomic_writes=True)

async def write_receipt(hass,entry,value):
    await receipt_store(hass,entry).async_save(value)
    # A new Store avoids the writer's pending-data buffer; the HA storage manager
    # invalidates its disk cache before writing, including on failed writes.
    if await receipt_store(hass,entry).async_load()!=value:
        raise ValueError('provider_review_not_persisted')

def policy_for_entry(entry):
    p=ACCOUNT_FOR_SERVICE.get(entry.data.get('service'))
    return compliance.binding(p) if p in compliance.REGISTRY['bindings'] else None

async def async_restore_reviews(hass,entries):
    """Recover an acknowledged review if HA stopped before its batched save.

    Existing stop/owner holds take precedence; bindings are validated before
    options are touched. Old releases' options need no receipt or migration.
    """
    for entry in entries:
        pid=policy_for_entry(entry)
        if pid is None:continue
        try:
            value=await receipt_store(hass,entry).async_load()
            if value is None:continue
            restored=compliance.review_for_entry(SimpleNamespace(data=entry.data,
                options={compliance.REVIEW_OPTION:value}),pid)
            if not restored:raise ValueError('provider_review_receipt_invalid')
            saved=compliance.review_for_entry(entry,pid)
            if saved and (saved.get('authorisation') in ('terminated','revoked')
                or saved.get('owner_user_id')!=restored.get('owner_user_id')):continue
            hass.config_entries.async_update_entry(entry,options={**entry.options,compliance.REVIEW_OPTION:value})
        except Exception as error:
            report_options(hass,ACCOUNT_FOR_SERVICE[entry.data['service']],'review_restore_receipt',error)
            raise

async def async_save_review(hass,entry,review):
    """Do not report success until durable save and runtime application agree."""
    from .local_installation import KEY
    async with hass.data.setdefault(LOCK,asyncio.Lock()):
        installation=hass.data[KEY]
        p=installation.provider(entry.data['service']);pid=compliance.binding(p)
        before=dict(entry.options)
        try:old_receipt=await receipt_store(hass,entry).async_load()
        except Exception as error:
            report_options(hass,p,'review_read_receipt',error)
            raise
        updated=False
        operation='review_write_receipt'
        try:
            await write_receipt(hass,entry,review)
            operation='review_verify_owner_and_settings'
            if dict(entry.options)!=before or hass.data.get(KEY) is not installation:
                raise ValueError('provider_settings_changed')
            owner=await hass.auth.async_get_owner()
            if owner is None or not owner.is_active or owner.id!=review['controls']['owner_user_id']:
                raise ValueError('provider_owner_changed')
            from .provider_runtime import HOST
            host=hass.data.get(HOST)
            previous=installation.options[p].get('compliance',{})
            saved=compliance.review_for_entry(entry,pid)
            if (any(c.get('authorisation') in ('terminated','revoked') or
                c.get('owner_user_id',owner.id)!=owner.id for c in (previous,saved))
                or getattr(host,'states',{}).get(p,{}).get('status')=='invalid_auth'):
                raise ValueError('provider_use_stop_hold')
            updated=True
            operation='review_save_entry_options'
            hass.config_entries.async_update_entry(entry,options={**entry.options,compliance.REVIEW_OPTION:review})
            if entry.options.get(compliance.REVIEW_OPTION)!=review:raise ValueError('provider_review_not_saved')
            operation='review_apply_projection'
            installation.apply_review(entry)
            compliance.require(pid,installation.options[p].get('compliance'),action='metadata')
            if installation.status(p)['compliance_status']!='reviewed_private_use_conditions':
                raise ValueError('provider_review_not_applied')
            ir.async_delete_issue(hass,DOMAIN,f'provider_options_{entry.entry_id}')
        except BaseException as error:
            report_options(hass,p,operation,error)
            # Roll back options before yielding; queued HA update listeners then
            # see the restored entry. Failed receipt rollback is an explicit hold.
            try:
                if updated:
                    hass.config_entries.async_update_entry(entry,options=before)
                    installation.apply_review(entry)
            except BaseException as rollback_error:
                report_options(hass,p,'review_rollback_entry_options',rollback_error)
                ir.async_create_issue(hass,DOMAIN,f'provider_options_{entry.entry_id}',is_fixable=False,
                    severity=ir.IssueSeverity.ERROR,translation_key='provider_options')
                raise
            finally:
                try:await write_receipt(hass,entry,old_receipt)
                except BaseException as rollback_error:
                    report_options(hass,p,'review_rollback_receipt',rollback_error)
                    ir.async_create_issue(hass,DOMAIN,f'provider_options_{entry.entry_id}',is_fixable=False,
                        severity=ir.IssueSeverity.ERROR,translation_key='provider_options')
                    raise
            raise

async def async_provider_updated(hass,entry):
    """Supported Config Entry update listener; in-place, no entry reload."""
    from .local_installation import KEY
    installation=hass.data.get(KEY)
    from .routine_policy import KEY as ROUTINE
    host=hass.data.get(ROUTINE)
    pending=getattr(host,'_safety_only_updates',{}).pop(entry.entry_id,None)
    if pending is not None and dict(entry.options)==pending:
        return  # A safety-only save must not invalidate credentials or restart acquisition.
    if installation is None:return
    try:
        try:installation.apply_review(entry)
        except Exception as error:
            report_options(hass,ACCOUNT_FOR_SERVICE.get(entry.data.get('service'),'unknown'),'review_update_projection',error)
            raise
        from .routine_policy import KEY as ROUTINE
        if ROUTINE in hass.data:await hass.data[ROUTINE].updated(entry)
    except Exception:
        ir.async_create_issue(hass,DOMAIN,f'provider_options_{entry.entry_id}',is_fixable=False,
            severity=ir.IssueSeverity.ERROR,translation_key='provider_options')
