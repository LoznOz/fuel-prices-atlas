"""Native HA composition for independent QLD/VIC/WA caches and finite grants."""
from .startup_observer import observed, phase, note, lock_wait, run_executor
import asyncio
from datetime import UTC,datetime,timedelta,time
from .const import DOMAIN
from . import provider_snapshots as sources
from . import provider_compliance as compliance
from .provider_storage import Store
from .provider_transport import Client,FIELDS,minimum_gap,AcquisitionError
from .data import ProviderDefinition,ProviderPresentation,ValidatedConnection,ValidationFailure,runtime

HOST='_fpa_independent_provider_host'
SERVICES={'QLD':'qld_direct','VIC':'vic_fair_fuel','WA':'wa_fuelwatch'}
PRESENTATION={'QLD':ProviderPresentation('Queensland — Fuel Price Reporting API','QLD — Fuel Price Reporting',
    credential_labels=(('subscriber_token','Subscriber Token'),),
    help_text='Use the subscriber token issued for Queensland Fuel Price Reporting.',
    options_title='QLD - Fuel Price Reporting',
    source_identity='qld_direct', source_label='Queensland Fuel Price Reporting API',
    source_colours=('#8750a7', '#c29ae8'),
    completion_key='qld_credentials',legacy_titles=('Fuel Prices Queensland','Queensland — Fuel Price Reporting API Connection'),credential_term='API credentials',
    credential_prompt='Enter your Fuel Price Reporting Subscriber Token. Saving does not validate credentials or enable fuel-price updates.'),
    'VIC':ProviderPresentation('Victoria — Servo Saver API','VIC — Servo Saver',
        credential_labels=(('consumer_id','API Consumer ID'),),
        help_text='Use your approved Service Victoria API Consumer ID. Published fuel prices have a 24-hour delay. Live pump price & availability are not confirmed.',
        options_title='VIC - Servo Saver',
        source_identity='vic_servo_saver', source_label='Servo Saver API / Service Victoria',
        source_colours=('#886300', '#e4bf59'),
        completion_key='vic_credentials',legacy_titles=('Victorian delayed Fair Fuel','Victoria — Servo Saver API Connection'),credential_term='API credentials',
        credential_prompt='Enter your Servo Saver API Consumer ID. Saving does not validate credentials or enable fuel-price updates.'),
    'WA':ProviderPresentation('Western Australia — FuelWatch RSS','Western Australia — FuelWatch RSS Connection',
        help_text='This service requires no credentials. Connection setup does not authorise acquisition or confirm fuel-price availability.',
        options_title='WA - FuelWatch',
        source_identity='wa_fuelwatch', source_label='FuelWatch / Western Australia',
        source_colours=('#13766a', '#55cbbb'),
        legacy_titles=('WA FuelWatch metropolitan RSS',))}
DEFINITIONS=tuple(ProviderDefinition(SERVICES[p],{'QLD':'Fuel Prices Queensland','VIC':'Victorian delayed Fair Fuel','WA':'WA FuelWatch metropolitan RSS'}[p],(p,),FIELDS[p],PRESENTATION.get(p)) for p in sources.PROVIDERS)

