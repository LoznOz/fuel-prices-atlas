"""HAOS composition of existing private stores/transports; no credential vault.

Config Flow saves credentials without authenticating. Only explicit YAML grants
can enable acquisition. Immutable grants and journals survive entry removal.
"""
from dataclasses import dataclass,field
from datetime import UTC,datetime
import json
from pathlib import Path
from uuid import uuid4
from .const import DOMAIN
from .data import runtime,ValidatedConnection,ValidationFailure
from .fuelcheck_connection import DEFINITION,SERVICE
from .fuelcheck_consumer import Source,FACTORY
from .provider_runtime import DEFINITIONS,SERVICES,HOST as INDEPENDENT
from .fuelcheck_runtime import HOST as FAMILY
from .fuelcheck_storage import PrivateDirectory,encode,decode,Store as FamilyStore,provider
from .provider_storage import Store,Grant
from .startup import mark,plain_configuration
from .managed_profiles import ACCOUNT_FOR_SERVICE,DEFINITIONS as MANAGED,INTERVALS
from . import managed_extensions as extra
from . import provider_compliance as compliance

KEY='_fpa_local_installation'

def stamp(value):
    if type(value) is not str:raise ValueError('explicit_UTC_period_required')
    result=datetime.fromisoformat(value)
    if result.tzinfo is None or result.utcoffset() is None:raise ValueError('explicit_UTC_period_required')
    return result.astimezone(UTC)

def validate_allowance(grant,*,operator_ceiling_supported):
    """An operator ceiling is not evidenced provider capacity or unlimited use.

    Applicable account limits remain a separate pre-activation evidence gate.
    Legacy numeric inputs retain their semantics and exact evidence encoding.
    """
    if 'allowance_basis' in grant:
        if (not operator_ceiling_supported or grant['allowance_basis']!='operator_test_ceiling'
            or grant['confirmed_remaining'] is not None):raise ValueError('invalid_allowance_basis')
    elif (type(grant['confirmed_remaining']) is not int
        or not 0<grant['limit']<=grant['confirmed_remaining']):raise ValueError('first_acquisition_grant_invalid')


def evidence_grant(original,account):
    """Read original evidence without upgrading or replacing it."""
    keys={'schema','account_reference','start','end','confirmed_remaining','limit'}
    if type(original) is not dict:raise ValueError('original_grant_evidence_invalid')
    version=original.get('schema')
    if version=='fpa.local.grant.evidence.v2':keys.add('allowance_basis')
    elif version!='fpa.local.grant.evidence.v1':raise ValueError('original_grant_evidence_invalid')
    if set(original)!=keys or original['account_reference']!=account:raise ValueError('original_grant_evidence_invalid')
    return {k:v for k,v in original.items() if k not in ('schema','account_reference')}


def configuration(options):
    options=plain_configuration(options)
    if type(options) is not dict or not set(options)<={'NSW','QLD','TAS','VIC'}:raise ValueError('local_provider_configuration_invalid')
    parsed={}
    for p in ('NSW','QLD'):
        value=options.get(p,{'enabled':False})
        if type(value) is not dict or not set(value)<={'enabled','grant','compliance'} or type(value.get('enabled')) is not bool:
            raise ValueError('explicit_acquisition_switch_required')
        grant=value.get('grant')
        if grant is not None:
            keys={'start','end','confirmed_remaining','limit'}
            if type(grant) is not dict or set(grant) not in (keys,keys|{'allowance_basis'}):raise ValueError('explicit_finite_grant_required')
            start,end=stamp(grant['start']),stamp(grant['end'])
            if (start>=end or type(grant['limit']) is not int or not 0<grant['limit']<=(2 if p=='NSW' else 4)):
                raise ValueError('first_acquisition_grant_invalid')
            validate_allowance(grant,operator_ceiling_supported=p in INTERVALS)
            if p=='QLD' and grant['limit']!=4:raise ValueError('complete_QLD_acquisition_requires_four_dispatches')
            grant={**grant,'start':start,'end':end}
        parsed[p]={'enabled':value['enabled'],'grant':grant}
        if compliance.binding(p) is not None:parsed[p]['compliance']=compliance.parse_controls(value.get('compliance'))
        elif 'compliance' in value:raise ValueError('compliance_connector_not_in_slice')
    return {**parsed,**extra.parse(options,stamp)}

