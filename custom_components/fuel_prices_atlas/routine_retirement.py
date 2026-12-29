"""Retirement planning for supported routine cache generations."""

import re

_ROOT=re.compile(r'[0-9a-f]{64}')
_EMBEDDED_ROOT=re.compile(r'[0-9a-fA-F]{64,}')
LEGACY_CLASSIFICATION_NODE_LIMIT=1_000_000
LEGACY_CLASSIFICATION_TEXT_LIMIT=32*1024*1024

def _vic_diagnostic_roots(value):
    """Boundedly retain every hash named by failed VIC diagnostic evidence."""
    roots=set();stack=[value];visited=0;text_size=0
    while stack:
        item=stack.pop();visited+=1
        if visited>10000:return None
        if isinstance(item,dict):
            if len(item)*2+len(stack)+visited>10000:return None
            stack.extend(item.keys());stack.extend(item.values())
        elif isinstance(item,(list,tuple)):
            if len(item)+len(stack)+visited>10000:return None
            stack.extend(item)
        elif isinstance(item,str):
            text_size+=len(item)
            if text_size>1024*1024:return None
            for match in _EMBEDDED_ROOT.finditer(item):
                if len(match.group())!=64:return None
                roots.add(match.group().lower())
        elif item is not None and type(item) not in (int,float,bool):return None
    return roots

def classify_legacy_prices(provider,state,legacy_roots,*,expected_tip=None,protected_sources=None):
    """Classify only proven price-only roots from the complete cutover journal.

    Unknown shapes, active work and the work limit fail closed. Other-role
    hashes always win, including hashes repeated in otherwise price metadata.
    This is classification only; it neither grants nor performs deletion.
    """
    if provider not in ('NSW','QLD') or state.get('pending') or state.get('hold') or protected_sources is None:
        return None
    if (type(protected_sources) not in (set,frozenset) or
            len(protected_sources)>LEGACY_CLASSIFICATION_NODE_LIMIT or
            any(type(root) is not str or _ROOT.fullmatch(root) is None for root in protected_sources)):
        return None
    from .routine_sequence import EventView,numbered_events
    events=state.get('events')
    if type(expected_tip) is not int or not 0<=expected_tip<=LEGACY_CLASSIFICATION_NODE_LIMIT:return None
    if isinstance(events,EventView):
        if events.tip!=expected_tip or len(events)!=expected_tip:return None
    elif type(events) not in (list,tuple) or len(events)!=expected_tip:return None
    if (type(legacy_roots) is not list or len(legacy_roots)>LEGACY_CLASSIFICATION_NODE_LIMIT
            or any(type(root) is not str or _ROOT.fullmatch(root) is None for root in legacy_roots)):
        return None
    prices=set();other=set();visited=0;text_seen=0
    def protect_text(value):
        nonlocal text_seen
        text_seen+=len(value)
        if text_seen>LEGACY_CLASSIFICATION_TEXT_LIMIT:raise ValueError('classification_text_limit')
        for match in _EMBEDDED_ROOT.finditer(value):
            # Longer unstructured hexadecimal runs are ambiguous: do not
            # guess which overlapping root may be referenced.
            if len(match.group())!=64:raise ValueError('classification_ambiguous_hash')
            other.add(match.group().lower())
    try:
        for _,event in numbered_events(state):
            visited+=1
            if (type(event) is not dict or visited>LEGACY_CLASSIFICATION_NODE_LIMIT
                    or len(event)+visited>LEGACY_CLASSIFICATION_NODE_LIMIT):return None
            for key in event:
                if type(key) is not str:return None
                protect_text(key)
            # Failure and recovery diagnostics can retain body references that
            # never entered a cache. Any such role wins over price-only status.
            stack=[value for key,value in event.items() if key!='cache']
            while stack:
                value=stack.pop();visited+=1
                if visited>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                if type(value) in (dict,list,tuple):
                    if len(value)+len(stack)+visited>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                    if type(value) is dict:
                        for key in value:
                            if type(key) is not str:return None
                            protect_text(key)
                    stack.extend(value.values() if type(value) is dict else value)
                elif type(value) is str:protect_text(value)
            cache=event.get('cache')
            if cache is None:continue
            if type(cache) is not dict:return None
            eligible=event.get('kind')=='seed_cache' or (event.get('kind')=='finish'
                and event.get('outcome') in ('success','partial_jurisdiction_retained') and not event.get('hold'))
            allowed=set()
            if provider=='QLD':
                if cache.get('type')!='QLD' or type(cache.get('documents')) is not list:return None
                docs=cache['documents']
                if len(docs)>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                for doc in docs:
                    if type(doc) is not dict or type(doc.get('body_sha256')) is not str or _ROOT.fullmatch(doc['body_sha256']) is None:return None
                    if eligible and doc.get('operation')=='prices':allowed.add(id(doc))
                receipt=cache.get('compliance')
                if receipt is not None:
                    if type(receipt) is not dict or type(receipt.get('documents')) is not list:return None
                    if len(receipt['documents'])>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                    pairs={(doc.get('operation'),doc['body_sha256']) for doc in docs}
                    for doc in receipt['documents']:
                        if (type(doc) is not dict or type(doc.get('body_sha256')) is not str
                                or _ROOT.fullmatch(doc['body_sha256']) is None
                                or (doc.get('operation'),doc['body_sha256']) not in pairs):return None
                        if eligible and doc.get('operation')=='prices':allowed.add(id(doc))
            else:
                kind=cache.get('type')
                if kind=='NSW':refs=[cache.get('reference')]
                elif kind=='OneGovCombined.v1':
                    refs=cache.get('references')
                    if type(refs) is not list or type(cache.get('evidence')) is not dict:return None
                else:return None
                if len(refs)>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                for ref in refs:
                    if type(ref) is not dict or type(ref.get('body_sha256')) is not str or _ROOT.fullmatch(ref['body_sha256']) is None:return None
                    if eligible and ref.get('selector') in ('NSW','TAS'):allowed.add(id(ref))
                reference=cache.get('reference') if kind=='OneGovCombined.v1' else None
                if reference is not None and eligible and any(reference==ref and id(ref) in allowed for ref in refs):
                    allowed.add(id(reference))
            stack=[(cache,None,None)]
            while stack:
                value,parent,key=stack.pop();visited+=1
                if visited>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                if type(value) is dict:
                    if len(value)+len(stack)+visited>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                    for name in value:
                        if type(name) is not str:return None
                        protect_text(name)
                    stack.extend((item,value,name) for name,item in value.items())
                elif type(value) in (list,tuple):
                    if len(value)+len(stack)+visited>LEGACY_CLASSIFICATION_NODE_LIMIT:return None
                    stack.extend((item,None,None) for item in value)
                elif type(value) is str:
                    if _ROOT.fullmatch(value) and key=='body_sha256' and parent is not None and id(parent) in allowed:
                        prices.add(value)
                    else:protect_text(value)
        plan=state.get('retirement') or {}
        protected=set(protected_sources)|set(plan.get('protected',()))|set(plan.get('identity',()))|set(plan.get('released_identity',()))
        protected.update(cache_roots(state.get('cache')))
        return sorted((prices & set(legacy_roots))-other-protected)
    except (KeyError,TypeError,ValueError):
        return None


