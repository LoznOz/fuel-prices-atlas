"""Bounded startup diagnostics: categories and code frames, never input values."""
import logging
from datetime import UTC,datetime
from pathlib import PurePath
from time import perf_counter
from .startup_observer import phase, run_executor, safe

from .const import DOMAIN
from .provider_compliance import InvalidComplianceReview

LOGGER = logging.getLogger(__name__)
STATE = '_fpa_startup_stage'
TIMINGS = '_fpa_measured_timings'
WORKER_TIMINGS = '_fpa_startup_executor_seconds'
OPTION_FAILURES = '_fpa_provider_configuration_failures'
_CATEGORIES = {'ValueError','TypeError','KeyError','OSError','PermissionError','FileNotFoundError',
    'FileExistsError','ImportError','ModuleNotFoundError','RuntimeError','StorageError',
    'SchemaError','ValidationFailure','ConfigEntryError','ConfigEntryNotReady','ConfigEntryAuthFailed',
    'BlockingIOError','JSONDecodeError','ComplianceError','CancelledError'}
_REASONS = {'private_posix_directory_permissions','private_posix_unsafe_ancestor',
    'private_posix_acl_rejected','private_posix_git_rejected','private_posix_path_changed',
    'private_posix_path_type','private_posix_capability_missing','private_posix_nofollow_support_missing',
    'private_posix_descriptor_support_missing','private_posix_setuid_rejected','private_posix_absolute_path_required',
    'private_posix_file_permissions','private_posix_uid_changed','private_posix_requires_linux',
    'private_destination_rejected','installation_identity_missing','installation_identity_invalid',
    'existing_provider_requires_original_storage_configuration','original_provider_store_missing',
    'original_budget_evidence_missing','original_grant_evidence_missing','unknown_installation_artifacts',
    'local_and_legacy_configuration_cannot_mix','local_provider_configuration_invalid',
    'original_grant_cannot_change','incomplete_grant_initialization','explicit_original_grant_required',
    'routine_compliance_receipt_conflict','compliance_receipt_integrity','private_store_busy',
    'original_routine_origin_missing','routine_identity_conflict','routine_authorization_cannot_expand',
    'routine_original_accounting_changed','routine_chain_gap','routine_chain_integrity','routine_clock_conflict',
    'provider_review_not_persisted','provider_review_receipt_invalid','provider_settings_changed',
    'provider_owner_changed','provider_use_stop_hold','provider_review_not_saved','provider_review_not_applied',
    'provider_runtime_unavailable','uncertain_dispatch_requires_review','qld_pre_handoff_evidence_changed',
    'routine_handoff_conflict','routine_response_conflict','invalid_compliance_review'}


def plain_configuration(value):
    """Strip HA YAML annotations while retaining the underlying value types."""
    if isinstance(value, dict):
        return {plain_configuration(key): plain_configuration(item) for key, item in value.items()}
    if isinstance(value, str):
        return str(value)
    return value

def mark(hass, stage):
    safe(hass.data.__setitem__,STATE,stage)

def _causes(error):
    chain=[]; seen=set()
    while error is not None and id(error) not in seen and len(chain)<6:
        seen.add(id(error)); category=type(error).__name__
        if category not in _CATEGORIES:category='UnexpectedException'
        reason=error.args[0] if len(error.args)==1 and type(error.args[0]) is str else None
        if reason not in _REASONS:reason='details_redacted'
        frames=[]; tb=error.__traceback__
        while tb is not None:
            code=tb.tb_frame.f_code; path=PurePath(code.co_filename)
            if DOMAIN in path.parts:
                frames.append(f'{path.name}:{tb.tb_lineno}:{code.co_name}')
            tb=tb.tb_next
        cause = {'category': category, 'reason': reason, 'frames': frames[-12:]}
        if type(error) is InvalidComplianceReview:
            cause.update(category='ComplianceError', review_shape=error.shape)
        chain.append(cause)
        error=error.__cause__ or (None if error.__suppress_context__ else error.__context__)
    return chain

def report(hass, stage, error):
    """Causal code-frame chain, with no exception text, locals or absolute paths."""
    chain=_causes(error)
    safe(LOGGER.error,'FPA startup failed stage=%s causes=%s; saved entries and accounting retained',stage,chain)
    mark(hass, 'failed:'+stage)
    return next((c['reason'] for c in chain if c['reason']!='details_redacted'),
        chain[0]['category'] if chain else 'UnexpectedException')

def report_options(hass,provider,operation,error):
    """Record only the latest failure per provider and fixed operation."""
    causes=_causes(error)
    hass.data.setdefault(OPTION_FAILURES,{})[provider,operation]={
        'provider':provider,'operation':operation,'causes':causes,'at_utc':datetime.now(UTC).isoformat()}
    safe(LOGGER.error,'FPA provider configuration failed provider=%s operation=%s causes=%s',provider,operation,causes)

async def elapsed(hass,operation,awaitable):
    started=perf_counter()
    with phase(hass,operation):
        try:return await awaitable
        finally:safe(lambda:hass.data.setdefault(TIMINGS,{}).__setitem__(operation,perf_counter()-started))

async def executor(hass,operation,fn,*args):
    worker_seconds=None
    def work():
        nonlocal worker_seconds
        started=perf_counter()
        try:return fn(*args)
        finally:worker_seconds=perf_counter()-started
    try:return await elapsed(hass,operation,run_executor(hass,operation,work))
    finally:safe(lambda:hass.data.setdefault(WORKER_TIMINGS,{}).__setitem__(operation,worker_seconds))

def startup_timings(hass):
    return {'elapsed_seconds':dict(hass.data.get(TIMINGS,{})),
            'executor_worker_seconds':dict(hass.data.get(WORKER_TIMINGS,{})),
            'event_loop_lag_measured':False}

async def async_ready(hass):
    """Use HA's normal component setup before offering or finishing a user flow.

    Read the actual HA YAML through HA's async API, preserving explicit legacy
    configuration and finite grants. Never bootstrap with a fabricated empty
    dictionary that could replace an existing private-store configuration.
    """
    from homeassistant.config import async_hass_config_yaml
    from homeassistant.setup import async_setup_component

    if DOMAIN in hass.config.components:return True
    try:
        config=await async_hass_config_yaml(hass)
        return await async_setup_component(hass,DOMAIN,config)
    except Exception as error:
        report(hass,'flow_component_setup',error)
        return False