class Host:
    def __init__(self,hass,options):
        from .startup import plain_configuration, report_options
        options=plain_configuration(options)
        if type(options) is not dict or not options or not set(options)<=set(sources.PROVIDERS):raise ValueError('explicit_provider_configuration_required')
        self.hass=hass;self.options=options;self.stores={};self.states={};self.snapshots={};self.clients={};self.unloaded=False
        self._invalid_reviews=set()
        for p,v in options.items():
            if type(v) is not dict or (not {'private_directory','intervals_seconds','acquisition_enabled'}<=set(v) or not set(v)<={'private_directory','intervals_seconds','acquisition_enabled','compliance'}) or type(v['acquisition_enabled']) is not bool or type(v['intervals_seconds']) is not dict:raise ValueError('invalid_provider_configuration')
            intervals=v['intervals_seconds']
            if not intervals or not set(intervals)<=set(sources.OPERATIONS[p]) or any(type(n) is not int or n<minimum_gap(p,op).total_seconds() for op,n in intervals.items()):raise ValueError('invalid_provider_intervals')
            try:
                store=Store(v['private_directory'],p,compliance_controls=v.get('compliance'));self.stores[p]=store
                state=store.restore();self.states[p]=state;self._rebuild(p,state['documents'])
            except Exception as error:
                report_options(hass,p,'legacy_provider_restore',error)
                if type(error) is compliance.InvalidComplianceReview:self._invalid_reviews.add(p)
                if p in self.stores:self.stores.pop(p).close()
                self.states[p]={'status':'storage_unavailable','requires_review':True}
    def compliance_reason(self,p,action='acquire',viewer_id=None):
        pid=compliance.binding(p)
        return compliance.reason(pid,self.options.get(p,{}).get('compliance'),action=action,viewer_id=viewer_id,
            status=self.states.get(p,{}).get('status')) if pid is not None else None
    @observed('provider_snapshot_restore')
    def _rebuild(self,p,docs):
        if self.compliance_reason(p,action='store'):
            self.snapshots.pop(p,None);return
        candidate=self._candidate(p,docs)
        if candidate is not None:self.snapshots[p]=candidate
    @observed('provider_cache_validate')
    def _candidate(self,p,docs):
        ops={d.envelope.operation for d in docs}
        required={'stations','prices'} if p=='QLD' else {'brands','types','stations','prices'} if p=='VIC' else set()
        pid=compliance.binding(p)
        if pid is not None:
            required=set(compliance.REGISTRY['policies'][pid]['operations'])
            # Validate each original reference before declaring it acquired;
            # complete views additionally require every declared operation.
            for d in docs:
                sources.validate_document(p,d)
        if p=='VIC' and docs and required<=ops:
            from .vic_beta import admit
            previous=self.snapshots[p].documents if p in self.snapshots else ()
            return admit(docs,previous)
        return sources.build(p,docs) if docs and required<=ops else None
    def close(self):
        for c in self.clients.values():c.enabled=False
        self.clients.clear()
        for store in self.stores.values():store.close()
        self.stores.clear()
    def detach_connection(self,entry):
        p=next(p for p,v in SERVICES.items() if v==entry.data['service'])
        client=self.clients.pop(p,None)
        if client is not None:client.enabled=False
    def _client(self,p,values):
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        from .core_bridge import core_module
        budget=core_module('network_budget')
        async def reserve(function,*args):
            result=await budget.drain(self.hass.async_add_executor_job(function,*args))
            # The durable reservation precedes dispatch. Publish its count while
            # the response is pending; never show the previous snapshot's count.
            state=await budget.drain(self.hass.async_add_executor_job(self.stores[p].restore))
            state['status']='request_pending';self.states[p]=state
            return result
        return Client(p,budget.Session(async_get_clientsession(self.hass)),self.stores[p],values,reserve,
            enabled=self.options[p]['acquisition_enabled'])
    def restore_connection(self,entry):
        p=next(p for p,v in SERVICES.items() if v==entry.data['service'])
        if p in self._invalid_reviews:raise ValidationFailure('invalid_compliance_review')
        state=self.states[p];store=self.stores.get(p)
        if store is None:raise ValidationFailure('cannot_connect')
        if entry.data['account_id']!=store.grant.account_reference:raise ValidationFailure('unknown_account')
        if state['status']=='invalid_auth':raise ValidationFailure('invalid_auth')
        if not self.compliance_reason(p) and self.options[p]['acquisition_enabled'] and not state['requires_review'] and state['status'] not in ('acquisition_failed','cancelled','clock_anomaly'):
            if p not in self.clients:self.clients[p]=self._client(p,dict(entry.data['credentials']))
        return ValidatedConnection(store.grant.account_reference)
    async def _save(self,p,docs,status):
        try:
            await self.hass.async_add_executor_job(lambda:self.stores[p].save(docs,status=status))
            state=await self.hass.async_add_executor_job(self.stores[p].restore)
            self.states[p]=state
        except Exception:
            self.states[p]={'status':'persistence_failed','requires_review':True}
            if p in self.clients:self.clients[p].enabled=False
            raise AcquisitionError('acquisition_failed') from None
    async def validate(self,service,values,*,repair=False):
        p=next(p for p,v in SERVICES.items() if v==service)
        store=self.stores.get(p);state=self.states[p]
        if self.compliance_reason(p):raise ValidationFailure('not_authorized')
        if store is None or state['requires_review'] or p!='WA' and not self.options[p]['acquisition_enabled']:raise ValidationFailure('not_authorized')
        if p=='WA':
            if self.options[p]['acquisition_enabled'] and p not in self.clients:self.clients[p]=self._client(p,{})
            return ValidatedConnection(store.grant.account_reference) # no account and no validation request
        if not repair and p in self.clients:raise ValidationFailure('cannot_connect')
        client=self.clients.get(p)
        if client is None:client=self._client(p,values);self.clients[p]=client
        else:client.replace(values);client.enabled=True
        code=None
        try:
            doc=await client.acquire('brands')
            # Reference shape validation precedes the connection claim.
            adapter=sources.qld if p=='QLD' else sources.vic
            parsed=adapter.parse_document(doc.body,adapter.Acquisition(adapter.Operation.BRANDS,'validation-'+doc.envelope.body_sha256[:36],doc.envelope.started,doc.envelope.finished))
            if type(parsed) is not adapter.Document:raise AcquisitionError('acquisition_failed')
            docs={d.envelope.operation:d for d in state['documents']};docs['brands']=doc
            await self._save(p,tuple(docs.values()),'acquired')
        except asyncio.CancelledError:
            client.enabled=False;self.states[p]['requires_review']=True;raise
        except Exception as error:
            code=error.code if type(error) is AcquisitionError else 'acquisition_failed'
        if code:
            client.enabled=False
            try:await self._save(p,state['documents'],code)
            except Exception:pass
            raise ValidationFailure('invalid_auth' if code=='invalid_auth' else 'cannot_connect')
        return ValidatedConnection(store.grant.account_reference)
    async def reauthenticate(self,entry,values):
        p=next(p for p,v in SERVICES.items() if v==entry.data['service'])
        if p not in self.stores or entry.data['account_id']!=self.stores[p].grant.account_reference:raise ValidationFailure('unknown_account')
        restored=await self.hass.async_add_executor_job(self.stores[p].restore)
        if restored['requires_review'] or restored['status'] not in ('invalid_auth','acquired','retained_snapshot'):raise ValidationFailure('not_authorized')
        return await self.validate(SERVICES[p],values,repair=True)
    async def tick(self,now=None):
        if self.unloaded or getattr(self,'_tick_running',False):return
        self._tick_running=True
        try:await self._tick(now)
        finally:self._tick_running=False
    async def _tick(self,now=None):
        if self.unloaded:return
        now=sources.utc(now or datetime.now(UTC))
        for p in self.options:
            if p=='WA':
                # Read-only legacy metropolitan cache remains available; no
                # live RSS reuse clearance has been established for this build.
                if p in self.clients:self.clients[p].enabled=False
                continue
            if self.unloaded:return
            state=self.states[p];client=self.clients.get(p)
            if self.compliance_reason(p):
                if client is not None:client.enabled=False
                self.snapshots.pop(p,None);continue
            if client is None or not client.enabled or state['requires_review']:continue
            if any(now<value for value in state['last_attempt'].values()):
                client.enabled=False
                await self._save(p,state['documents'],'clock_anomaly')
                continue
            for op,gap in self.options[p]['intervals_seconds'].items():
                # Elapsed refresh time cannot renew a spent operation allowance.
                if state['counts'].get(op,0)>=self.stores[p].grant.limits.get(op,0):continue
                last=state['last_attempt'].get(op)
                if last is not None and now-last<timedelta(seconds=gap):continue
                if p=='WA' and op.endswith('tomorrow') and now.astimezone(sources.PERTH).time()<time(14,30):continue
                if p=='VIC' and state['last_attempt'] and now-max(state['last_attempt'].values())<timedelta(seconds=60):continue
                docs=state['documents'];code=None
                try:
                    doc=await client.acquire(op)
                    if self.unloaded:client.enabled=False;return # original intent remains charged, unpublished -> review
                    revised={d.envelope.operation:d for d in docs};revised[op]=doc
                    documents=tuple(revised.values())
                    # Validate a complete candidate before publishing to the durable cache.
                    candidate=await self.hass.async_add_executor_job(self._candidate,p,documents)
                    await self._save(p,documents,'acquired')
                    if not self.unloaded and candidate is not None:self.snapshots[p]=candidate
                except asyncio.CancelledError:
                    client.enabled=False;self.states[p]['requires_review']=True;raise
                except Exception as error:code=error.code if type(error) is AcquisitionError else 'acquisition_failed'
                if code:
                    client.enabled=False
                    # Restore last accepted projection when publication/persistence failed.
                    self.snapshots.pop(p,None)
                    await self.hass.async_add_executor_job(self._rebuild,p,docs)
                    try:await self._save(p,docs,code)
                    except Exception:pass
                    if code=='invalid_auth':
                        for entry in self.hass.config_entries.async_entries(DOMAIN):
                            if entry.data.get('service')==SERVICES[p]:entry.async_start_reauth(self.hass)
                break # one bounded operation per provider per timer tick
    def attach_owner(self,entry):
        from homeassistant.helpers.event import async_track_time_interval
        self.unloaded=False
        def stop():
            self.unloaded=True
            for client in self.clients.values():client.enabled=False
        entry.async_on_unload(stop)
        # Reload restores existing client ownership without fetching or validating.
        for p,client in self.clients.items():
            state=self.states[p]
            if not self.compliance_reason(p) and self.options[p]['acquisition_enabled'] and not state['requires_review'] and state['status'] in ('empty','acquired','retained_snapshot'):client.enabled=True
        async def refresh(now):
            await self.tick()
            from homeassistant.helpers.dispatcher import async_dispatcher_send
            async_dispatcher_send(self.hass,'fpa_fuelcheck_family_updated')
        entry.async_on_unload(async_track_time_interval(self.hass,refresh,timedelta(minutes=1)))

async def setup(hass,options):
    from .startup import executor
    if HOST in hass.data:raise ValueError('provider_host_already_configured')
    host=await executor(hass,'independent_store_restore',Host,hass,options)
    state=runtime(hass);previous=state.validator
    async def validate(service,values):
        if service in SERVICES.values():return await host.validate(service,values)
        if previous is None:raise ValidationFailure('cannot_connect')
        return await previous(service,values)
    selected=tuple(d for d in DEFINITIONS if d.regions[0] in options)
    if any(state.definition(d.service) for d in selected):
        await hass.async_add_executor_job(host.close);raise ValueError('duplicate_provider_registration')
    state.definitions=(*state.definitions,*selected);state.validator=validate;hass.data[HOST]=host
    from .fuelcheck_consumer import FACTORY,Source
    if FACTORY not in hass.data:hass.data[FACTORY]=lambda:Source(())
    if state.snapshot_factory is None:state.snapshot_factory=hass.data[FACTORY]
    from homeassistant.const import EVENT_HOMEASSISTANT_STOP
    async def stop(event):await hass.async_add_executor_job(host.close)
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,stop)
