"""Installation composition: existing HA connection, one client, private store.

Cache-only is the default. Enabling acquisition is a separate operational grant,
with the independently persisted finite budget still enforced on every dispatch.
"""
from datetime import UTC,datetime,timedelta
import asyncio
from .const import DOMAIN
from .core_bridge import core_module
from .data import runtime,ValidatedConnection,ValidationFailure
from .fuelcheck_consumer import Source
from .fuelcheck_storage import Store
from .fuelcheck_connection import register,SERVICE
from ._vendor.nsw_tas_fuel.client import NSWFuelApiClient

HOST='_fpa_fuelcheck_integrated_host'
provider=core_module('providers.fuelcheck_family')

class DisabledSession:
    enabled=False
    async def full(self,selector):raise ValueError('acquisition_not_authorized')

class Host:
    def __init__(self,hass,options,*,client_factory=None):
        if type(options) is not dict or set(options)!={'private_directory','full_intervals_seconds','acquisition_enabled'}:
            raise ValueError('explicit_fuelcheck_configuration_required')
        intervals=options['full_intervals_seconds']
        if (type(options['acquisition_enabled']) is not bool or type(intervals) is not dict
                or set(intervals)!={'NSW','TAS'} or any(type(v) is not int or v<=0 for v in intervals.values())):
            raise ValueError('invalid_fuelcheck_configuration')
        self.hass=hass;self.authorization=options['acquisition_enabled'];self.client_factory=client_factory
        self.store=Store(options['private_directory'])
        try:
            self.ledger=self.store.ledger()
            self.scheduler=provider.FullScheduler(DisabledSession(),intervals={s:timedelta(seconds=v) for s,v in intervals.items()})
            self.requires_review=self.store.restore(self.scheduler) or any(value in ('invalid_auth','acquisition_failed','cancelled','clock_anomaly') for value in self.scheduler.status.values())
        except BaseException:
            self.store.close();raise
        self._closed=False
    def factory(self):
        if self._closed:raise ValueError('private_source_closed')
        self.requires_review=self.store.restore(self.scheduler) or self.requires_review or any(
            value in ('cancelled','clock_anomaly','acquisition_failed') for value in self.scheduler.status.values())
        session=self.scheduler.session
        if self.authorization and not self.requires_review and getattr(session,'pause_reason',None)=='unloaded':
            session.enabled=True;session.pause_reason=None
        def persist(checkpoint):
            if checkpoint!=self.scheduler.checkpoint():raise ValueError('source_changed_before_persistence')
            try:self.store.save(self.scheduler)
            except Exception:
                self.scheduler.session.enabled=False;self.requires_review=True
                raise ValueError('private_state_persistence_failed') from None
        return Source(tuple(self.scheduler.datasets.values()),self.scheduler,persist)
    def close(self):
        self.scheduler.session.enabled=False
        if not self._closed:self.store.close();self._closed=True
    def detach_connection(self,entry):
        # Drop runtime credentials/token ownership on entry unload/removal.
        self.scheduler.session.enabled=False
        self.scheduler.session=DisabledSession()
    def _client(self,credentials):
        from ._vendor.nsw_tas_fuel.client import NSWFuelApiClient
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        # The approved HA config-entry foundation alone owns credential storage.
        from .provider_transport import OneDispatchSession
        from .core_bridge import core_module
        budget=core_module('network_budget')
        def default_factory(values):
            client=None
            def current_authority():
                session=self.scheduler.session
                return (not self._closed and self.authorization and not self.requires_review
                        and getattr(session,'enabled',False) is True
                        and getattr(session,'client',None) is client)
            client=NSWFuelApiClient(OneDispatchSession(
                budget.Session(async_get_clientsession(self.hass)),provider='NSW',
                legacy_compliance_guard=current_authority),values['client_id'],values['client_secret'])
            return client
        factory=self.client_factory or default_factory
        return factory(credentials)
    def restore_connection(self,entry):
        if entry.data['account_id']!=self.ledger.budget.account_reference:raise ValueError('account_scope_conflict')
        if 'invalid_auth' in self.scheduler.status.values():raise ValidationFailure('invalid_auth')
        if self.authorization and not self.requires_review and not isinstance(self.scheduler.session,provider.NativeSession):
            self.scheduler.session=provider.NativeSession(self._client(entry.data['credentials']),self.ledger,enabled=True)
        # Cache restoration makes no new authentication claim and sends no HTTP.
        return ValidatedConnection(self.ledger.budget.account_reference)
    async def validate(self,service,values,*,repair=False):
        if service!=SERVICE or not self.authorization or self.requires_review:raise ValidationFailure('not_authorized')
        session=self.scheduler.session
        if isinstance(session,provider.NativeSession):
            if not repair:raise ValidationFailure('cannot_connect')
            session.client.replace_credentials(values['client_id'],values['client_secret'])
            session.enabled=True;session.pause_reason=None
        else:session=provider.NativeSession(self._client(values),self.ledger,enabled=True)
        self.scheduler.session=session
        try:
            from ._vendor.nsw_tas_fuel.client import NSWFuelApiClientAuthError
            try:await session.client.async_validate_credentials()
            except NSWFuelApiClientAuthError:
                session.pause_reason='invalid_auth'
                self.scheduler.status={key:'invalid_auth' for key in ('NSW','TAS')}
                await self.hass.async_add_executor_job(self.store.save,self.scheduler)
                raise
            for selector,status in self.scheduler.status.items():
                if status=='invalid_auth':self.scheduler.status[selector]='reauthenticated_waiting_refresh'
            await self.hass.async_add_executor_job(self.store.save,self.scheduler)
        except asyncio.CancelledError:
            session.enabled=False;self.requires_review=True;raise
        except Exception:
            session.enabled=False;self.requires_review=True
            raise ValidationFailure('invalid_auth' if session.pause_reason=='invalid_auth' else 'cannot_connect') from None
        return ValidatedConnection(self.ledger.budget.account_reference)
    async def reauthenticate(self,entry,values):
        if entry.data['account_id']!=self.ledger.budget.account_reference:raise ValidationFailure('unknown_account')
        # Only explicit native reauth may clear an authentication failure. A torn
        # reservation/snapshot, storage fault or changed budget still fails closed.
        uncertain=await self.hass.async_add_executor_job(self.store.restore,self.scheduler)
        if uncertain or any(v in ('acquisition_failed','cancelled','clock_anomaly','interrupted_or_unpublished') for v in self.scheduler.status.values()):
            raise ValidationFailure('not_authorized')
        self.requires_review=False
        return await self.validate(SERVICE,values,repair=True)
    def request_reauthentication(self):
        if 'invalid_auth' not in self.scheduler.status.values():return
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            if entry.data.get('service')==SERVICE:entry.async_start_reauth(self.hass)

async def setup(hass,options):
    from .startup import executor
    if HOST in hass.data:raise ValueError('family_host_already_configured')
    host=await executor(hass,'family_store_restore',Host,hass,options)
    try:register(hass,validator=host.validate,source_factory=host.factory)
    except BaseException:
        await hass.async_add_executor_job(host.close);raise
    hass.data[HOST]=host
    runtime(hass).snapshot_factory=host.factory # Existing owner route can review restored family caches.
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP
    async def stop(event):await hass.async_add_executor_job(host.close)
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,stop)