class PendingProviders:
    """No transport and no timer until an immutable grant exists."""
    def __init__(self,codes=('QLD','VIC')):
        self.snapshots={};self.options={p:{} for p in codes};self.states={p:{'status':'acquisition_disabled','requires_review':False} for p in codes}
    def attach_owner(self,entry):pass
    def close(self):pass

@dataclass
class Installation:
    hass:object
    root:Path
    accounts:dict
    options:dict
    unvalidated_since:dict=field(default_factory=lambda:{p:datetime.now(UTC) for p in set(ACCOUNT_FOR_SERVICE.values())})
    provider_errors:dict=field(default_factory=dict)
    configured_compliance:dict=field(default_factory=dict)
    def apply_review(self,entry):
        """Update only this connection's compliance projections, without I/O.

        Explicit installation controls retain precedence. Never restore clients,
        grants, accounting, cached documents or acquisition switches here.
        """
        p=self.provider(entry.data['service']);pid=compliance.binding(p)
        if pid is None:return
        settings={'compliance':dict(self.configured_compliance.get(p,{}))}
        restore_reviews({p:settings},self.hass.config_entries.async_entries(DOMAIN))
        controls=settings['compliance']
        host=self.hass.data.get(INDEPENDENT)
        if host is None:raise ValueError('provider_runtime_unavailable')
        targets=[(self.options[p],'compliance')]
        if p in host.options:targets.append((host.options[p],'compliance'))
        projections=getattr(host,'compliance_options',None)
        if projections is None:raise ValueError('provider_runtime_unavailable')
        targets.append((projections,p))
        store=getattr(host,'stores',{}).get(p)
        before=[(target,key,key in target,target.get(key)) for target,key in targets]
        old_store=store.compliance_controls if store is not None else None
        try:
            for target,key in targets:target[key]=dict(controls)
            if store is not None:store.compliance_controls=dict(controls)
        except Exception:
            for target,key,exists,value in before:
                if exists:target[key]=value
                else:target.pop(key,None)
            if store is not None:store.compliance_controls=old_store
            raise
    def provider(self,service):
        if service not in ACCOUNT_FOR_SERVICE:raise ValidationFailure('not_authorized')
        return ACCOUNT_FOR_SERVICE[service]
    def family_enabled(self):return any(self.options[p]['enabled'] for p in ('NSW','TAS'))
    async def save_credentials(self,service,values):
        p=self.provider(service)
        fields=runtime(self.hass).definition(service).credential_fields
        if p not in self.accounts:raise ValidationFailure('not_authorized')
        if set(values)!=set(fields) or any(type(v) is not str or not 0<len(v)<=4096 or any(ord(c)<33 or ord(c)>126 for c in v) for v in values.values()):
            raise ValidationFailure('invalid_auth')
        # This is a saved local authorization identity, not a live validation.
        self.unvalidated_since[p]=datetime.now(UTC)
        return ValidatedConnection(self.accounts[p])
    def restore_connection(self,entry):
        p=self.provider(entry.data['service'])
        if p not in self.accounts or p in self.provider_errors:raise ValidationFailure('cannot_connect')
        if entry.data['account_id']!=self.accounts[p]:raise ValidationFailure('unknown_account')
        host=self.hass.data.get(FAMILY if p=='NSW' else INDEPENDENT)
        if host is not None and p!='NSW' and host.states.get(p,{}).get('requires_review') and p not in getattr(host,'stores',{}):raise ValidationFailure('cannot_connect')
        if host is not None and not isinstance(host,PendingProviders) and (p=='NSW' or p in host.stores):return host.restore_connection(entry)
        return ValidatedConnection(self.accounts[p])
    def source(self):
        host=self.hass.data.get(FAMILY)
        source=host.factory() if host is not None else Source(())
        source.selectors=tuple(p for p in ('NSW','TAS') if self.options[p]['enabled'])
        from .routine_policy import KEY as ROUTINE
        routine=self.hass.data.get(ROUTINE)
        if routine is not None and 'NSW' in routine.stores and not self.family_enabled():return routine.source(source)
        return source
    def status(self,p):
        from .provider_snapshots import utc
        now=datetime.now(UTC);settings=self.options[p]
        account='NSW' if p in ('NSW','ACT','TAS') else p
        host=self.hass.data.get(FAMILY if account=='NSW' else INDEPENDENT)
        configured=any(e.data.get('service')==next((s for s,a in ACCOUNT_FOR_SERVICE.items() if a==account),None) for e in self.hass.config_entries.async_entries(DOMAIN))
        base={'acquisition_enabled':settings['enabled'],'credentials_configured':configured,'credentials_validated':False,
              'credential_status':'configured_unvalidated' if configured else 'not_configured',
              'validation_evidence':'not validated in this HA process; cached prices retain independent acquisition evidence',
              'automatic_retries':False,'live_pump_price_and_availability_confirmed':False}
        if p=='NT':
            from .routine_policy import KEY as ROUTINE
            routine=self.hass.data.get(ROUTINE)
            validated=bool(routine is not None and 'NT' in routine.validated)
            if configured and validated:
                base.update(credentials_validated=True,credential_status='validated',
                    validation_evidence='MyFuel NT accepted the current runtime credentials')
        if p=='WA':
            from .wa_support import review_status
            base.update(credentials_configured=False, connection_configured=configured,
                credential_status='not_required' if configured else 'not_configured',
                personal_use_status=review_status(self.hass),
                acquisition_activation='explicit_authorisation_required',
                automatic_updates_configured=False)
        success=None
        if p in ('NSW','TAS') and host is not None:
            b=host.ledger.budget
            base.update(host.ledger.summary(),period_start=utc(b.period_start).isoformat(),period_end=utc(b.period_end).isoformat(),
                grant_expired=now>=utc(b.period_end),requires_review=host.requires_review,grant_installed=True)
            dataset=host.scheduler.datasets.get(p)
            if dataset and not host.requires_review and host.scheduler.status.get(p)=='snapshot_received':success=dataset.acquisition.finished_at
        elif p in INTERVALS and host is not None and not isinstance(host,PendingProviders) and p in host.stores:
            store=host.stores[p];state=host.states[p];g=store.grant
            base.update(attempts=state['attempts'],authorized_remaining=g.total-state['attempts'],
                remaining_by_operation={op:n-state['counts'].get(op,0) for op,n in g.limits.items()},
                period_start=g.start.isoformat(),period_end=g.end.isoformat(),grant_expired=now>=g.end,
                requires_review=state['requires_review'],grant_installed=True)
            if state['status']=='acquired' and not state['requires_review']:
                success=max((d.envelope.finished for d in state['documents'] if d.envelope.finished),default=None,key=utc)
        else:base.update(attempts=0,authorized_remaining=0,grant_installed=False)
        if configured and success is not None and self.unvalidated_since[account]<=utc(success)<=now:
            base.update(credentials_validated=True,credential_status='validated',validation_evidence='successful transport with current runtime credentials in this HA process')
        base['remaining_scope']='local_authorised_allowance; government_account_remaining_unknown'
        pid=compliance.binding(p)
        if pid is not None:
            base['compliance_status']=compliance.reason(pid,settings.get('compliance'),action='metadata',
                status=getattr(host,'states',{}).get(p,{}).get('status')) or 'reviewed_private_use_conditions'
        if p in self.provider_errors:base.update(requires_review=True,storage_status=self.provider_errors[p],attempts=None,authorized_remaining=None)
        return base

