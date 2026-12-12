"""Read-only retirement preview for routine NSW and QLD cache generations."""

import re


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
    else:
        raise ValueError('routine_retirement_cache_unsupported')
    roots = {document['body_sha256'] for document in documents}
    if any(not isinstance(root,str) or re.fullmatch('[0-9a-f]{64}',root) is None for root in roots):
        raise ValueError('routine_retirement_reference_invalid')
    return frozenset(roots)


def retirement_preview(provider, state, *, protected=()):
    """Return counts only. Historical station catalogues require identity review."""
    if provider not in ('NSW','QLD'):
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
    if provider not in ('NSW','QLD'):
        return None
    plan={'queue':[], 'protected':[]}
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
    old=cache_roots(previous)
    protected=set(plan['protected'])
    if outcome.get('hold') or outcome['outcome'] not in ('success','partial_jurisdiction_retained'):
        protected.update(active | old)
    if provider=='QLD':
        for generation in (previous,cache):
            if generation:
                protected.update(doc['body_sha256'] for doc in generation['documents']
                                 if doc.get('operation')=='stations')
    queue=(set(plan['queue']) | (old-active))-protected-active
    return dict(queue=sorted(queue),protected=sorted(protected))
