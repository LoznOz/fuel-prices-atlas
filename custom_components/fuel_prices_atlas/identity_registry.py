"""Owner-scoped atomic identity registry. Queries only read committed indexes."""
from .startup_observer import observed, phase, note, lock_wait, run_executor
import asyncio
import re
from copy import deepcopy
from datetime import UTC, datetime
from hashlib import sha256
import json
import os

from homeassistant.helpers.storage import Store
from . import station_identity as model

KEY = '_fpa_station_identity_v1'
MAINTENANCE_REFERENCE_LIMIT = 256
MAINTENANCE_REDIRECT_LIMIT = 64


class IdentityStore(Store):
    """Read this fixed-version registry without the large native parser arena.

    HA owns private atomic writes. Registry callers serialize access and await
    each write before readback. Malformed or newer storage is retained for
    review rather than replaced with an empty registry.
    """

    async def async_load(self):
        return await run_executor(self.hass,'identity_load',self._read_registry)

    def _read_registry(self):
        try:
            with open(self.path, 'rb') as stream:
                size = os.fstat(stream.fileno()).st_size
                if size > 64 * 1024 * 1024:
                    raise ValueError('identity_registry_capacity_requires_review')
                raw = stream.read(size + 1)
        except FileNotFoundError:
            return None
        if len(raw) != size:
            raise ValueError('identity_registry_read_changed')
        packet = json.loads(raw)
        if (type(packet) is not dict or
                set(packet) != {'version', 'minor_version', 'key', 'data'} or
                type(packet['version']) is not int or packet['version'] != self.version or
                type(packet['minor_version']) is not int or packet['minor_version'] != self.minor_version or
                packet['key'] != self.key):
            raise ValueError('identity_registry_storage_version')
        return packet['data']


