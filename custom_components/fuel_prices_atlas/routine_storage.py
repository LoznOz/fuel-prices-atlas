"""Additive append-only operational evidence. Original test stores are read-only.

Daily private shards bound directory sizes; the hash chain spans every shard.
Reservations, handoffs, responses and outcomes remain distinct evidence.
"""
from pathlib import Path
from bisect import bisect_left
from datetime import datetime,timedelta
import logging
import hashlib
import os
import re
from .fuelcheck_storage import PrivateDirectory,encode,decode,digest,StorageError
from . import provider_snapshots as sources,provider_compliance as compliance
from .routine_sequence import CheckpointAnchor,EventView,checkpoint_bytes,numbered_events,read_checkpoint,sequence_tip
from .routine_journal import ACTIVE,BODY_RETIREMENT,FENCE,HEAD,RETIREMENT,SLOTS,TAIL_LIMIT,MAX_BYTES,Journal
from .routine_retirement import PublicationBatch,publication,seed_retirement,cache_roots,release_identity_roots
from .routine_policy import POLICIES,WINDOW,utc

_LOGGER = logging.getLogger(__name__)
_BODY_ROOT = re.compile(r'[0-9a-f]{64}')
REPLAY_SCAN_LIMIT=256
RETIRE_SCAN_LIMIT=64
RETIRE_BATCH_LIMIT=32
LEGACY_EVENT_BATCH_LIMIT=32
_LEGACY_EVENT_PROOF_IMPLEMENTED=False
MAX_LEGACY_EVENT_PROOFS=20_000
MAX_LEGACY_EVENT_BYTES=1024*1024
FRESH_INTENT='fresh-housekeeping-intent.json'


def replay_may_have_caches(path):
    """Scan only the verified private replay directory, or retain evidence."""
    directory=PrivateDirectory(path)
    try:
        pinned=directory.directory;pinned.check()
        target=pinned.fd if os.name=='posix' else pinned.path
        result=False
        with os.scandir(target) as entries:
            for index,entry in enumerate(entries):
                if index>=REPLAY_SCAN_LIMIT:result=None;break
                if entry.name.startswith('cache-') and entry.name.endswith('.json'):
                    result=True;break
        pinned.check()
        return result
    finally:directory.close()

class BudgetHold(ValueError):pass

