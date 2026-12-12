"""Additive append-only operational evidence. Original test stores are read-only.

Daily private shards bound directory sizes; the hash chain spans every shard.
Reservations, handoffs, responses and outcomes remain distinct evidence.
"""
from pathlib import Path
from datetime import datetime,timedelta
import logging
import re
from .fuelcheck_storage import PrivateDirectory,encode,decode,digest,StorageError
from . import provider_snapshots as sources,provider_compliance as compliance
from .routine_sequence import CheckpointAnchor,EventView,checkpoint_bytes,numbered_events,read_checkpoint,sequence_tip
from .routine_policy import POLICIES,WINDOW,utc

_LOGGER = logging.getLogger(__name__)

class BudgetHold(ValueError):pass

class Store:
    def __init__(self,path,provider,account,connection,ceiling,*,create=False,seed=None,compliance_controls=None,_initial_load=None):
        if provider not in POLICIES or type(ceiling) is not int or not 1<=ceiling<=POLICIES[provider]['maximum_ceiling']:
            raise StorageError('routine_scope_invalid')
        self.path=Path(path);self.provider=provider;self.compliance_controls=compliance_controls
        self.local_replay=None
        self.expired_validation=None
        self.io=PrivateDirectory(path,create=create)
        try:self._initialize(provider,account,connection,ceiling,create,seed,_initial_load)
        except BaseException:
            self.io.close();raise

    def _initialize(self,provider,account,connection,ceiling,create,seed,_initial_load):
        with self.io.locked():
            if 'origin.json' not in self.io.names():
                if not create or any(n not in ('.family.lock','.fpa-checkpoint.lock','preflight.json') for n in self.io.names()):
                    raise StorageError('original_routine_origin_missing')
                value=dict(schema='fpa.routine.origin.v1',provider=provider,account=account,connection=connection,
                    ceiling=ceiling,seed=[dict(operation=op,at=utc(at).isoformat()) for op,at in (seed or ())])
                self.io.write_once('origin.json',encode(value))
            self.origin=decode(self.io.read('origin.json'))
            if (set(self.origin)!={'schema','provider','account','connection','ceiling','seed'}
                or self.origin['schema']!='fpa.routine.origin.v1' or self.origin['provider']!=provider
                or self.origin['account']!=account or self.origin['connection']!=connection):raise StorageError('routine_identity_conflict')
            if type(self.origin['ceiling']) is not int or not 1<=self.origin['ceiling']<=POLICIES[provider]['maximum_ceiling']:
                raise StorageError('routine_origin_ceiling_invalid')
            if ceiling>self.origin['ceiling']:raise StorageError('routine_authorization_cannot_expand')
            if seed is not None and self.origin['seed']!=[dict(operation=op,at=utc(at).isoformat()) for op,at in seed]:
                raise StorageError('routine_original_accounting_changed')
            if _initial_load is not None:
                # Consume one complete replay synchronously while this original
                # private-directory lock and owner binding remain held. No replay
                # token or trusted memo survives the callback. Later reads scan
                # again, including after mutation, cancellation or replacement.
                self.ceiling=ceiling
                events,_=self.scan()
                _initial_load(self,self._state(events))
                return
        self.ceiling=ceiling
        self.scan()

    def close(self):self.io.close()

    def scan(self):
        events=[];previous=None
        for name in sorted(self.io.names()):
            if name in ('origin.json','.family.lock','.fpa-checkpoint.lock','preflight.json'):continue
            if re.fullmatch('body-[0-9a-f]{64}\\.bin',name):continue
            if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',name):raise StorageError('unknown_routine_artifact')
            day=PrivateDirectory(self.path/name)
            try:
                for file in sorted(day.names()):
                    if file in ('.family.lock','.fpa-checkpoint.lock','preflight.json'):continue
                    if file!=f'e-{len(events)+1:09d}.json':raise StorageError('routine_chain_gap')
                    raw=day.read(file);record=decode(raw)
                    if set(record)!={'schema','previous','payload'} or record['schema']!='fpa.routine.event.v1' or record['previous']!=previous:
                        raise StorageError('routine_chain_integrity')
                    event=record['payload'];at=utc(datetime.fromisoformat(event['at']))
                    if at.date().isoformat()!=name or events and at<utc(datetime.fromisoformat(events[-1]['at'])):
                        raise StorageError('routine_clock_conflict')
                    if event['kind'] not in ('reserve','handoff','response','finish','resume','seed_cache'):
                        raise StorageError('routine_event_invalid')
                    events.append(event);previous=digest(raw)
            finally:day.close()
        return events,previous

    def _append(self,kind,at,*,verify_write=False,**fields):
        at=utc(at);events,previous=self.scan()
        if events and at<utc(datetime.fromisoformat(events[-1]['at'])):raise StorageError('routine_clock_conflict')
        directory=self.path/at.date().isoformat()
        day=PrivateDirectory(directory,create=not directory.exists())
        try:
            event=dict(kind=kind,at=at.isoformat(),**fields)
            name=f'e-{len(events)+1:09d}.json'
            raw=encode(dict(schema='fpa.routine.event.v1',previous=previous,payload=event))
            day.write_once(name,raw)
            if verify_write and day.read(name)!=raw:
                raise StorageError('routine_pretransport_write_unverified')
        finally:day.close()
        return len(events)+1

    def state(self):
        events,_=self.scan()
        return self._state(events)

    def _state(self,events,*,base=None):
        pending={};last={};last_success={};cache=None;hold=None;next_due={}
        responses={};handoffs=set();cycles=[]
        start=0
        if base is not None:
            pending=base['pending'].copy()
            last=base['last'].copy()
            last_success=base['last_success'].copy()
            cache=base['cache']
            hold=base['hold']
            next_due=base['next_due'].copy()
            responses=base['responses'].copy()
            handoffs=base['handoffs'].copy()
            cycles=list(base['cycles'])
            start=sequence_tip(base)
            if not isinstance(events,EventView) or events.tip != start+len(events):
                raise StorageError('routine_checkpoint_tail_invalid')
        previous=start
        for index,event in numbered_events({'events':events}):
            if index != previous+1:
                raise StorageError('routine_chain_gap')
            previous=index
            kind=event['kind']
            if kind=='reserve':
                if event['operation'] not in POLICIES[self.provider]['operations']:raise StorageError('routine_operation_invalid')
                operation=event.get('endpoint_operation',event['operation'])
                if 'endpoint_operation' in event and (self.provider!='NSW' or event['operation']!='full' or operation!='reference'):
                    raise StorageError('routine_endpoint_operation_invalid')
                pending[index]=event;last[operation]=utc(datetime.fromisoformat(event['at']))
            elif kind in ('handoff','response'):
                if event['request'] not in pending:raise StorageError('routine_response_without_reservation')
                if kind=='handoff':
                    if event['request'] in handoffs:raise StorageError('duplicate_routine_handoff')
                    handoffs.add(event['request'])
                else:
                    if event['request'] not in handoffs or event['request'] in responses:raise StorageError('routine_response_conflict')
                    responses[event['request']]=event['status']
            elif kind=='finish':
                if not event['requests'] or any(r not in pending for r in event['requests']):raise StorageError('routine_completion_conflict')
                for r in event['requests']:pending.pop(r)
                cycles.append(event);hold=event['hold'];next_due[event['operation']]=utc(datetime.fromisoformat(event['next_due']))
                if event.get('cache') is not None:cache=event['cache'];last_success[event['operation']]=utc(datetime.fromisoformat(event['at']))
            elif kind=='seed_cache':
                if cache is not None:raise StorageError('routine_seed_cannot_replace_cache')
                cache=event['cache']
            else:
                if pending:raise StorageError('uncertain_dispatch_requires_review')
                hold=None
        if base is not None:
            events=EventView(previous,tuple(numbered_events(base))+events.numbered)
        state=dict(events=events,pending=pending,last=last,last_success=last_success,cache=cache,
            hold=hold,next_due=next_due,handoffs=handoffs,responses=responses,cycles=cycles)
        if base is not None and 'archived_usage' in base:
            state['archived_usage']=base['archived_usage']
        return state

    def prepare_migration_checkpoint(self, destination):
        """Stage a verified snapshot in an already-open independent private store.

        The legacy directory stays authoritative. The caller must quiesce the
        connection and verify the anchor again before a future cutover.
        """
        source=self.path.resolve()
        target=destination.path.resolve()
        if source==target or source in target.parents or target in source.parents:
            raise StorageError('routine_migration_destination_conflict')
        name='routine-shadow-v2.json'
        with self.io.locked():
            events,tip=self.scan()
            # Validate request associations too, not only the physical chain.
            self._state(events)
            anchor=CheckpointAnchor(len(events),tip)
            projection={'events':events}
            raw=checkpoint_bytes(self.origin,anchor,projection,encode=encode)
        if len(raw)>32*1024*1024:
            raise StorageError('routine_migration_shadow_limit')
        with destination.locked():
            if name not in destination.names():
                destination.write_once(name,raw)
            stored=destination.read(name)
            if stored!=raw or read_checkpoint(stored,self.origin,encode=encode,decode=decode)!=(anchor,projection):
                raise StorageError('routine_migration_shadow_conflict')
        return anchor

    def retirement_preview(self,*,protected=()):
        from .routine_retirement import retirement_preview
        with self.io.locked():
            return retirement_preview(self.provider,self.state(),protected=protected)

    def charges(self):
        events,_=self.scan()
        return self._charges(events)

    def _charges(self,events):
        return [(v['operation'],utc(datetime.fromisoformat(v['at']))) for v in self.origin['seed']]+[
            (v.get('endpoint_operation',v['operation']),utc(datetime.fromisoformat(v['at']))) for v in events if v['kind']=='reserve']

    def read_accounting(self):
        """One verified replay for a coherent state/accounting read."""
        state=self.state()
        return state,self._charges(state['events'])

    def reserve(self,operation,now,minimum_gap,*,guarded_transport=False):
        now=utc(now)
        if operation not in POLICIES[self.provider]['operations']:raise StorageError('routine_operation_invalid')
        if type(guarded_transport) is not bool:raise StorageError('routine_pretransport_guard_invalid')
        attestation=None
        if guarded_transport:
            if operation not in POLICIES[self.provider].get('pretransport_operations',()):
                raise StorageError('routine_pretransport_operation_invalid')
            from .core_bridge import core_module
            attestation=core_module('pretransport').reservation_guard(operation,now,minimum_gap)
        with self.io.locked():
            state=self.state()
            if state['hold']:raise BudgetHold('routine_review_hold')
            guard=getattr(self,'dispatch_guard',None)
            scheduling=guard(operation,now) if guard is not None else None
            charges=self.charges()
            if any(at>now for op,at in charges):raise BudgetHold('routine_future_clock')
            if sum(now-WINDOW<at<=now for op,at in charges)>=self.ceiling:raise BudgetHold('routine_rolling_budget_exhausted')
            if self.provider in ('VIC','QLD','WA','NT'):
                if state['pending']:raise BudgetHold('routine_uncertain_dispatch')
            if self.provider=='VIC':
                recent=max((at for _,at in charges),default=None)
                if recent is not None and now-recent<timedelta(seconds=60):raise BudgetHold('routine_provider_spacing')
            last=state['last'].get(operation)
            if last is not None and now-last<minimum_gap:raise BudgetHold('routine_not_due')
            # A cycle may own OAuth + full; a previous unfinished cycle is held
            # by Host before entering transport. No implicit refund occurs here.
            # v1 readers know a bounded data dispatch as 'full'. The additive
            # endpoint field identifies reference requests to this scheduler;
            # routine2 still counts every reservation on a binary rollback.
            if self.provider=='NSW' and operation=='reference':
                identity=self._append('reserve',now,operation='full',endpoint_operation='reference',verify_write=attestation is not None,
                    **({'recovery_reservation':scheduling} if scheduling else {}),
                    **({'transport_guard':attestation} if attestation is not None else {}))
            else:
                identity=self._append('reserve',now,operation=operation,verify_write=attestation is not None,
                    **({'recovery_reservation':scheduling} if scheduling else {}),
                    **({'transport_guard':attestation} if attestation is not None else {}))
            return identity

    def handoff(self,request,at):
        with self.io.locked():
            state=self.state()
            if request not in state['pending'] or request in state['handoffs']:raise StorageError('routine_handoff_conflict')
            self._append('handoff',at,request=request,
                verify_write='transport_guard' in state['pending'][request])

    def _pretransport_candidate(self,state,now,*,cohort_verified,owner_active):
        """Adapt a complete private-journal replay to the shared pure predicate."""
        allowed=POLICIES[self.provider].get('pretransport_operations',())
        if not allowed or len(state['pending'])!=1:return None
        identity,event=next(iter(state['pending'].items()))
        if event.get('transport_guard') is None:return None
        if decode(self.io.read('origin.json'))!=self.origin:
            raise StorageError('routine_original_accounting_changed')
        from .core_bridge import core_module
        model=core_module('pretransport')
        operation=event.get('endpoint_operation',event['operation'])
        facts=model.Facts(identity,sequence_tip(state),tuple(state['pending']),operation,
            datetime.fromisoformat(event['at']),event.get('transport_guard'),
            identity in state['handoffs'],identity in state['responses'],bool(state['hold']),
            owner_active,True,cohort_verified,not any(at>utc(now) for _,at in self._charges(state['events'])))
        return model.candidate(facts,now,allowed)

    def pretransport_candidate(self,now,*,cohort_verified,owner_active):
        with self.io.locked():
            return self._pretransport_candidate(self.state(),now,
                cohort_verified=cohort_verified,owner_active=owner_active)

    def pretransport_deadlines(self,state,proof):
        """Retain operation and source deadlines without merging normal cadences."""
        result=[proof.minimum_not_before]
        if POLICIES[self.provider].get('pretransport_source_deadline') and state['cycles']:
            result.append(datetime.fromisoformat(state['cycles'][-1]['next_due']))
        elif proof.operation in state['next_due']:
            result.append(state['next_due'][proof.operation])
        result.extend(datetime.fromisoformat(e['server_not_before']) for e in state['events']
            if e.get('server_not_before'))
        return result

    def response(self,request,status,at,server_not_before=None):
        if type(status) is not int or not 100<=status<=599:raise StorageError('invalid_http_status')
        with self.io.locked():
            state=self.state()
            if request not in state['pending'] or request not in state['handoffs'] or request in state['responses']:
                raise StorageError('routine_response_conflict')
            self._append('response',at,request=request,status=status,
                **({'server_not_before':utc(server_not_before).isoformat()} if server_not_before is not None else {}))

    def restore(self):
        state=self.state()
        return {'status':'invalid_auth' if state['hold']=='invalid_auth' else 'acquired' if state['cache'] else 'empty'}

    def _cache(self,value):
        if self.provider=='NSW':
            from .fuelcheck_consumer import adapter
            from .onegov_combined import Bundle
            if isinstance(value,Bundle):
                docs=[(d.raw_source,d.acquisition.body_sha256) for d in value.datasets]
                docs.extend((e['raw'],digest(e['raw'])) for e in value.evidence.values())
                meta=dict(type='OneGovCombined.v1',references=[adapter.checkpoint(d) for d in value.datasets],
                    catalogues=value.references,outcomes=value.outcomes,
                    reference=next((adapter.checkpoint(d) for d in value.datasets if d.acquisition.selector=='NSW'),None),
                    evidence={op:dict(body_sha256=digest(e['raw']),started_at=e['started_at'],finished_at=e['finished_at']) for op,e in value.evidence.items()})
            else:
                docs=[(value.raw_source,value.acquisition.body_sha256)]
                meta=dict(type='NSW',reference=adapter.checkpoint(value))
        elif self.provider=='VIC':
            from .vic_beta import cache
            from dataclasses import asdict
            v=cache(value);documents=(*v.accepted,*v.pending)
            docs=[(d.body,d.envelope.body_sha256) for d in documents]
            meta=dict(type='VIC.Coherent.v1',accepted=[d.envelope.public() for d in v.accepted],
                pending=[d.envelope.public() for d in v.pending],
                compliance=compliance.receipt('VIC',self.compliance_controls,documents))
            meta['metadata_policy']='VIC.reconciliation.v2'
            if v.metadata:
                meta['station_metadata']=[asdict(record) for record in v.metadata]
            if v.identity_namespace is not None:
                meta['identity_namespace']=v.identity_namespace
            if self.local_replay and meta['accepted']==self.local_replay['cache']['accepted']:
                meta['local_replay_base']=self.local_replay['base']
        elif self.provider=='WA':
            if type(value) is dict:
                from .wa_cache import TYPE
                if (set(value)!={'type','slot','documents'} or value['type']!=TYPE
                    or type(value['slot']) is not int or value['slot'] not in (0,1)):
                    raise StorageError('wa_cache_pointer_invalid')
                refs=tuple(sources.Envelope.restore(item) for item in value['documents'])
                if not refs or any(ref.provider!='WA' for ref in refs) or len({r.operation for r in refs})!=len(refs):
                    raise StorageError('wa_cache_pointer_invalid')
                return value
            sources._documents('WA',value)
            docs=[(d.body,d.envelope.body_sha256) for d in value]
            meta=dict(type='WA.Daily.v1',documents=[d.envelope.public() for d in value])
        elif self.provider=='NT':
            from .nt_snapshots import Cache
            if type(value) is not Cache:
                raise StorageError('nt_cache_provider_conflict')
            documents=(*value.accepted,*value.pending)
            docs=[(d.body,d.envelope.body_sha256) for d in documents]
            meta=dict(type='NT.Current.v1',accepted=[d.envelope.public() for d in value.accepted],
                pending=[d.envelope.public() for d in value.pending],
                compliance=compliance.receipt('NT',self.compliance_controls,documents))
        else:
            docs=[(d.body,d.envelope.body_sha256) for d in value]
            meta=dict(type='QLD',documents=[d.envelope.public() for d in value],
                compliance=compliance.receipt('QLD',self.compliance_controls,value))
        for raw,sha in docs:
            name='body-'+sha+'.bin'
            if name in self.io.names():
                if self.io.read(name)!=raw:raise StorageError('routine_original_body_conflict')
            else:self.io.write_once(name,raw)
        return meta

    def complete(self,requests,operation,outcome,at,next_due,*,value=None,hold=None,oauth_lifecycle=None,processing_diagnostic=None,scheduling=None,unhanded_only=False,commit_guard=None,pretransport=None):
        with self.io.locked():
            if pretransport is not None:
                current=self.state()
                proof=self._pretransport_candidate(current,at,cohort_verified=True,owner_active=False)
                if (proof is None or proof!=pretransport or list(requests)!=[proof.request_id]
                        or operation!=proof.operation or value is not None or hold is not None
                        or outcome!='interrupted_before_handoff' or type(processing_diagnostic) is not dict
                        or processing_diagnostic.get('request_id')!=proof.request_id
                        or processing_diagnostic.get('charge_retained') is not True
                        or processing_diagnostic.get('reconciled') is not True):
                    raise StorageError('routine_pretransport_evidence_changed')
                deadlines=self.pretransport_deadlines(current,proof)
                if utc(next_due)<max(deadlines):raise StorageError('routine_pretransport_deadline_changed')
            if unhanded_only:
                state=self.state()
                if (self.provider!='QLD' or state['hold'] or list(state['pending'])!=list(requests)
                        or len(requests)!=1 or requests[0]!=sequence_tip(state)
                        or requests[0] in state['handoffs'] or requests[0] in state['responses']
                        or state['pending'][requests[0]]['operation']!=operation or value is not None):
                    raise StorageError('qld_pre_handoff_evidence_changed')
            if self.provider in ('VIC','WA','NT'):
                state=self.state()
                pending=state['pending']
                if len(requests)!=1 or requests[0] not in pending or pending[requests[0]]['operation']!=operation:
                    raise StorageError('routine_completion_conflict')
                if self.provider=='WA' and value is not None and (
                    state['responses'].get(requests[0])!=200
                    or not any((d['operation'] if type(value) is dict else d.envelope.operation)==operation
                               for d in (value['documents'] if type(value) is dict else value))
                ):
                    raise StorageError('wa_completion_without_verified_response')
                if self.provider=='NT' and value is not None:
                    documents=value.pending or value.accepted
                    if (operation not in ('reference','prices') or not documents
                            or documents[-1].envelope.operation!=operation
                            or state['responses'].get(requests[0])!=200):
                        raise StorageError('nt_completion_without_verified_response')
                if self.provider=='VIC' and processing_diagnostic is not None:
                    from .vic_lifecycle import incident
                    try:
                        processing_diagnostic=incident(processing_diagnostic,requests[0],at,state,next_due,hold)
                    except Exception:
                        _LOGGER.warning('FPA VIC incident summary could not be generated for request %s',requests[0])
            if commit_guard is not None and not commit_guard():
                raise BudgetHold('publication_owner_stopped')
            meta=self._cache(value) if value is not None else None
            if commit_guard is not None and not commit_guard():
                raise BudgetHold('publication_owner_stopped')
            self._append('finish',at,requests=list(requests),operation=operation,outcome=outcome,
                next_due=utc(next_due).isoformat(),hold=hold,cache=meta,
                **({'oauth_lifecycle':oauth_lifecycle} if oauth_lifecycle is not None else {}),
                **({'scheduling':scheduling} if scheduling is not None else {}),
                **({'processing_diagnostic':processing_diagnostic} if processing_diagnostic is not None else {}))
            return meta

    def seed_cache(self,value,now):
        with self.io.locked():
            if self.state()['cache'] is None:self._append('seed_cache',now,cache=self._cache(value))

    def retain_vic_response(self,document):
        """Preserve received bytes before admission, without publishing or charging."""
        if self.provider!='VIC' or type(document) is not sources.Document or document.envelope.provider!='VIC':
            raise StorageError('routine_cache_provider_conflict')
        compliance.require(compliance.binding('VIC'),self.compliance_controls,action='store')
        document.__post_init__()
        name='body-'+document.envelope.body_sha256+'.bin'
        with self.io.locked():
            if name in self.io.names():
                if self.io.read(name)!=document.body:raise StorageError('routine_body_integrity')
            else:self.io.write_once(name,document.body)
            # A successful flag proves readable persisted bytes, not bookkeeping.
            if sources.sha(self.io.read(name))!=document.envelope.body_sha256:
                raise StorageError('routine_body_integrity')

    @sources.validation.generation
    def load_cache(self, *, state=None):
        self._validated_vic_load=None
        state=self.state() if state is None else state
        meta=state['cache']
        self.local_replay=None
        self.expired_validation=None
        if meta is None:return None
        if self.provider=='NSW':
            from .fuelcheck_consumer import adapter
            def restore(ref):
                a=adapter.Acquisition(ref['selector'],ref['body_sha256'],
                    datetime.fromisoformat(ref['started_at']) if ref['started_at'] else None,
                    datetime.fromisoformat(ref['finished_at']) if ref['finished_at'] else None,ref['evidence'])
                raw=self.io.read('body-'+a.body_sha256+'.bin')
                return adapter.restore(ref,original_raw=raw,original_acquisition=a)
            if meta['type']=='NSW':return restore(meta['reference'])
            if meta['type']!='OneGovCombined.v1':raise StorageError('unknown_onegov_cache')
            from .onegov_combined import Bundle
            evidence={}
            for op,e in meta['evidence'].items():
                raw=self.io.read('body-'+e['body_sha256']+'.bin')
                if digest(raw)!=e['body_sha256']:raise StorageError('onegov_body_integrity')
                evidence[op]=dict(raw=raw,started_at=e['started_at'],finished_at=e['finished_at'])
            return Bundle(tuple(restore(ref) for ref in meta['references']),meta['catalogues'],evidence,meta['outcomes'])
        if self.provider=='VIC':
            if compliance.reason(compliance.binding('VIC'),self.compliance_controls,action='store'):return None
            from .vic_replay import read,read_expired_validation
            replay=read(self,state)
            expired_validation=read_expired_validation(self,state)
            if replay is not None and 'local_replay_base' not in meta:meta=replay['cache']
            if meta['type']!='VIC.Coherent.v1':raise StorageError('routine_cache_provider_conflict')
            from .vic_beta import CacheState,admit,document
            def restore_vic(items):
                result=tuple(sources.Document(self.io.read('body-'+e['body_sha256']+'.bin'),sources.Envelope.restore(e)) for e in items)
                for d in result:
                    if d.envelope.provider!='VIC':raise StorageError('routine_cache_provider_conflict')
                    document(d)
                return result
            from .vic_metadata import restore as restore_metadata
            namespace=meta.get('identity_namespace')
            if meta.get('metadata_policy') not in (None,'VIC.mutable_metadata.v1','VIC.reconciliation.v2'):
                raise StorageError('vic_metadata_policy_unknown')
            if namespace is not None:
                if type(namespace) is not str or not re.fullmatch(r'servo_saver_vic\.stations\.v1\.[0-9a-f]{64}',namespace):
                    raise StorageError('vic_metadata_namespace_invalid')
                anchor=namespace.rsplit('.',1)[-1]
                if digest(self.io.read('body-'+anchor+'.bin'))!=anchor:
                    raise StorageError('vic_metadata_namespace_invalid')
            value=CacheState(restore_vic(meta['accepted']),restore_vic(meta['pending']),
                             restore_metadata(meta.get('station_metadata',[])),namespace)
            present_bodies={d.envelope.body_sha256 for d in (*value.accepted,*value.pending)}
            for sha in {sha for record in value.metadata for sha in (record.body_sha256,record.brand_body_sha256)}-present_bodies:
                if digest(self.io.read('body-'+sha+'.bin'))!=sha:
                    raise StorageError('vic_metadata_source_integrity')
            admission={}
            snapshot=admit(value.accepted,metadata=value.metadata,identity_namespace=namespace,evidence=admission) if value.accepted else None
            if replay is not None:
                # Legacy receipts describe historical publication under the old
                # metadata rule. Exact bound sources are revalidated above.
                total=admission['eligible_observations']+admission['excluded_observations']
                if (replay['published_observations']>total or
                        meta.get('metadata_policy')=='VIC.reconciliation.v2'
                        and replay['published_observations']!=len(snapshot.rows)):
                    raise StorageError('vic_local_replay_integrity')
            if not compliance.verifies_receipt('VIC',self.compliance_controls,(*value.accepted,*value.pending),meta['compliance']):
                raise StorageError('routine_compliance_receipt_conflict')
            # The caller can consume this exact immutable generation without
            # repeating canonical admission. Every load still verifies original
            # bytes, envelopes, rights and receipt before exposing the result.
            self._validated_vic_load=(value.accepted,snapshot)
            self.local_replay=replay
            self.expired_validation=expired_validation
            return value
        if self.provider=='WA':
            if set(meta)!={'type','documents'} or meta['type']!='WA.Daily.v1':
                raise StorageError('routine_cache_provider_conflict')
            docs=tuple(sources.Document(self.io.read('body-'+e['body_sha256']+'.bin'),sources.Envelope.restore(e)) for e in meta['documents'])
            sources._documents('WA',docs)
            return docs
        if self.provider=='NT':
            if compliance.reason(compliance.binding('NT'),self.compliance_controls,action='store'):
                return None
            from .nt_snapshots import Cache
            if set(meta)!={'type','accepted','pending','compliance'} or meta['type']!='NT.Current.v1':
                raise StorageError('nt_cache_provider_conflict')
            def restore_nt(items):
                docs=tuple(sources.Document(self.io.read('body-'+e['body_sha256']+'.bin'),
                    sources.Envelope.restore(e)) for e in items)
                if any(d.envelope.provider!='NT' for d in docs):
                    raise StorageError('nt_cache_provider_conflict')
                return docs
            value=Cache(restore_nt(meta['accepted']),restore_nt(meta['pending']))
            if not compliance.verifies_receipt('NT',self.compliance_controls,(*value.accepted,*value.pending),meta['compliance']):
                raise StorageError('routine_compliance_receipt_conflict')
            return value
        if compliance.reason(compliance.binding('QLD'),self.compliance_controls,action='store'):return None
        docs=tuple(sources.Document(self.io.read('body-'+e['body_sha256']+'.bin'),sources.Envelope.restore(e)) for e in meta['documents'])
        if not compliance.verifies_receipt('QLD',self.compliance_controls,docs,meta['compliance']):raise StorageError('routine_compliance_receipt_conflict')
        return docs

    def resume(self,now):
        with self.io.locked():
            state=self.state()
            if state['pending']:
                operation='full' if self.provider=='NSW' else list(state['pending'].values())[-1]['operation']
                reserved=next((v['recovery_reservation'] for v in state['pending'].values() if 'recovery_reservation' in v),None)
                scheduling=None
                if reserved:
                    server=max((v['server_not_before'] for v in state['events'] if v['kind']=='response'
                        and v['request'] in state['pending'] and v.get('server_not_before')),default=None)
                    scheduling=dict(reserved,acquisition_outcome='transport_failure',published_members=[],
                        server_not_before=server,validation_code=None,body_sha256=None,
                        local_delay_seconds=3600,reason='operator_reviewed_uncertain_dispatch')
                self._append('finish',now,requests=list(state['pending']),operation=operation,
                    outcome='operator_reviewed_unknown_outcome_charges_retained',next_due=utc(now).isoformat(),hold=None,cache=None,
                    **({'scheduling':scheduling} if scheduling else {}))
            self._append('resume',now)