def encode(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def envelope(scope,state,previous=None):
    payload=dict(schema=1,scope=scope,current=state,previous=previous)
    return dict(payload=payload,sha256=sha256(encode(payload)).hexdigest())


def checked(value,scope):
    if type(value) is not dict or set(value)!={'payload','sha256'}:
        raise ValueError('identity_registry_integrity')
    payload_bytes=encode(value['payload'])
    if sha256(payload_bytes).hexdigest()!=value['sha256']:
        raise ValueError('identity_registry_integrity')
    # The packet has exactly these two fields; its canonical size can be
    # computed without serializing the potentially large payload a second time.
    overhead=len(encode({'payload':None,'sha256':value['sha256']}))-len(encode(None))
    if len(payload_bytes)+overhead>32*1024*1024:raise ValueError('identity_registry_capacity_requires_review')
    p=value['payload']
    if type(p) is not dict or set(p)!={'schema','scope','current','previous'} or type(p['schema']) is not int or p['schema']!=1 or p['scope']!=scope or type(scope) is not str or len(scope)!=32 or any(c not in '0123456789abcdef' for c in scope):
        raise ValueError('identity_registry_scope_or_version')
    model.validate(p['current'])
    if p['previous'] is not None:model.validate(p['previous'])
    return p


def imported_record(packet,identity,reference_id):
    incoming=checked(packet,packet['payload']['scope'])['current']
    binding=incoming['bindings'].get(reference_id)
    uid=(binding['uid'] if binding and binding['alias']==model.alias(identity)
         else identity[2] if identity[1]=='fpa.identity.v1' else incoming['aliases'].get(model.alias(identity)))
    return incoming['records'].get(model.root(incoming,uid))


def candidate(row):
    meta=getattr(row,'identity_metadata',None) or {}
    end=getattr(row.envelope,'finished',getattr(row.envelope,'finished_at',None))
    if end is None:return None
    brand=meta.get('brand')
    if brand is None:
        if row.provider=='NT':brand=getattr(row.original,'brand',None)
        elif row.provider=='VIC':brand=getattr(row.station,'brand',None)
        elif row.provider=='WA' and row.original:brand=row.original[0]
    return dict(key=[row.provider,row.source_domain,row.station_code],provider=row.provider,
                native=row.station_code,address=row.source_address,
                point=meta.get('point',[str(row.location.latitude),str(row.location.longitude)]),
                name=row.station_name,brand=brand,fingerprint=row.station_fingerprint,
                source_at=datetime.fromisoformat(meta.get('source_at',end.isoformat())).astimezone(UTC).isoformat(),
                source=meta.get('source',getattr(row.envelope,'body_sha256',None)),historical=False)


class Registry:
    def __init__(self,hass,scope):
        self.hass=hass;self.scope=scope
        self.store=IdentityStore(hass,1,'fuel_prices_atlas.identity_'+scope,private=True,atomic_writes=True,
                                 serialize_in_event_loop=False)
        self.state=model.empty();self.current={};self.previous=None
        self.lock=hass.data.setdefault(KEY+'_locks',{}).setdefault(scope,asyncio.Lock());self.status='unloaded';self.closed=False
        self._legacy_cache={};self._catalog_cache=None;self.references=[];self.generation=None;self.unconfirmed=None;self.view=(self.state,self.current)
        hass.data.setdefault(KEY,{})[scope]=self

    @observed('identity_load')
    async def load(self):
        async with lock_wait(self.hass,'identity_lock',self.lock):
            try:
                raw=await self.store.async_load()
                if raw is not None:
                    p=await run_executor(self.hass,'identity_validate',checked,raw,self.scope)
                    self.state=p['current'];self.previous=p['previous']
                self.status='ready';self.view=(self.state,self.current)
            except Exception:
                self.status='identity_registry_requires_review'
                note('held_for_review')

    def key(self,identity,reference_id=None):
        state,current=self.view
        return model.consumer_key(state,identity,current,reference_id) if self.status=='ready' else (*identity[:3],identity[4])

    def info(self,identity,reference_id=None,current_record=False):
        state,current=self.view
        k=model.alias(identity)
        uid=model.resolve(state,identity,current,reference_id) if self.status=='ready' else None
        reason=(None if reference_id in state['bindings'] else state['issues'].get(k)) or state['records'].get(uid,{}).get('review_reason')
        if current_record and self.status=='ready' and k in current:
            uid=current[k]
            if reason=='legacy_episode_requires_review':reason=None
        if uid and not state['records'][uid].get('active',True) and not state['records'][uid].get('blocked'):
            reason=reason or 'station_episode_ended'
        if self.status!='ready':reason=self.status
        return dict(consumer_station_ref=uid,association_status='needs_review' if reason else 'resolved' if uid else 'untracked',
                    association_reason=reason,brand_last_reported=bool(state['records'].get(uid,{}).get('brand_source') and state['records'][uid]['brand_source']!=state['records'][uid]['source']),resolved_name=state['records'].get(uid,{}).get('name'),resolved_brand=state['records'].get(uid,{}).get('brand'),change=state['records'].get(uid,{}).get('change'))

    def _prepare(self,cache,config,archived):
        references=[dict(id=f['id'],identity=f['identity']) for f in config['favourites']]
        references.extend(dict(id='archive:'+k,identity=v['item']['identity']) for k,v in archived.items())
        self.reference_items=references
        rows=cache._rows()
        current={model.alias(c['key']):c for row in rows if (c:=candidate(row)) is not None}
        snap=cache.host.snapshots.get('QLD')
        docs=getattr(snap,'documents',())
        signature=tuple((d.envelope.operation,d.envelope.body_sha256,d.envelope.finished) for d in docs if d.envelope.operation in ('stations','brands'))
        if docs and cache.compliance_reason('QLD',action='lookup'):signature=('blocked',)
        if self._catalog_cache is None or self._catalog_cache[0]!=signature:
            from .identity_evidence import catalogue
            self._catalog_cache=(signature,catalogue(cache))
        current.update({model.alias(c['key']):c for c in self._catalog_cache[1]})
        missing=[v['identity'] for v in references if model.alias(v['identity']) not in self.state['aliases'] and model.alias(v['identity']) not in current and model.resolve(self.state,v['identity'],reference_id=v['id']) is None]
        missing.extend(v['claim']['key'] for v in self.state['pending_import'].values() if v.get('claim') and v['claim'].get('key'))
        untried=[i for i in missing if model.alias(i) not in self._legacy_cache]
        found=cache.identity_legacy_evidence(untried) if untried and hasattr(cache,'identity_legacy_evidence') else []
        for i in untried:self._legacy_cache[model.alias(i)]=None
        for c in found:self._legacy_cache[model.alias(c['key'])]=c
        legacy=[self._legacy_cache[model.alias(i)] for i in missing if self._legacy_cache.get(model.alias(i))]
        candidates=[*legacy,*current.values()]
        candidates.sort(key=lambda c:c['source_at'])
        self.latest=current
        state,index=model.reconcile(self.state,candidates,references,datetime.now(UTC).isoformat())
        for ref,pending in list(state['pending_import'].items()):
            claim=pending.get('claim')
            if not claim:continue
            proof=[c for c in candidates if c['key']==claim.get('key') and c['source']==claim.get('source') and model.same_site(c,claim)]
            if len(proof)!=1:continue
            uid=model.resolve(state,proof[0]['key'],index)
            if uid:
                state['aliases'][pending['alias']]=uid
                state['bindings'][ref]=dict(alias=pending['alias'],uid=uid)
                state['issues'].pop(pending['alias'],None)
                del state['pending_import'][ref]
                if state['revision']==self.state['revision']:state['revision']+=1
        model.validate(state)
        # Preserve the already verified VIC metadata ledger, including first load.
        hass=getattr(cache,'hass',None)
        if hass is not None:
            from .routine_policy import KEY as ROUTINE
            runtime=hass.data.get(ROUTINE)
            if runtime is not None:
                store=runtime.stores.get('VIC')
                meta=(getattr(store,'local_replay',None) or {}).get('cache') or runtime.cached_states.get('VIC',{}).get('cache') or {}
                events=meta.get('station_metadata',[])
                vic_by_native={}
                if events:
                    for c in current.values():
                        if c['provider']=='VIC':vic_by_native.setdefault(c['native'],[]).append(c)
                for event in events:
                    if not event.get('awareness'):continue
                    station_id=event['station_id']
                    if type(station_id) is not str:continue
                    for c in vic_by_native.get(station_id,()):
                        uid=index.get(model.alias(c['key']))
                        if uid and not state['records'][uid].get('change'):
                            state['records'][uid]['change']={k:event.get(k) for k in ('previous_name','current_name','previous_brand','current_brand','detected_at')}
                            if state['revision']==self.state['revision']:state['revision']+=1
        # Historical records assist migration but cannot masquerade as current rows.
        return state,{k:v for k,v in index.items() if k in current}

    def token(self,cache,config,archived):
        return (id(getattr(cache,'_row_cache',None)),tuple((k,id(v)) for k,v in cache.host.snapshots.items()),
                tuple((k,id(v)) for k,v in cache.family.datasets.items()),config['revision'],tuple(sorted(archived)))

    @observed('identity_reconcile')
    async def sync(self,cache,config,archived):
        async with lock_wait(self.hass,'identity_lock',self.lock):
            if self.closed or self.status!='ready':return
            generation=self.token(cache,config,archived)
            if generation==self.generation:
                cache.identity_registry=self;return
            self.references=[f['identity'] for f in config['favourites']]
            state,index=await run_executor(self.hass,'identity_reconcile',self._prepare,cache,config,archived)
            if self.closed or generation!=self.token(cache,config,archived):return
            if state!=self.state:
                value=await self.hass.async_add_executor_job(envelope,self.scope,state,self.state)
                if self.closed or generation!=self.token(cache,config,archived):return
                try:await self._write(value)
                except asyncio.CancelledError:raise
                except Exception:return
                if self.closed:return
                self.previous=self.state;self.state=state
            if generation!=self.token(cache,config,archived):
                self.current={};self.view=(self.state,self.current);self.generation=None;return
            self.current=index;self.view=(self.state,index);self.generation=generation
            cache.identity_registry=self

    def unresolved_qld_sources(self,config,archived):
        """Return the exact catalogue roots still needed by current local claims."""
        if self.closed or self.status!='ready' or self.generation is None:
            return None
        # Refuse a potentially large maintenance-only scan before allocating a
        # reference list. None conservatively protects all QLD catalogues; it
        # does not alter the registry or constrain normal identity lookups.
        if (len(config['favourites'])+len(archived)+len(self.state['pending_import'])
                > MAINTENANCE_REFERENCE_LIMIT):
            self._maintenance_identity_hold('reference limit')
            return None
        references=[(item['id'],item['identity']) for item in config['favourites']]
        references.extend(('archive:'+key,value['item']['identity']) for key,value in archived.items())
        unresolved=[]
        try:
            for ref,identity in references:
                if identity[0]=='QLD' and model.resolve(self.state,identity,reference_id=ref,max_hops=MAINTENANCE_REDIRECT_LIMIT) is None:
                    unresolved.append(identity)
        except model.IdentityTraversalLimit:
            self._maintenance_identity_hold('redirect limit')
            return None
        for item in self.state['pending_import'].values():
            claim=item.get('claim') or {}
            key=claim.get('key')
            if key and key[0]=='QLD':
                unresolved.append(key)
        sources=set()
        for identity in unresolved:
            match=re.fullmatch(r'qld_fpps\.sites\.v1\.([0-9a-f]{64})',identity[1])
            if match is None:
                return None
            sources.add(match[1])
        self._qld_maintenance_bound_hold=False
        return frozenset(sources)

    def vic_protected_sources(self,config,archived):
        """Bounded snapshot of hashes in saved claims and identity evidence."""
        if self.closed or self.status!='ready' or self.generation is None:
            return None
        stack=[self.state,self.previous,self.references,config,archived];roots=set();visited=0;text_bytes=0
        try:
            while stack:
                value=stack.pop();visited+=1
                if visited>100000:return None
                if isinstance(value,dict):
                    if len(value)+len(stack)+visited>100000:return None
                    stack.extend(value.keys());stack.extend(value.values())
                elif isinstance(value,(list,tuple)):
                    if len(value)+len(stack)+visited>100000:return None
                    stack.extend(value)
                elif isinstance(value,str):
                    text_bytes+=len(value)
                    if text_bytes>4*1024*1024:return None
                    for match in re.finditer(r'[0-9a-fA-F]{64,}',value):
                        if len(match.group())!=64:return None
                        roots.add(match.group().lower())
                elif value is not None and type(value) not in (int,float,bool):return None
        except (TypeError,ValueError):return None
        return frozenset(roots)

    def _maintenance_identity_hold(self,reason):
        if not getattr(self,'_qld_maintenance_bound_hold',False):
            import logging
            logging.getLogger(__name__).warning('QLD catalogue retirement deferred: identity maintenance %s reached',reason)
        self._qld_maintenance_bound_hold=True

    def export(self):
        """Only active favourite associations; no history or provider body export."""
        state=deepcopy(self.state)
        keys={model.alias(i) for i in self.references}
        ids={model.resolve(self.state,i['identity'],self.current,i['id']) for i in getattr(self,'reference_items',[]) if not i['id'].startswith('archive:')}
        ids.update(i['identity'][2] for i in getattr(self,'reference_items',[]) if i['identity'][1]=='fpa.identity.v1' and i['identity'][2] in self.state['records'])
        ids.update(v['uid'] for v in state['bindings'].values() if v['alias'] in keys)
        state['records']={k:v for k,v in state['records'].items() if k in ids}
        state['aliases']={k:v for k,v in state['aliases'].items() if k in keys and v in ids}
        state['issues']={k:v for k,v in state['issues'].items() if k in keys}
        state['bindings']={k:v for k,v in state['bindings'].items() if not k.startswith('archive:') and v['uid'] in ids and v['alias'] in keys}
        state['decisions']={k:v for k,v in state['decisions'].items() if k in keys and v in ids}
        active_ids={i['id'] for i in getattr(self,'reference_items',[]) if not i['id'].startswith('archive:')}
        state['pending_import']={k:v for k,v in state['pending_import'].items() if k in active_ids}
        return envelope(self.scope,state)

    def import_key(self,identity,packet=None,reference_id=None):
        """Portable claims never replace a local association without source evidence."""
        record=None
        if packet:
            record=imported_record(packet,identity,reference_id)
            if record:
                uid=record['uid']
                known=self.state['records'].get(uid)
                if known and known['provider']==identity[0] and known['native']==record['native'] and model.same_site(known,record):
                    return (identity[0],uid,identity[4])
                matches=[r for r in self.state['records'].values() if r['provider']==record['provider']
                         and r.get('key')==record.get('key') and r['source']==record['source'] and model.same_site(r,record)]
                if len(matches)==1:return (identity[0],matches[0]['uid'],identity[4])
                return (identity[0],'unverified-import:'+str(uid),identity[4])
        uid=model.resolve(self.state,identity,self.current,reference_id)
        return (identity[0],uid,identity[4]) if uid else (*identity[:3],identity[4])

    def import_plan(self,packet,favourites):
        state=deepcopy(self.state)
        for f in favourites:
            identity=f['identity'];resolved=self.import_key(identity,packet,f['id'])
            if len(resolved)==3 and resolved[1] in state['records']:
                uid=resolved[1]
                existing=state['bindings'].get(f['id'])
                if existing and existing['uid']!=uid:raise ValueError('identity_import_existing_binding_conflict')
                state['aliases'][model.alias(identity)]=uid
                state['bindings'][f['id']]=dict(alias=model.alias(identity),uid=uid)
            else:
                # The claim is not an association: retain it for explicit review.
                state['pending_import'][f['id']]=dict(alias=model.alias(identity),
                    source_scope=packet['payload']['scope'],
                    claim=imported_record(packet,identity,f['id']))
        return state

    @observed('identity_import')
    async def import_capsule(self,packet,favourites):
        if packet is None:return
        checked(packet,packet['payload']['scope'])
        async with lock_wait(self.hass,'identity_lock',self.lock):
            if self.closed or self.status!='ready':raise ValueError('identity_registry_unavailable')
            state=self.import_plan(packet,favourites)
            if state==self.state:return
            state['revision']+=1;model.validate(state)
            value=await self.hass.async_add_executor_job(envelope,self.scope,state,self.state)
            await self._write(value)
            if self.closed:return
            self.previous=self.state;self.state=state;self.view=(self.state,self.current);self.generation=None

    @observed('identity_write')
    async def _write(self,value):
        if await self.hass.async_add_executor_job(lambda:len(encode(value)))>32*1024*1024:
            self.status='identity_registry_capacity_requires_review'
            raise ValueError(self.status)
        if self.closed:raise ValueError('identity_registry_unavailable')
        async def commit():
            await self.store.async_save(value)
            note('commit_returned')
            with phase(self.hass,'identity_readback'):
                confirmed=await self.store.async_load()==value
                note('readback_confirmed' if confirmed else 'readback_unconfirmed')
            if not confirmed:raise ValueError('identity_registry_commit_unconfirmed')
        task=asyncio.create_task(commit())
        try:await asyncio.shield(task)
        except asyncio.CancelledError:
            try:await task
            finally:self.status='identity_registry_reload_required'
            raise
        except Exception:
            self.status='identity_registry_commit_requires_review';raise

    async def rollback(self,expected_revision):
        async with lock_wait(self.hass,'identity_lock',self.lock):
            if self.closed or self.status!='ready' or self.state['revision']!=expected_revision or self.previous is None:
                raise ValueError('identity_rollback_unavailable')
            if any(i['identity'][1]=='fpa.identity.v1' and i['identity'][2] not in self.previous['records'] for i in getattr(self,'reference_items',[])):
                raise ValueError('identity_rollback_references_new_station')
            restored=deepcopy(self.previous);restored['revision']=self.state['revision']+1
            value=await self.hass.async_add_executor_job(envelope,self.scope,restored,self.state)
            await self._write(value)
            if self.closed:return
            self.state,self.previous=restored,self.state
            self.current={};self.view=(self.state,self.current) # Keep source token; a query cannot reapply the rolled-back generation.

    def summary(self):
        impacted=sum(self.info(i['identity'],i['id'])['association_status']=='needs_review'
                     for i in getattr(self,'reference_items',[]) if not i['id'].startswith('archive:'))
        return dict(status=self.status,revision=self.state['revision'],stations=len(self.state['records']),
                    aliases=len(self.state['aliases']),unresolved=len(self.state['issues']),
                    affected_favourites=impacted,actionable_issues=int(bool(impacted or self.status!='ready')),
                    message='Station association needs review. Saved favourites and history are retained.'
                    if self.status!='ready' or self.state['issues'] else None)

    def notify(self):
        """One actionable root issue; legitimate metadata changes are informational."""
        summary=self.summary()
        active=bool(summary['actionable_issues'])
        signature=(active,self.status)
        if getattr(self,'_notification',None)==signature:return
        from homeassistant.components import persistent_notification
        key='fpa_station_identity_'+self.scope
        persistent_notification.async_dismiss(self.hass,key)
        async def update():
            try:
                from .operational_issues import manager
                await manager(self.hass).update('Station',summary,current=lambda:not self.closed and
                    self.status==summary['status'] and self.summary()['actionable_issues']==summary['actionable_issues'])
            except Exception:
                self.hass.data['_fpa_issue_diagnostic_status']='preferences_require_review'
        self.hass.async_create_task(update())
        self._notification=signature

    async def review(self,key,action,target,revision,*,confirm_location_change=False,reference_id=None):
        """Explicit admin decision over current server-owned evidence, never input metadata."""
        async with lock_wait(self.hass,'identity_lock',self.lock):
            k=model.alias(key)
            c=getattr(self,'latest',{}).get(k)
            if self.closed or self.status!='ready' or revision!=self.state['revision'] or c is None:
                raise ValueError('identity_review_changed')
            state=deepcopy(self.state)
            if action=='link':
                target=model.root(state,target)
                old=state['records'].get(target)
                if old is None or old['provider']!=c['provider']:
                    raise ValueError('identity_review_scope')
                if not model.same_site(old,c) and not confirm_location_change:
                    raise ValueError('identity_location_confirmation_required')
                if not old.get('active',True):raise ValueError('identity_episode_requires_new_favourite')
                uid=target
                previous_uid=self.current.get(k)
                if previous_uid and previous_uid!=uid:
                    previous_uid=model.root(state,previous_uid)
                    if previous_uid!=uid:state['records'][previous_uid]['redirect_to']=uid
                record={**old,'key':c['key'],'name':c['name'],'brand':c.get('brand'),'source':c['source'],'source_at':c['source_at']}
                record.pop('review_reason',None)
                if not model.same_site(old,c):
                    record.update(previous_site=dict(address=old['address'],point=old['point'],source=old['source']),
                                  address=c['address'],point=c['point'])
                if model.text(old['name'])!=model.text(c['name']) or model.text(old.get('brand'))!=model.text(c.get('brand')):
                    record['change']=dict(previous_name=old['name'],current_name=c['name'],
                        previous_brand=old.get('brand'),current_brand=c.get('brand'),
                        detected_at=datetime.now(UTC).isoformat(),source_at=c['source_at'])
            elif action=='separate':
                from uuid import uuid4
                uid=sha256(uuid4().bytes).hexdigest()
                if c['provider']=='QLD':
                    for r in state['records'].values():
                        if r['provider']=='QLD' and r['native']==c['native'] and r.get('active',True):
                            r['active']=False;r['episode_ended_at']=c['source_at'];r.pop('review_reason',None)
                record=dict(uid=uid,key=c['key'],provider=c['provider'],native=c['native'],active=True,
                            address=c['address'],point=c['point'],anchor_source=c['source'],brand_source=c['source'] if c.get('brand') is not None else None,name=c['name'],brand=c.get('brand'),
                            detected_at=datetime.now(UTC).isoformat(),source_at=c['source_at'],source=c['source'],change=None)
            else:raise ValueError('identity_review_action')
            record.pop('blocked',None)
            state['records'][uid]=record
            for other in state['records'].values():
                if other.get('redirect_to'):other['redirect_to']=model.root(state,other['uid'])
            state['decisions'][k]=uid;state['aliases'][k]=uid;state['issues'].pop(k,None)
            # Legacy references with no established episode cannot follow a split implicitly.
            if action=='separate' and any(model.alias(i)==k for i in self.references):
                state['issues'][k]='legacy_episode_requires_review'
            if reference_id is not None:
                if not any(i['id']==reference_id and i['identity'][0]==c['provider'] for i in self.reference_items):
                    raise ValueError('identity_reference_changed')
                ref=next(i for i in self.reference_items if i['id']==reference_id)
                existing=state['bindings'].get(reference_id)
                if existing and existing['uid']!=uid and not state['records'][model.root(state,existing['uid'])].get('active',True):
                    raise ValueError('identity_episode_requires_new_favourite')
                state['bindings'][reference_id]=dict(alias=model.alias(ref['identity']),uid=uid)
            state['revision']+=1;model.validate(state)
            value=await self.hass.async_add_executor_job(envelope,self.scope,state,self.state)
            await self._write(value)
            if self.closed:return
            self.previous=self.state;self.state=state
            self.current={**self.current,k:uid};self.view=(self.state,self.current);self.generation=None

    def retirement_plan(self):
        """Explicit, digest-bound disposal of ended unreferenced sidecar records only."""
        protected={model.root(self.state,u) for u in self.current.values()}
        protected.update(v['uid'] for v in self.state['bindings'].values())
        protected.update(self.state['aliases'].values())
        protected.update(self.state['decisions'].values())
        protected.update(i[2] for i in self.references if i[1]=='fpa.identity.v1')
        for r in self.state['records'].values():
            if r.get('redirect_to'):protected.add(r['redirect_to']);protected.add(r['uid'])
        # Pending imported claims and rollback data are not retired by this operation.
        retired=sorted(uid for uid,r in self.state['records'].items()
            if not r.get('active',True) and not r.get('blocked') and uid not in protected)
        plan=dict(revision=self.state['revision'],records=retired,scope=self.scope)
        return dict(**plan,digest=sha256(encode(plan)).hexdigest())

    async def retire(self,digest):
        async with lock_wait(self.hass,'identity_lock',self.lock):
            plan=self.retirement_plan()
            if self.closed or self.status!='ready' or digest!=plan['digest']:
                raise ValueError('identity_retirement_plan_changed')
            if not plan['records']:return
            state=deepcopy(self.state)
            for uid in plan['records']:del state['records'][uid]
            state['revision']+=1;model.validate(state)
            await self._write(await self.hass.async_add_executor_job(envelope,self.scope,state,self.state))
            if self.closed:return
            self.previous=self.state;self.state=state;self.view=(state,self.current);self.generation=None

    def review_options(self,text=''):
        options=[]
        for k,reason in list(self.state['issues'].items())[:20]:
            c=getattr(self,'latest',{}).get(k)
            if not c:continue
            related=[r for r in self.state['records'].values() if r['provider']==c['provider']
                     and (r['native']==c['native'] or model.same_site(r,c))]
            options.append(dict(key=c['key'],name=c['name'],address=c['address'],reason=reason,
                candidates=[dict(uid=r['uid'],name=r['name'],address=r['address'],point=r['point'],active=r.get('active',True)) for r in related[:20]]))
        missing=[dict(id=i['id'],provider=i['identity'][0]) for i in getattr(self,'reference_items',[]) if i['id'] and self.info(i['identity'],i['id'])['association_status']=='needs_review']
        matches=[dict(key=c['key'],name=c['name'],address=c['address'],uid=self.current.get(k)) for k,c in getattr(self,'latest',{}).items() if c['provider'] in ('QLD','WA') and all(t in model.text(c['name']+' '+c['address']) for t in model.text(text).split())][:20]
        return dict(revision=self.state['revision'],items=options,unresolved_favourites=missing,search_matches=matches,rollback_available=self.previous is not None,retirement=self.retirement_plan())