class Store:
    def __init__(self,path,provider,account,connection,ceiling,*,create=False,seed=None,compliance_controls=None,_initial_load=None,auto_fresh=False,fresh_recovery=False):
        if provider not in POLICIES or type(ceiling) is not int or not 1<=ceiling<=POLICIES[provider]['maximum_ceiling']:
            raise StorageError('routine_scope_invalid')
        self.path=Path(path);self.provider=provider;self.compliance_controls=compliance_controls
        self.local_replay=None
        self.expired_validation=None
        self._vic_flat_lifecycle=False
        self._retirement_scan_cursor=0
        self.io=PrivateDirectory(path,create=create)
        try:self._initialize(provider,account,connection,ceiling,create,seed,_initial_load,auto_fresh,fresh_recovery)
        except BaseException:
            self.io.close();raise

    def _initialize(self,provider,account,connection,ceiling,create,seed,_initial_load,auto_fresh,fresh_recovery):
        with self.io.locked():
            names=set(self.io.names())
            expected=dict(schema='fpa.routine.origin.v1',provider=provider,account=account,connection=connection,
                ceiling=ceiling,seed=[dict(operation=op,at=utc(at).isoformat()) for op,at in (seed or ())])
            intent=None
            if FRESH_INTENT in names:
                intent=decode(self.io.read(FRESH_INTENT))
                saved=intent.get('origin') if type(intent) is dict else None
                if (type(saved) is not dict or intent!=dict(schema='fpa.routine.fresh-housekeeping.v1',origin=saved)
                    or set(saved)!=set(expected) or any(saved[k]!=expected[k] for k in ('schema','provider','account','connection'))
                    or saved['seed'] or expected['seed'] or type(saved['ceiling']) is not int or ceiling>saved['ceiling']):
                    raise StorageError('routine_fresh_intent_invalid')
            elif auto_fresh and (create or fresh_recovery) and not expected['seed'] and 'origin.json' not in names:
                if self._journal_path().exists():raise StorageError('routine_fresh_journal_ambiguous')
                if names-{'.family.lock','.fpa-checkpoint.lock','preflight.json'}:
                    raise StorageError('routine_fresh_store_ambiguous')
                intent=dict(schema='fpa.routine.fresh-housekeeping.v1',origin=expected)
                self.io.write_once(FRESH_INTENT,encode(intent))
                if decode(self.io.read(FRESH_INTENT))!=intent:raise StorageError('routine_fresh_intent_unverified')
            if 'origin.json' not in self.io.names():
                if not (create or intent is not None) or any(n not in ('.family.lock','.fpa-checkpoint.lock','preflight.json',FRESH_INTENT) for n in self.io.names()):
                    raise StorageError('original_routine_origin_missing')
                self.io.write_once('origin.json',encode(intent['origin'] if intent is not None else expected))
            self.origin=decode(self.io.read('origin.json'))
            if intent is not None and self.origin!=intent['origin']:
                raise StorageError('routine_fresh_origin_conflict')
            if (set(self.origin)!={'schema','provider','account','connection','ceiling','seed'}
                or self.origin['schema']!='fpa.routine.origin.v1' or self.origin['provider']!=provider
                or self.origin['account']!=account or self.origin['connection']!=connection):raise StorageError('routine_identity_conflict')
            if type(self.origin['ceiling']) is not int or not 1<=self.origin['ceiling']<=POLICIES[provider]['maximum_ceiling']:
                raise StorageError('routine_origin_ceiling_invalid')
            if ceiling>self.origin['ceiling']:raise StorageError('routine_authorization_cannot_expand')
            if seed is not None and self.origin['seed']!=[dict(operation=op,at=utc(at).isoformat()) for op,at in seed]:
                raise StorageError('routine_original_accounting_changed')
            self.ceiling=ceiling
            if intent is not None:self._prepare_fresh_locked()
            if provider=='VIC' and intent is not None:
                self._vic_flat_lifecycle=(self.state().get('retirement') or {}).get('scope')=='vic_fresh_v1'
            if _initial_load is not None:
                # Consume one complete replay synchronously while this original
                # private-directory lock and owner binding remain held. No replay
                # token or trusted memo survives the callback. Later reads scan
                # again, including after mutation, cancellation or replacement.
                self.ceiling=ceiling
                _initial_load(self,self.state())
                return
        self.ceiling=ceiling
        if self._has_fence() or (self._journal_path()/ACTIVE).exists():
            self.state()
        else:
            self.scan()

    def _prepare_fresh_locked(self):
        """Finish a durable, empty-store initialization before allowing dispatch."""
        path=self._journal_path()
        state=self._state([])
        state['legacy_body_roots']=[];state['legacy_retirement']={};state['legacy_event_proofs']=[]
        plan=seed_retirement(self.provider,state)
        if self.provider=='VIC':
            plan={'scope':'vic_fresh_v1','queue':[],'protected':[],'uncertain':False,'receipts':[]}
        if plan is not None:state['retirement']=plan
        empty_projection=self._checkpoint_projection(state)
        if self._has_fence():
            journal=self._open_journal()
            try:
                body=journal.body_retirement_enabled()
                if journal.has_record(ACTIVE) and body:
                    self._confirm_active(journal)
                    return
                anchor,projection,tail,_,_=journal.load()
                allowed={'origin.json',FRESH_INTENT,FENCE,'.family.lock','.fpa-checkpoint.lock','preflight.json'}
                if (set(self.io.names())-allowed or journal.retirement_enabled() or anchor.tip or tail
                    or projection!=empty_projection):
                    raise StorageError('routine_fresh_incomplete_with_data')
                if not body:journal.io.write_once(BODY_RETIREMENT,encode(journal.body_retirement_authority()))
                if not journal.body_retirement_enabled():raise StorageError('routine_v2_body_retirement_authority_unverified')
                self._confirm_active(journal)
                return
            finally:journal.close()
        if set(self.io.names())-{'origin.json',FRESH_INTENT,'.family.lock','.fpa-checkpoint.lock','preflight.json'}:
            raise StorageError('routine_fresh_store_ambiguous')
        journal=Journal(path,self.origin,create=not path.exists())
        try:
            allowed={HEAD,*SLOTS,BODY_RETIREMENT,'.family.lock','.fpa-checkpoint.lock','preflight.json',
                     *(('stage-'+name) for name in (HEAD,*SLOTS))}
            if set(journal.io.names())-allowed:raise StorageError('routine_fresh_journal_ambiguous')
            anchor=CheckpointAnchor(0,None);projection=empty_projection
            if not journal.has_record(HEAD):journal.checkpoint(anchor,projection)
            verified,stored,tail,_,_=journal.load()
            if verified!=anchor or stored!=projection or tail:raise StorageError('routine_fresh_journal_ambiguous')
            if not journal.body_retirement_enabled():journal.io.write_once(BODY_RETIREMENT,encode(journal.body_retirement_authority()))
            if not journal.body_retirement_enabled():raise StorageError('routine_v2_body_retirement_authority_unverified')
            self.io.write_once(FENCE,encode(self._fence()))
            if decode(self.io.read(FENCE))!=self._fence():raise StorageError('routine_v2_fence_unverified')
            self._confirm_active(journal)
        finally:journal.close()

    def close(self):self.io.close()

    def scan(self,*,include_proofs=False):
        events=[];previous=None;proofs=[] if include_proofs else None
        for name in sorted(self.io.names()):
            if name in ('origin.json','.family.lock','.fpa-checkpoint.lock','preflight.json',FRESH_INTENT):continue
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
                    if proofs is not None:
                        if len(proofs)<MAX_LEGACY_EVENT_PROOFS:proofs.append(previous)
                        else:proofs=None
            finally:day.close()
        return (events,previous,proofs) if include_proofs else (events,previous)

    def _append(self,kind,at,*,verify_write=False,**fields):
        at=utc(at)
        journal=self._open_journal()
        if journal is not None:
            try:
                anchor,projection,tail,_,head=journal.load()
                state=self._state(tail,base=self._restore_projection(anchor,projection))
                if kind=='reserve' and len(tail)>=TAIL_LIMIT-16:
                    raise BudgetHold('routine_v2_maintenance_required')
                if state['events'] and at<utc(datetime.fromisoformat(state['events'][-1]['at'])):
                    raise StorageError('routine_clock_conflict')
                event=dict(kind=kind,at=at.isoformat(),**fields)
                self._state(EventView(sequence_tip(state)+1,((sequence_tip(state)+1,event),)),base=state)
                self._confirm_active(journal)
                return journal.append(head,event)
            finally:
                journal.close()
        events,previous=self.scan()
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

    def _journal_path(self):
        return self.path.with_name(self.provider+'-journal-v2')

    def _has_fence(self):
        directory=getattr(self.io,'directory',None)
        exists=getattr(directory,'exists',None)
        if exists is not None:return exists(FENCE)
        if directory is None:return FENCE in self.io.names()  # Isolated test directory.
        directory.check()
        try:os.lstat(directory.path/FENCE);found=True
        except FileNotFoundError:found=False
        directory.check()
        return found

    def _open_journal(self):
        if not self._has_fence():
            if (self._journal_path()/ACTIVE).exists():
                raise StorageError('routine_v2_legacy_fence_missing')
            return None
        if decode(self.io.read(FENCE))!=self._fence():
            raise StorageError('routine_v2_fence_invalid')
        if decode(self.io.read('origin.json'))!=self.origin:
            raise StorageError('routine_original_accounting_changed')
        return Journal(self._journal_path(),self.origin)

    def _fence(self):
        return dict(schema='fpa.routine.authority.v2',origin=digest(encode(self.origin)))

    def checkpoint_activation_preview(self):
        """Read-only, provider-scoped status; no migration or retirement authority."""
        with self.io.locked():
            journal=self._open_journal()
            if journal is not None:
                try:
                    anchor,projection,tail,_,head=journal.load()
                    state=self._state(tail,base=self._restore_projection(anchor,projection))
                    active=journal.has_record(ACTIVE)
                    if active and decode(journal.io.read(ACTIVE))!=self._fence():
                        raise StorageError('routine_v2_active_unverified')
                    legacy_retirement=journal.retirement_enabled()
                    body_retirement=journal.body_retirement_enabled()
                    result=dict(provider=self.provider,state='active' if active else 'activation_incomplete',tip=head['tip'],
                                pending=len(state['pending']),hold=bool(state['hold']),
                                legacy_retirement_marker=legacy_retirement,
                                recurring_body_marker=body_retirement)
                    if not active:
                        result['eligible_to_review']=not legacy_retirement and not state['pending'] and not state['hold']
                        result['review_token']=self._incomplete_review_token(head,self._legacy_body_names())
                    else:
                        # A historical broad marker is retained as evidence, but
                        # cannot authorise automatic legacy deletion in Dev6.
                        enabled=body_retirement and 'legacy_body_roots' in state
                        result['routine_housekeeping_authorised']=enabled
                        result['eligible_to_review']=(not legacy_retirement and not enabled and 'legacy_body_roots' in state
                                                      and not state['pending'] and not state['hold'])
                        if result['eligible_to_review']:
                            result['review_token']=self._housekeeping_review_token(head,self._legacy_body_names())
                    return result
                finally:
                    journal.close()
            events,tip=self.scan()
            state=self._state(events)
            bodies=self._legacy_body_names()
            legacy_marker,recurring_marker=self._marker_state()
            # Do not report private content, account identity or raw paths.
            return dict(provider=self.provider,state='legacy',tip=len(events),
                        pending=len(state['pending']),hold=bool(state['hold']),
                        legacy_retirement_marker=legacy_marker,recurring_body_marker=recurring_marker,
                        legacy_body_count=len(bodies),
                        eligible_to_review=not legacy_marker and not state['pending'] and not state['hold'],
                        review_token=self._migration_review_token(len(events),tip,bodies))

    def _legacy_body_names(self):
        return sorted(name for name in self.io.names() if re.fullmatch(r'body-[0-9a-f]{64}\.bin',name))

    def _marker_state(self):
        # An inert prepared journal can survive an interrupted cutover.
        if not self._journal_path().exists():return False,False
        journal=Journal(self._journal_path(),self.origin)
        try:return journal.retirement_enabled(),journal.body_retirement_enabled()
        finally:journal.close()

    @staticmethod
    def _checked_legacy_event(io,name,expected,*,remove,missing_ok):
        """Verify one bounded pinned file, optionally unlinking the same leaf."""
        if os.name!='posix':raise StorageError('routine_legacy_once_unsupported')
        directory=io.directory
        if not directory.exists(name):
            if missing_ok:return False
            raise StorageError('routine_legacy_once_event_missing')
        fd=directory._open_read(name)
        try:
            before=directory._regular(fd,name)
            if before.st_size>MAX_LEGACY_EVENT_BYTES:
                raise StorageError('routine_legacy_once_event_too_large')
            checksum=hashlib.sha256();total=0
            while True:
                raw=os.read(fd,min(65536,MAX_LEGACY_EVENT_BYTES+1-total))
                if not raw:break
                total+=len(raw)
                if total>MAX_LEGACY_EVENT_BYTES:raise StorageError('routine_legacy_once_event_too_large')
                checksum.update(raw)
            after=directory._regular(fd,name)
            fields=('st_dev','st_ino','st_mode','st_uid','st_nlink','st_size','st_mtime_ns','st_ctime_ns')
            if (any(getattr(before,key)!=getattr(after,key) for key in fields)
                    or total!=before.st_size or checksum.hexdigest()!=expected):
                raise StorageError('routine_legacy_once_event_changed')
            directory.check()
            if remove:
                directory._regular(fd,name)
                os.unlink(name,dir_fd=directory.fd);os.fsync(directory.fd);directory.check()
            return True
        finally:os.close(fd)

    def _legacy_event_review(self,journal):
        """Build one bounded review while the provider writer lock is held."""
        if not journal.has_record(ACTIVE) or decode(journal.io.read(ACTIVE))!=self._fence():
            raise StorageError('routine_legacy_once_inactive')
        if journal.retirement_enabled():
            raise StorageError('routine_legacy_once_broad_marker_present')
        recurring=journal.body_retirement_enabled()
        anchor,projection,tail,_,head=journal.load()
        state=self._state(tail,base=self._restore_projection(anchor,projection))
        if state['pending'] or state['hold']:
            raise StorageError('routine_legacy_once_held')
        # Legacy events may be the only remaining evidence of which original
        # bodies were prices versus other protected source material. Until a
        # durable body-classification workflow exists, never remove those
        # events when pre-cutover bodies were present.
        if 'legacy_body_roots' not in state or state['legacy_body_roots']:
            raise StorageError('routine_legacy_once_body_classification_required')
        ranges=state.get('legacy_retirement')
        if type(ranges) is not dict or any(type(day) is not str for day in ranges):
            raise StorageError('routine_legacy_once_classification_missing')
        proofs=state.get('legacy_event_proofs')
        if (type(proofs) is not list or len(proofs)>MAX_LEGACY_EVENT_PROOFS
                or any(type(proof) is not str or _BODY_ROOT.fullmatch(proof) is None for proof in proofs)):
            raise StorageError('routine_legacy_once_event_proof_required')
        previous=0;remaining=0
        for day,bounds in sorted(ranges.items()):
            if (type(day) is not str or re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',day) is None
                    or type(bounds) is not list or len(bounds)!=2
                    or any(type(value) is not int for value in bounds)
                    or not previous<bounds[0]<=bounds[1]<=min(head['tip'],len(proofs))):
                raise StorageError('routine_legacy_once_classification_invalid')
            previous=bounds[1];remaining+=bounds[1]-bounds[0]+1
        intent=state.get('legacy_event_intent')
        if intent is not None:
            if (type(intent) is not dict or set(intent)!={'schema','day','first','last'}
                    or intent.get('schema')!='fpa.routine.legacy-event-intent.v1'
                    or type(intent.get('day')) is not str or intent['day'] not in ranges
                    or intent['day']!=min(ranges) or type(intent.get('first')) is not int
                    or type(intent.get('last')) is not int or intent['first']!=ranges[intent['day']][0]
                    or not intent['first']<=intent['last']<=ranges[intent['day']][1]
                    or intent['last']-intent['first']+1>LEGACY_EVENT_BATCH_LIMIT):
                raise StorageError('routine_legacy_once_intent_invalid')
        token=digest(encode(dict(schema='fpa.routine.legacy-event-review.v1',
            origin=journal.binding,head=head,ranges=ranges,recurring_body_marker=recurring))) if remaining else None
        first_range=ranges[min(ranges)] if remaining else None
        batch=(intent['last']-intent['first']+1 if intent is not None else
               min(LEGACY_EVENT_BATCH_LIMIT,first_range[1]-first_range[0]+1) if first_range else 0)
        if batch:
            day=intent['day'] if intent is not None else min(ranges)
            first=intent['first'] if intent is not None else first_range[0]
            directory=PrivateDirectory(self.path/day)
            try:
                for sequence in range(first,first+batch):
                    self._checked_legacy_event(directory,'e-%09d.json'%sequence,proofs[sequence-1],
                                               remove=False,missing_ok=intent is not None)
            finally:directory.close()
        return state,head,dict(provider=self.provider,category='legacy_journal_events',
            remaining_slots=remaining,batch_slots=batch,
            legacy_retirement_marker=False,recurring_body_marker=recurring,review_token=token,
            retry_intent=intent is not None)

    def legacy_event_retirement_preview(self):
        """Read-only review; slots can include files already absent after a crash."""
        with self.io.locked():
            journal=self._open_journal()
            if journal is None:raise StorageError('routine_legacy_once_inactive')
            try:return self._legacy_event_review(journal)[2]
            finally:journal.close()

    def retire_legacy_events_once(self,*,review_token):
        """Execute one freshly reviewed event batch, without a durable grant."""
        if type(review_token) is not str or re.fullmatch(r'[0-9a-f]{64}',review_token) is None:
            raise StorageError('routine_legacy_once_review_invalid')
        # Keep this prototype inoperable until the proof/intent design, body
        # classification and separately authorised operational caller are ready.
        if not _LEGACY_EVENT_PROOF_IMPLEMENTED:
            raise StorageError('routine_legacy_once_proof_required')
        with self.io.locked():
            journal=self._open_journal()
            if journal is None:raise StorageError('routine_legacy_once_inactive')
            try:
                state,head,review=self._legacy_event_review(journal)
                if review['review_token']!=review_token or not review['batch_slots']:
                    raise StorageError('routine_legacy_once_review_changed')
                intent=state.get('legacy_event_intent');fresh=intent is None
                if fresh:
                    day=min(state['legacy_retirement']);first=state['legacy_retirement'][day][0]
                    intent=dict(schema='fpa.routine.legacy-event-intent.v1',day=day,first=first,
                                last=first+review['batch_slots']-1)
                    state=dict(state,legacy_event_intent=intent)
                    journal.checkpoint(CheckpointAnchor(head['tip'],head['digest']),
                                       self._checkpoint_projection(state),previous=head)
                    state,head,review=self._legacy_event_review(journal)
                    if state.get('legacy_event_intent')!=intent:
                        raise StorageError('routine_legacy_once_intent_invalid')
                directory=PrivateDirectory(self.path/intent['day']);removed=0
                try:
                    for sequence in range(intent['first'],intent['last']+1):
                        removed+=self._checked_legacy_event(directory,'e-%09d.json'%sequence,
                            state['legacy_event_proofs'][sequence-1],remove=True,missing_ok=not fresh)
                finally:directory.close()
                ranges=state['legacy_retirement'].copy();last=ranges[intent['day']][1]
                if intent['last']==last:del ranges[intent['day']]
                else:ranges[intent['day']]=[intent['last']+1,last]
                state=dict(state,legacy_retirement=ranges);state.pop('legacy_event_intent',None)
                journal.checkpoint(CheckpointAnchor(head['tip'],head['digest']),
                                   self._checkpoint_projection(state),previous=head)
                return {'provider':self.provider,'category':'legacy_journal_events',
                        'processed_slots':review['batch_slots'],'removed_files_this_call':removed}
            finally:journal.close()

    def _migration_review_token(self,sequence,tip,bodies):
        return digest(encode(dict(schema='fpa.routine.migration-review.v1',
                                  origin=digest(encode(self.origin)),sequence=sequence,tip=tip,
                                  body_names_sha256=digest(encode(bodies)),markers=self._marker_state())))

    def _incomplete_review_token(self,head,bodies):
        return digest(encode(dict(schema='fpa.routine.migration-resume-review.v1',
                                  origin=digest(encode(self.origin)),tip=head['tip'],digest=head['digest'],
                                  body_names_sha256=digest(encode(bodies)),markers=self._marker_state())))

    def _housekeeping_review_token(self,head,bodies):
        return digest(encode(dict(schema='fpa.routine.housekeeping-review.v1',
                                  origin=digest(encode(self.origin)),tip=head['tip'],digest=head['digest'],
                                  body_names_sha256=digest(encode(bodies)),markers=self._marker_state())))

    def activate_checkpoint(self,*,review_token=None):
        """Explicit migration entry point. Never invoked by HA setup or reload."""
        with self.io.locked():
            active=self._open_journal()
            if active is not None:
                try:
                    anchor,projection,tail,_,head=active.load()
                    if review_token is not None:
                        state=self._state(tail,base=self._restore_projection(anchor,projection))
                        if (active.has_record(ACTIVE) or
                                review_token!=self._incomplete_review_token(head,self._legacy_body_names())):
                            raise StorageError('routine_migration_preview_changed')
                        if state['pending'] or state['hold'] or active.retirement_enabled():
                            raise StorageError('routine_migration_review_required')
                    self._confirm_active(active)
                    return anchor
                finally:
                    active.close()
            events,tip,proofs=self.scan(include_proofs=True)
            state=self._state(events)
            bodies=self._legacy_body_names()
            if review_token is not None:
                if (type(review_token) is not str or
                        review_token!=self._migration_review_token(len(events),tip,bodies)):
                    raise StorageError('routine_migration_preview_changed')
                if state['pending'] or state['hold'] or self._marker_state()[0]:
                    raise StorageError('routine_migration_review_required')
            anchor=CheckpointAnchor(len(events),tip)
            # Every body present at the cutover is legacy evidence, even if it
            # is not referenced by a surviving generation. A future identical
            # body hash remains protected until separate legacy authority.
            state['legacy_body_roots']=[name[5:-4] for name in bodies]
            # Encode an immutable range per legacy day, never a directory scan
            # cursor. Each range is bound to the verified migration anchor.
            ranges={}
            for sequence,event in numbered_events(state):
                stamp=utc(datetime.fromisoformat(event['at'])).date().isoformat()
                bounds=ranges.setdefault(stamp,[sequence,sequence])
                bounds[1]=sequence
            state['legacy_retirement']={day:bounds for day,bounds in ranges.items()}
            if proofs is not None:state['legacy_event_proofs']=proofs
            plan=seed_retirement(self.provider,state)
            if plan is not None:
                state['retirement']=plan
            projection=self._checkpoint_projection(state)
            if (proofs is not None and len(checkpoint_bytes(self.origin,anchor,projection,encode=encode,canonical=True))>MAX_BYTES):
                # Migration stays possible, but one-time event deletion cannot
                # proceed without separately reconstructed, verified proofs.
                del projection['legacy_event_proofs']
            path=self._journal_path()
            journal=Journal(path,self.origin,create=not path.exists())
            try:
                if not journal.has_record(HEAD):
                    journal.checkpoint(anchor,projection)
                verified_anchor,verified_projection,tail,_,head=journal.load()
                if verified_anchor!=anchor or verified_projection!=projection:
                    journal.checkpoint(anchor,projection,previous=head,refresh_prepared=True)
                    verified_anchor,verified_projection,tail,_,_=journal.load()
                if verified_anchor!=anchor or verified_projection!=projection or tail:
                    raise StorageError('routine_v2_migration_stale')
                self.io.write_once(FENCE,encode(self._fence()))
                if decode(self.io.read(FENCE))!=self._fence():
                    raise StorageError('routine_v2_fence_unverified')
                self._confirm_active(journal)
                return anchor
            finally:
                journal.close()

    def _confirm_active(self,journal):
        raw=encode(self._fence())
        if not journal.has_record(ACTIVE):
            journal.io.write_once(ACTIVE,raw)
        if journal.io.read(ACTIVE)!=raw:
            raise StorageError('routine_v2_active_unverified')

    def maintain_checkpoint(self,now,*,identity_sources=None,return_state=False):
        """Run a single pass after readiness under the provider writer lock."""
        from .routine_compaction import compact_prefix
        with self.io.locked():
            journal=self._open_journal()
            if journal is None:
                return False
            try:
                anchor,projection,tail,_,head=journal.load()
                journal.retirement_enabled()  # Validate the retained marker; it grants no deletion.
                body_retire=journal.body_retirement_enabled()
                # A historical broad marker grants no automatic legacy deletion.
                # Compaction is independent; body retirement requires the
                # separate recurring marker and verified pre-cutover roots.
                if len(tail)<32 and not body_retire:
                    return False
                state=self._state(tail,base=self._restore_projection(anchor,projection))
                if state['pending'] or state['hold']:
                    return False
                if body_retire and 'legacy_body_roots' in state:
                    if self.provider=='QLD' and state.get('retirement') is not None:
                        plan=release_identity_roots(state['retirement'],cache_roots(state['cache']),identity_sources)
                        state=dict(state,retirement=plan)
                    receipt_retired=False
                    if self.provider=='VIC':
                        try:state,receipt_retired=self._retire_vic_receipt(state)
                        except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
                            # An invalid receipt holds retirement, not the
                            # independently safe accounting checkpoint.
                            plan=state.get('retirement') or {}
                            if plan.get('scope')!='vic_fresh_v1':raise
                            state=dict(state,retirement=dict(plan,uncertain=True))
                            receipt_retired=True
                            _LOGGER.warning('VIC receipt retirement held: lifecycle evidence requires review')
                    try:
                        state,body_retired=self._retire_bodies(state,identity_sources=identity_sources,
                            extra_protected=state['legacy_body_roots'],legacy_sorted=True)
                    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
                        plan=state.get('retirement') or {}
                        if self.provider!='VIC' or plan.get('scope')!='vic_fresh_v1':raise
                        state=dict(state,retirement=dict(plan,uncertain=True))
                        body_retired=True
                        _LOGGER.warning('VIC body retirement held: original evidence requires review')
                    retired=receipt_retired or body_retired
                else:
                    retired=False
                if len(tail)<32 and not retired:
                    return False
                if self.provider=='VIC' and (self.path.parent/'VIC-replay').exists():
                    from .vic_replay import close_expired_validation
                    receipt=close_expired_validation(self,state)
                    if receipt is not None:
                        replay=self.path.parent/'VIC-replay'
                        remaining=replay_may_have_caches(replay)
                        if remaining is None and not getattr(self,'_vic_replay_scan_hold',False):
                            _LOGGER.warning('VIC replay evidence retained: bounded cache scan could not establish absence')
                        self._vic_replay_scan_hold=remaining is None
                        if remaining is not None:state=dict(state,closed_vic_validation=receipt)
                        if remaining is False:
                            root=receipt['retained_price_sha256']
                            plan=state.get('retirement') or {}
                            if plan.get('scope')=='vic_fresh_v1':
                                state['retirement']=dict(plan,queue=sorted(set(plan['queue'])-{root}),
                                                         protected=sorted(set(plan['protected'])|{root}))
                            else:
                                state['retirement']=dict(queue=sorted({root}-cache_roots(state['cache'])),protected=[])
                compacted=compact_prefix(self,state,utc(now))
                journal.checkpoint(CheckpointAnchor(head['tip'],head['digest']),
                                   self._checkpoint_projection(compacted),previous=head)
                return compacted if return_state else True
            finally:
                journal.close()

    def _retire_bodies(self,state,*,identity_sources=None,extra_protected=(),legacy_sorted=False):
        plan=state.get('retirement')
        if plan is None or not plan['queue']:
            return state,False
        if self.provider=='VIC':
            # Only a queue established on the empty fresh origin carries the
            # complete failure history. Legacy/unknown plans remain held.
            if (plan.get('scope')!='vic_fresh_v1' or plan.get('uncertain') is not False
                    or plan.get('receipts') or type(identity_sources) not in (set,frozenset)
                    or extra_protected):return state,False
            replay=self.path.parent/'VIC-replay'
            if replay.is_symlink():return state,False
            if replay.exists():
                expired=replay/'expired-validation.json'
                if expired.is_symlink() or replay_may_have_caches(replay) is not False:return state,False
                if expired.exists() and not state.get('closed_vic_validation'):return state,False
            projection=self._checkpoint_projection(state)
            projection.pop('retirement',None)
            raw=encode(projection).lower()
            if len(raw)>MAX_BYTES:return state,False
            protected=cache_roots(state['cache']) | set(plan['protected']) | set(identity_sources)
            queue=plan['queue'];start=self._retirement_scan_cursor%len(queue)
            for offset in range(min(RETIRE_SCAN_LIMIT,len(queue))):
                index=(start+offset)%len(queue);root=queue[index]
                if root in protected or root.encode('ascii') in raw:continue
                self._remove_superseded_body(root)
                remaining=queue[:index]+queue[index+1:]
                self._retirement_scan_cursor=index%len(remaining) if remaining else 0
                return dict(state,retirement=dict(plan,queue=remaining)),True
            self._retirement_scan_cursor=(start+min(RETIRE_SCAN_LIMIT,len(queue)))%len(queue)
            return state,False
        if legacy_sorted:
            # The restored legacy-root array was verified strictly sorted below.
            # Search only the bounded candidate window without copying it all.
            def legacy_contains(root):
                index=bisect_left(extra_protected,root)
                return index<len(extra_protected) and extra_protected[index]==root
        else:
            extra_protected=set(extra_protected)
            def legacy_contains(root):return root in extra_protected
        protected=cache_roots(state['cache']) | set(plan['protected']) | set(plan.get('identity',()))
        # Queue entries stay committed until the head switches. An interruption
        # after unlink is safe, and a retry treats missing bodies as completed.
        batch=[]
        documents=state.get('identity_documents',[])
        # If a catalogue appeared in a prior authorised deletion pass, still
        # recheck the latest committed local claims before touching its body.
        catalogues={d['body_sha256'] for d in documents}
        catalogues.update(plan.get('released_identity',()))
        queue=plan['queue']
        start=self._retirement_scan_cursor%len(queue)
        # Bound the Python-level candidate scan even when the queue begins with
        # a large protected legacy backlog. Rotate in memory so later new roots
        # still receive attention. Crash/restart may rescan but cannot delete a
        # protected root; the durable queue remains the source of truth.
        inspected=0
        for offset in range(min(RETIRE_SCAN_LIMIT,len(queue))):
            root=queue[(start+offset)%len(queue)]
            inspected=offset+1
            if legacy_contains(root):
                continue
            if self.provider=='QLD' and root in catalogues and (identity_sources is None or root in identity_sources):
                continue
            batch.append(root)
            if len(batch)==RETIRE_BATCH_LIMIT:
                break
        next_root=queue[(start+inspected)%len(queue)]
        if not batch:
            self._retirement_scan_cursor=(start+inspected)%len(queue)
            return state,False
        for root in batch:
            if root not in protected:
                self._remove_superseded_body(root)
        selected=set(batch);retired=selected-protected
        remaining=[];next_index=None
        for root in queue:
            if root in selected:continue
            if root==next_root:next_index=len(remaining)
            remaining.append(root)
        self._retirement_scan_cursor=next_index if next_index is not None else 0
        updated=dict(plan,queue=remaining,
                     released_identity=[root for root in plan.get('released_identity',()) if root not in selected])
        return dict(state,retirement=updated,
                    identity_documents=[d for d in documents if d['body_sha256'] not in retired]),True

    def _retire_vic_receipt(self,state):
        """Remove one verified, compacted successful flat phase receipt."""
        plan=state.get('retirement') or {};queue=plan.get('receipts',[])
        if (plan.get('scope')!='vic_fresh_v1' or plan.get('uncertain') is not False
                or not queue or os.name!='posix' or not self._vic_flat_lifecycle):
            return state,False
        replay=self.path.parent/'VIC-replay'
        if replay.is_symlink():return state,False
        if replay.exists():
            if replay_may_have_caches(replay) is not False:return state,False
            expired=replay/'expired-validation.json'
            if expired.is_symlink() or expired.exists() and not state.get('closed_vic_validation'):
                return state,False
        request=queue[0]
        if type(request) is not int or request<=0:raise StorageError('vic_receipt_retirement_invalid')
        from . import vic_lifecycle
        try:parent=PrivateDirectory(self.path.parent/'VIC-lifecycle')
        except OSError as error:raise StorageError('vic_receipt_directory_unavailable') from error
        try:
            with parent.locked():
                # The committed checkpoint proves this was a closed success.
                # Validate remaining phases; missing leaves allow crash replay.
                vic_lifecycle.read(self,request)
                for phase in vic_lifecycle._PHASES:
                    leaf=f'r-{request:09d}-'+phase.replace('_','-')+'.json'
                    self._unlink_private_artifact(parent,leaf)
        finally:parent.close()
        return dict(state,retirement=dict(plan,receipts=queue[1:])),True

    def _retire_legacy_events(self,state):
        ranges=state.get('legacy_retirement')
        if not ranges:
            return state,False
        day=min(ranges)
        first,last=ranges[day]
        if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',day) is None or not 0<first<=last:
            raise StorageError('routine_legacy_retirement_range_invalid')
        end=min(first+LEGACY_EVENT_BATCH_LIMIT-1,last)
        directory=PrivateDirectory(self.path/day)
        try:
            for sequence in range(first,end+1):
                self._unlink_private_artifact(directory,'e-%09d.json'%sequence)
        finally:
            directory.close()
        remaining=ranges.copy()
        if end==last:
            del remaining[day]
        else:
            remaining[day]=[end+1,last]
        return dict(state,legacy_retirement=remaining),True

    def _remove_superseded_body(self,root):
        if re.fullmatch('[0-9a-f]{64}',root) is None:
            raise StorageError('routine_body_retirement_root_invalid')
        name='body-'+root+'.bin'
        if self.provider!='VIC':
            self._unlink_private_artifact(self.io,name);return
        if os.name!='posix':raise StorageError('routine_body_retirement_unsupported')
        from ._private_posix import _version
        directory=self.io.directory
        if not directory.exists(name):return  # An earlier interrupted pass unlinked it.
        fd=directory._open_read(name)
        try:
            before=directory._regular(fd,name)
            if before.st_size>MAX_BYTES:raise StorageError('vic_body_retirement_size_invalid')
            digestor=hashlib.sha256();total=0
            while True:
                chunk=os.read(fd,1024*1024)
                if not chunk:break
                total+=len(chunk)
                if total>MAX_BYTES:raise StorageError('vic_body_retirement_size_invalid')
                digestor.update(chunk)
            if (_version(before)!=_version(directory._regular(fd,name)) or total!=before.st_size
                    or digestor.hexdigest()!=root):
                raise StorageError('vic_body_retirement_integrity')
            directory.check()
            os.unlink(name,dir_fd=directory.fd);os.fsync(directory.fd);directory.check()
        finally:os.close(fd)

    @staticmethod
    def _unlink_private_artifact(io,name):
        import os
        if os.name!='posix':
            raise StorageError('routine_body_retirement_unsupported')
        directory=io.directory
        if not directory.exists(name):
            return
        fd=directory._open_read(name)
        try:
            directory.check()
            directory._regular(fd,name)
            os.unlink(name,dir_fd=directory.fd)
            os.fsync(directory.fd)
        finally:
            os.close(fd)

    def authorise_retirement(self):
        """Explicit separate activation. The runtime never creates this authority."""
        with self.io.locked():
            journal=self._open_journal()
            if journal is None:
                raise StorageError('routine_v2_authority_missing')
            try:
                anchor,projection,tail,_,_=journal.load()
                state=self._state(tail,base=self._restore_projection(anchor,projection))
                if state.get('legacy_event_intent') is not None:
                    raise StorageError('routine_legacy_once_intent_pending')
                if not journal.retirement_enabled():
                    journal.io.write_once(RETIREMENT,encode(journal.retirement_authority()))
                if not journal.retirement_enabled():
                    raise StorageError('routine_v2_retirement_authority_unverified')
            finally:
                journal.close()

    def authorise_body_retirement(self,*,review_token=None):
        """Authorise recurring bodies only after legacy classification exists."""
        with self.io.locked():
            journal=self._open_journal()
            if journal is None:
                raise StorageError('routine_v2_authority_missing')
            try:
                anchor,projection,tail,_,head=journal.load()
                if not journal.has_record(ACTIVE) or decode(journal.io.read(ACTIVE))!=self._fence():
                    raise StorageError('routine_v2_active_unverified')
                state=self._state(tail,base=self._restore_projection(anchor,projection))
                if 'legacy_body_roots' not in state:
                    raise StorageError('routine_legacy_body_classification_missing')
                if state['pending'] or state['hold']:
                    raise StorageError('routine_migration_review_required')
                if (review_token is not None and review_token!=
                        self._housekeeping_review_token(head,self._legacy_body_names())):
                    raise StorageError('routine_migration_preview_changed')
                if not journal.body_retirement_enabled():
                    journal.io.write_once(BODY_RETIREMENT,encode(journal.body_retirement_authority()))
                if not journal.body_retirement_enabled():
                    raise StorageError('routine_v2_body_retirement_authority_unverified')
            finally:
                journal.close()

    def state(self):
        journal=self._open_journal()
        if journal is not None:
            try:
                anchor,projection,tail,_,_=journal.load()
                return self._state(tail,base=self._restore_projection(anchor,projection))
            finally:
                journal.close()
        events,_=self.scan()
        return self._state(events)

    def _checkpoint_projection(self,state):
        projection={key:state[key] for key in ('cache','hold','cycles')}
        projection['events']=[[i,event] for i,event in numbered_events(state)]
        projection['last_at']=state['events'][-1]['at'] if state['events'] else None
        projection['pending']={str(i):v for i,v in state['pending'].items()}
        projection['responses']={str(i):v for i,v in state['responses'].items()}
        projection['handoffs']=sorted(state['handoffs'])
        for key in ('last','last_success','next_due'):
            projection[key]={op:at.isoformat() for op,at in state[key].items()}
        for key in ('archived_usage','retirement','identity_documents','legacy_retirement','legacy_body_roots','closed_vic_validation','legacy_event_proofs','legacy_event_intent'):
            if key in state:
                projection[key]=state[key]
        return projection

    def _restore_projection(self,anchor,projection):
        required={'cache','hold','cycles','events','last_at','pending','responses',
                  'handoffs','last','last_success','next_due'}
        optional={'archived_usage','retirement','identity_documents','legacy_retirement','legacy_body_roots','closed_vic_validation','legacy_event_proofs','legacy_event_intent'}
        if not required<=projection.keys() or projection.keys()-required-optional:
            raise StorageError('routine_v2_projection_invalid')
        try:
            state=dict(projection)
            if 'legacy_body_roots' in state:
                roots=state['legacy_body_roots']
                if type(roots) is not list:raise StorageError('routine_legacy_body_classification_invalid')
                previous=None
                for root in roots:
                    if (type(root) is not str or _BODY_ROOT.fullmatch(root) is None
                            or previous is not None and root<=previous):
                        raise StorageError('routine_legacy_body_classification_invalid')
                    previous=root
            last_at=state.pop('last_at')
            events=EventView(anchor.tip,tuple((i,v) for i,v in state['events']))
            if (anchor.tip and (not events or events.numbered[-1][0]!=anchor.tip or events[-1]['at']!=last_at)
                    or not anchor.tip and last_at is not None):
                raise StorageError('routine_v2_projection_tip_invalid')
            state['events']=events
            for key in ('pending','responses'):
                original=state[key]
                restored={int(i):v for i,v in original.items()}
                if set(original)!={str(i) for i in restored} or any(not 0<i<=anchor.tip for i in restored):
                    raise StorageError('routine_v2_projection_request_invalid')
                state[key]=restored
            state['handoffs']=set(state['handoffs'])
            if any(type(i) is not int or not 0<i<=anchor.tip for i in state['handoffs']):
                raise StorageError('routine_v2_projection_handoff_invalid')
            if not state['responses'].keys()<=state['handoffs']:
                raise StorageError('routine_v2_projection_response_invalid')
            if any(events.at(i)!=event or event['kind']!='reserve' for i,event in state['pending'].items()):
                raise StorageError('routine_v2_projection_pending_invalid')
            for key in ('last','last_success','next_due'):
                state[key]={op:utc(datetime.fromisoformat(at)) for op,at in state[key].items()}
            return state
        except (AttributeError,KeyError,TypeError,ValueError) as error:
            raise StorageError('routine_v2_projection_invalid') from error

    def _state(self,events,*,base=None):
        pending={};last={};last_success={};cache=None;hold=None;next_due={}
        responses={};handoffs=set();cycles=[]
        start=0
        retirement=None;retirement_batch=None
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
            retirement=base.get('retirement')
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
                if retirement is not None and (event.get('cache') is not None or
                        self.provider=='VIC' and retirement.get('scope')=='vic_fresh_v1'):
                    if retirement_batch is None:retirement_batch=PublicationBatch(self.provider,retirement)
                    proven=False
                    if (self.provider=='VIC' and retirement.get('scope')=='vic_fresh_v1'
                            and event.get('outcome')!='success'):
                        from .vic_lifecycle import retirement_failure_proven
                        proven=retirement_failure_proven(self,event)
                    retirement_batch.apply(cache,event,failure_proven=proven)
                cycles.append(event);hold=event['hold'];next_due[event['operation']]=utc(datetime.fromisoformat(event['next_due']))
                if event.get('cache') is not None:cache=event['cache'];last_success[event['operation']]=utc(datetime.fromisoformat(event['at']))
            elif kind=='seed_cache':
                if cache is not None:raise StorageError('routine_seed_cannot_replace_cache')
                cache=event['cache']
            elif kind=='resume':
                if pending:raise StorageError('uncertain_dispatch_requires_review')
                hold=None
            else:
                raise StorageError('routine_event_invalid')
        if base is not None:
            events=EventView(previous,tuple(numbered_events(base))+events.numbered)
        state=dict(events=events,pending=pending,last=last,last_success=last_success,cache=cache,
            hold=hold,next_due=next_due,handoffs=handoffs,responses=responses,cycles=cycles)
        # Checkpoints prepared by an earlier Dev6 iteration did not seed NT's
        # retirement queue. Reconstruct it only when the cutover classification
        # exists; pre-cutover bodies remain protected by the normal authority.
        if retirement is None and self.provider=='NT' and base is not None and 'legacy_body_roots' in base:
            retirement=seed_retirement('NT',state)
        if retirement is not None:
            state['retirement']=retirement_batch.result() if retirement_batch is not None else retirement
        if base is not None:
            for key in ('archived_usage','identity_documents','legacy_retirement','legacy_body_roots','closed_vic_validation','legacy_event_proofs','legacy_event_intent'):
                if key in base:
                    state[key]=base[key]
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
            raw=checkpoint_bytes(self.origin,anchor,projection,encode=encode,canonical=True)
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
            state=self.state()
            plan=state.get('retirement')
            if plan is None:
                return retirement_preview(self.provider,state,protected=protected)
            current=cache_roots(state['cache'])
            held=(set(plan['protected'])|set(plan.get('identity',()))|set(protected))-current
            queued=set(plan['queue'])-current
            candidates=queued-held
            if state['pending'] or state['hold']:
                held.update(queued)
                candidates.clear()
            return {'current':len(current),'candidate':len(candidates),'held':len(held)}

    def charges(self):
        if self._has_fence() or (self._journal_path()/ACTIVE).exists():
            return self._charges(self.state()['events'])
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
            archive=state.get('archived_usage')
            if archive is not None and datetime.fromisoformat(archive['through'])>=now-timedelta(days=92):
                raise BudgetHold('routine_compacted_clock_untrusted')
            # state() already verified the complete journal under this same
            # lock. Replaying it again here adds no newer authorised event.
            charges=self._charges(state['events'])
            guard=getattr(self,'dispatch_guard',None)
            scheduling=guard(operation,now,state,charges) if guard is not None else None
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

    def handoff_latest(self,at):
        """Select and record the pending request from one verified locked state."""
        with self.io.locked():
            state=self.state()
            if not state['pending']:raise ValueError('routine_reservation_required')
            request=max(state['pending'])
            if request in state['handoffs']:raise StorageError('routine_handoff_conflict')
            self._append('handoff',at,request=request,
                verify_write='transport_guard' in state['pending'][request])
            return request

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
                compliance.require_legacy_store([d.acquisition.selector for d in value.datasets])
                docs=[(d.raw_source,d.acquisition.body_sha256) for d in value.datasets]
                docs.extend((e['raw'],digest(e['raw'])) for e in value.evidence.values())
                meta=dict(type='OneGovCombined.v1',references=[adapter.checkpoint(d) for d in value.datasets],
                    catalogues=value.references,outcomes=value.outcomes,
                    reference=next((adapter.checkpoint(d) for d in value.datasets if d.acquisition.selector=='NSW'),None),
                    evidence={op:dict(body_sha256=digest(e['raw']),started_at=e['started_at'],finished_at=e['finished_at']) for op,e in value.evidence.items()})
            else:
                compliance.require_legacy_store([value.acquisition.selector])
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
            # Production private directories can check one fixed leaf without
            # enumerating an increasingly large provider directory. The
            # fallback is for isolated legacy test directory adapters only.
            exists=getattr(self.io,'exists',None)
            present=exists(name) if callable(exists) else name in self.io.names()
            if present:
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

    def authorise_manual_recovery(self,now,reviewed_validation=(),reviewed_authentication=(),reviewed_processing=(),previous_state=None):
        """Record one user grant, or return the existing unconsumed grant."""
        from . import manual_recovery as manual
        if previous_state is not None and (type(previous_state) is not str or previous_state not in manual.PRIOR_STATES):
            raise StorageError('manual_previous_state_invalid')
        with self.io.locked():
            state=self.state()
            if reviewed_validation and list(reviewed_validation)!=manual.validation_requests(state,self.provider):
                raise StorageError('manual_validation_review_changed')
            if reviewed_authentication and list(reviewed_authentication)!=manual.authentication_requests(state,self.provider):
                raise StorageError('manual_authentication_review_changed')
            if reviewed_processing and list(reviewed_processing)!=manual.processing_requests(state,self.provider):
                raise StorageError('manual_processing_review_changed')
            if not manual.eligible(state,self.provider,reviewed_validation,reviewed_authentication,reviewed_processing):
                raise StorageError('manual_recovery_not_eligible')
            current=manual.inspect(state,self.provider)
            if current['grant'] is not None and current['reservation'] is None:
                if current['reviewed_validation']!=list(reviewed_validation) or current['reviewed_authentication']!=list(reviewed_authentication) or current['reviewed_processing']!=list(reviewed_processing):
                    raise StorageError('manual_validation_review_changed')
                return current['grant'],False
            record={'schema':manual.SCHEMA,'episode':current['episode']}
            if reviewed_validation:record['reviewed_validation']=list(reviewed_validation)
            if reviewed_authentication:record['reviewed_authentication']=list(reviewed_authentication)
            if reviewed_processing:record['reviewed_processing']=list(reviewed_processing)
            if previous_state is not None:record['previous_state']=previous_state
            grant=self._append('resume',now,manual_recovery=record)
            return grant,True