def prepare(root,options):
    """Executor only. Existing paths are verified, never chmod-repaired."""
    root=Path(root)
    with_private=PrivateDirectory(root,create=not root.exists())
    try:
        with with_private.locked():
            names=set(with_private.names())
            if names-{'installation.json','NSW-grant.json','QLD-grant.json','NSW','QLD','preflight.json','.fpa-checkpoint.lock','.family.lock'}:
                raise ValueError('unknown_installation_artifacts')
            if 'installation.json' not in names:
                if names-{'.fpa-checkpoint.lock','.family.lock','preflight.json'}:raise ValueError('installation_identity_missing')
                value={'schema':'fpa.local.installation.v1','accounts':{p:'local-'+uuid4().hex for p in ('NSW','QLD')}}
                with_private.write_once('installation.json',encode(value))
            value=decode(with_private.read('installation.json'))
            if type(value) is not dict or set(value)!={'schema','accounts'} or value['schema']!='fpa.local.installation.v1':raise ValueError('installation_identity_invalid')
            accounts=value['accounts']
            if type(accounts) is not dict or set(accounts)!={'NSW','QLD'} or any(type(v) is not str or len(v)!=38 or not v.startswith('local-') for v in accounts.values()):raise ValueError('installation_identity_invalid')
        available={}
        for p in ('NSW','QLD'):
            leaf=root/p;exists=leaf.exists();setting=options[p];grant=setting['grant']
            evidence_name=p+'-grant.json'
            if grant is not None:
                evidence=encode({'schema':'fpa.local.grant.evidence.v2' if 'allowance_basis' in grant else 'fpa.local.grant.evidence.v1','account_reference':accounts[p],
                    **{k:v.isoformat() if isinstance(v,datetime) else v for k,v in grant.items()}})
                with with_private.locked():
                    if evidence_name in with_private.names():
                        if not exists:raise ValueError('original_provider_store_missing')
                        if with_private.read(evidence_name)!=evidence:raise ValueError('original_grant_cannot_change')
                    else:
                        if exists:raise ValueError('original_grant_evidence_missing')
                        with_private.write_once(evidence_name,evidence)
            elif exists:
                if evidence_name not in with_private.names():raise ValueError('original_grant_evidence_missing')
                original=decode(with_private.read(evidence_name))
                restored_grant=configuration({p:{'enabled':False,'grant':evidence_grant(original,accounts[p])}})[p]['grant']
            if not exists and grant is None:
                if evidence_name in with_private.names():raise ValueError('incomplete_grant_initialization')
                if setting['enabled']:raise ValueError('explicit_original_grant_required')
                available[p]=False;continue
            if not exists and grant is not None and not setting['enabled']:
                # Grant preparation is inert. It is sealed once supplied, even
                # before the separately explicit enable switch is turned on.
                pass
            if not exists and grant is None:raise ValueError('original_grant_missing')
            effective=grant if grant is not None else restored_grant
            if p=='NSW':
                b=provider.Budget(accounts[p],effective['start'],effective['end'],effective['confirmed_remaining'],effective['limit'])
                store=FamilyStore(leaf,create=not exists)
                try:
                    if exists and 'budget.json' not in store.io.names():raise ValueError('original_budget_evidence_missing')
                    store.budget(b)
                finally:store.close()
            else:
                g=Grant(p,accounts[p],effective['start'],effective['end'],{op:1 for op in ('brands','types','stations','prices')},effective['limit'])
                store=Store(leaf,p,create=not exists,grant=g);store.close()
            available[p]=True
        return accounts,available
    finally:with_private.close()