def cache_roots(cache):
    """Extract body references from known cache metadata or reject its shape."""
    if cache is None:
        return frozenset()
    kind = cache['type']
    if kind == 'NSW':
        documents = [cache['reference']]
    elif kind == 'OneGovCombined.v1':
        documents = [*cache['references'], *cache['evidence'].values(), *cache['catalogues'].values()]
    elif kind == 'QLD':
        documents = cache['documents']
    elif kind == 'NT.Current.v1':
        # The active cohort and any not-yet-published cohort are both live.
        documents = [*cache['accepted'], *cache['pending']]
    elif kind == 'VIC.Coherent.v1':
        documents = [*cache['accepted'], *cache['pending']]
        for item in cache.get('station_metadata', ()):
            documents.extend({'body_sha256':item[key]} for key in ('body_sha256','brand_body_sha256'))
        if cache.get('identity_namespace'):
            documents.append({'body_sha256':cache['identity_namespace'].rsplit('.',1)[-1]})
    else:
        raise ValueError('routine_retirement_cache_unsupported')
    roots = {document['body_sha256'] for document in documents}
    if any(not isinstance(root,str) or re.fullmatch('[0-9a-f]{64}',root) is None for root in roots):
        raise ValueError('routine_retirement_reference_invalid')
    return frozenset(roots)


def retirement_preview(provider, state, *, protected=()):
    """Return counts only. Historical station catalogues require identity review."""
    if provider not in ('NSW','QLD','NT'):
        raise ValueError('routine_retirement_provider_unsupported')
    roots = cache_roots(state['cache'])
    closed = set()
    unresolved = set()
    identity = set()
    for cycle in state['cycles']:
        cache = cycle.get('cache')
        if cache is None:
            continue
        referenced = cache_roots(cache)
        if cycle['outcome'] in ('success','partial_jurisdiction_retained') and not cycle['hold']:
            closed.update(referenced)
        else:
            unresolved.update(referenced)
        if provider == 'QLD':
            identity.update(doc['body_sha256'] for doc in cache['documents'] if doc['operation'] == 'stations')
    held = unresolved | identity | set(protected)
    candidates = closed - roots - held
    if state['pending'] or state['hold']:
        candidates.clear()
    return {'current':len(roots),'candidate':len(candidates),
            'held':len((closed | held) - roots - candidates)}