async def setup(hass,options):
    if KEY in hass.data:return
    parsed=configuration(options)
    root=Path(hass.config.path('.storage','fuel_prices_au_private'))
    existing=[e for e in hass.config_entries.async_entries(DOMAIN) if e.data.get('kind')=='provider']
    from .provider_options import async_restore_reviews
    from .startup import elapsed,executor
    mark(hass,'local_review_restore')
    from .nt_runtime import SERVICE as NT_SERVICE
    await elapsed(hass,'local_review_restore',async_restore_reviews(hass,
        [entry for entry in existing if entry.data.get('service')!=NT_SERVICE]))
    configured_compliance={p:dict(v.get('compliance',{})) for p,v in parsed.items()}
    restore_reviews(parsed,existing)
    def prepare_existing():
        if existing and not root.exists():
            # Preserve original explicit private stores and their allowances.
            raise ValueError('existing_provider_requires_original_storage_configuration')
        return prepare(root,parsed)
    mark(hass,'local_private_storage')
    accounts,available=await executor(hass,'local_private_storage',prepare_existing)
    extension_root=root.with_name(root.name+'_managed_v1')
    existing_extra=any(e.data.get('service')==SERVICES['VIC'] for e in existing)
    errors={};source_grant=None
    try:
        account,ready,source_grant=await executor(hass,'managed_provider_extension',extra.prepare,extension_root,parsed,accounts,root/'NSW',existing_extra)
        accounts['VIC']=account;available['VIC']=ready
    except Exception as error:
        from .startup import report
        report(hass,'managed_provider_extension',error)
        from homeassistant.helpers import issue_registry as ir
        ir.async_create_issue(hass,DOMAIN,'managed_extension',is_fixable=False,
            severity=ir.IssueSeverity.ERROR,translation_key='managed_extension')
        errors={'VIC':'storage_unavailable','TAS':'source_authorisation_unavailable'};available['VIC']=False
        if parsed['TAS']['enabled']:parsed['TAS']={**parsed['TAS'],'enabled':False}
    else:
        from homeassistant.helpers import issue_registry as ir
        ir.async_delete_issue(hass,DOMAIN,'managed_extension')
    installation=Installation(hass,root,accounts,parsed)
    installation.configured_compliance=configured_compliance
    installation.provider_errors=errors
    if available['NSW']:
        mark(hass,'local_NSW_restore')
        from .fuelcheck_runtime import setup as family_setup
        await elapsed(hass,'local_NSW_restore',family_setup(hass,{'private_directory':str(root/'NSW'),'full_intervals_seconds':{'NSW':21600,'TAS':21600},'acquisition_enabled':installation.family_enabled()}))
        extra.constrain_family(hass.data[FAMILY],parsed,source_grant)
    provider_options={p:{'private_directory':str((root if p=='QLD' else extension_root)/p),
        'intervals_seconds':dict(INTERVALS[p]),'acquisition_enabled':parsed[p]['enabled'],
        # An absent review holds acquisition, while the immutable grant and
        # charges still need to be readable. Explicit YAML was validated above.
        **({'compliance':parsed[p].get('compliance') or None} if compliance.binding(p) is not None else {})} for p in INTERVALS if available.get(p)}
    if provider_options:
        mark(hass,'local_provider_restore')
        from .provider_runtime import setup as provider_setup
        await elapsed(hass,'local_provider_restore',provider_setup(hass,provider_options))
        host=hass.data[INDEPENDENT]
        for p in INTERVALS:
            if p not in host.options:host.options[p]={'acquisition_enabled':False,'intervals_seconds':dict(INTERVALS[p])};host.states[p]={'status':errors.get(p,'acquisition_disabled'),'requires_review':p in errors}
    else:
        pending=PendingProviders();pending.local_installation=installation
        for p in pending.states:
            if p in errors:pending.states[p]={'status':errors[p],'requires_review':True}
        hass.data[INDEPENDENT]=pending
    hass.data[INDEPENDENT].compliance_options={p:parsed[p].get('compliance',{}) for p in parsed if compliance.binding(p) is not None}
    state=runtime(hass)
    mark(hass,'local_provider_registration')
    for definition in MANAGED:
        if state.definition(definition.service) is None:state.definitions=(*state.definitions,definition)
    # Setup always stores without network, even if activation YAML is already
    # present. The first scheduled acquisition provides real transport evidence.
    state.validator=installation.save_credentials
    from .wa_support import attach as attach_wa
    await attach_wa(hass,installation)
    from .nt_runtime import attach as attach_nt
    try:
        nt_entries=[entry for entry in existing if entry.data.get('service')==NT_SERVICE]
        await async_restore_reviews(hass,nt_entries)
        await attach_nt(hass,installation,nt_entries)
    except Exception as error:
        from .startup import report_options
        report_options(hass,'NT','myfuel_nt_identity_restore',error)
        installation.provider_errors['NT']='storage_unavailable'
    hass.data[FACTORY]=installation.source;state.snapshot_factory=installation.source
    # Publish readiness only after all composition steps succeeded. A failed
    # bootstrap must not turn into a successful no-op on HA's setup retry.
    hass.data[KEY]=installation


def restore_reviews(parsed,entries):
    """Use durable Options Flow reviews without overriding explicit YAML holds.

    No account/grant creation, I/O or enable switch is owned by this helper.
    More than one connection for a policy is ambiguous and stays held.
    """
    for p,settings in parsed.items():
        pid=compliance.binding(p)
        if pid is None or settings.get('compliance'):continue
        service=next((s for s,account in ACCOUNT_FOR_SERVICE.items() if account==p),None)
        matches=[e for e in entries if e.data.get('service')==service]
        if len(matches)==1:settings['compliance']=compliance.review_for_entry(matches[0],pid)