def seed_retirement(provider, state):
    """Build a durable queue from verified migration metadata once."""
    if provider not in ('NSW','QLD','NT'):
        return None
    plan={'queue':[], 'protected':[], 'identity':[]}
    prior=None
    for cycle in state['cycles']:
        if cycle.get('cache') is not None:
            plan=publication(provider,plan,prior,cycle)
            prior=cycle['cache']
    return plan


def publication(provider, plan, previous, outcome):
    """Record reference changes. Current roots always win at deletion time."""
    cache=outcome.get('cache')
    if cache is None:
        return plan
    active=cache_roots(cache)
    if provider=='VIC':
        return dict(plan,queue=sorted(set(plan['queue'])-active))
    old=cache_roots(previous)
    protected=set(plan['protected'])
    if outcome.get('hold') or outcome['outcome'] not in ('success','partial_jurisdiction_retained'):
        protected.update(active | old)
    identity=set(plan.get('identity',()))
    if provider=='QLD':
        for generation in (previous,cache):
            if generation:
                identity.update(doc['body_sha256'] for doc in generation['documents']
                                 if doc.get('operation')=='stations')
    queue=(set(plan['queue']) | (old-active))-protected-identity-active
    return dict(plan,queue=sorted(queue),protected=sorted(protected),identity=sorted(identity))


class PublicationBatch:
    """Replay a tail without repeatedly rebuilding and sorting its whole queue."""
    def __init__(self,provider,plan):
        self.provider=provider;self.plan=plan
        self.queue=set(plan['queue']);self.protected=set(plan['protected'])
        self.identity=set(plan.get('identity',()))
        self.uncertain=bool(plan.get('uncertain',False))
        self.changed=False

    def apply(self,previous,outcome,*,failure_proven=False):
        cache=outcome.get('cache')
        if self.provider=='VIC' and self.plan.get('scope')=='vic_fresh_v1':
            self.changed=True
            diagnostic=outcome.get('processing_diagnostic') or {}
            envelope=diagnostic.get('response_envelope') or {}
            root=envelope.get('body_sha256')
            bound=(diagnostic.get('original_retained') is True
                   and diagnostic.get('retention_verification')=='persistent_readback_sha256'
                   and isinstance(root,str) and _ROOT.fullmatch(root) is not None)
            accepted=(outcome.get('outcome')=='success' and not outcome.get('hold')
                      and bound and cache is not None and root in cache_roots(cache))
            if not accepted:
                # Failed or incomplete phase recording can leave an additional
                # body not named by the finish diagnostic. Do not assume a
                # single diagnostic hash exhausts its lifecycle evidence.
                referenced=_vic_diagnostic_roots(diagnostic)
                if referenced is None:self.uncertain=True
                else:self.protected.update(referenced)
                if not failure_proven:self.uncertain=True
            if cache is not None:
                active=cache_roots(cache);old=cache_roots(previous)
                if accepted:self.queue.update(old-active)
                else:self.protected.update(old | active)
                self.queue.difference_update(active)
            self.queue.difference_update(self.protected)
            return
        if cache is None:return
        first=not self.changed
        self.changed=True
        active=cache_roots(cache)
        if self.provider=='VIC':
            self.queue.difference_update(active);return
        if first:self.queue.difference_update(self.protected,self.identity)
        old=cache_roots(previous)
        added_protected=set();added_identity=set()
        if outcome.get('hold') or outcome['outcome'] not in ('success','partial_jurisdiction_retained'):
            added_protected=(active | old)-self.protected
            self.protected.update(added_protected)
        if self.provider=='QLD':
            for generation in (previous,cache):
                if generation:
                    added_identity.update(doc['body_sha256'] for doc in generation['documents']
                                          if doc.get('operation')=='stations')
            added_identity.difference_update(self.identity)
            self.identity.update(added_identity)
        self.queue.update(root for root in old-active if root not in self.protected and root not in self.identity)
        self.queue.difference_update(added_protected,added_identity,active)

    def result(self):
        if not self.changed:return self.plan
        if self.provider=='VIC':
            if self.plan.get('scope')=='vic_fresh_v1':
                return dict(self.plan,queue=sorted(self.queue),protected=sorted(self.protected),uncertain=self.uncertain)
            return dict(self.plan,queue=sorted(self.queue))
        return dict(self.plan,queue=sorted(self.queue),protected=sorted(self.protected),identity=sorted(self.identity))


def release_identity_roots(plan,active,unresolved):
    """Queue only inactive catalogue roots with no unresolved local reference."""
    if unresolved is None:
        return plan
    identity=set(plan.get('identity',()))
    released=identity-active-unresolved
    if not released:
        return plan
    return dict(plan,identity=sorted(identity-released),
                released_identity=sorted(set(plan.get('released_identity',()))|released),
                queue=sorted(set(plan['queue'])|(released-set(plan['protected']))))
