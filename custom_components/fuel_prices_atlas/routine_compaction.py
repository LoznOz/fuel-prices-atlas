"""Conservative accounting compaction over verified closed journal prefixes."""
from collections import Counter
from datetime import datetime, timedelta

from .api_usage import routine_projection
from .routine_sequence import EventView, numbered_events, reversed_events, sequence_tip

# Civil-day presentation remains accurate after a time-zone change.
HORIZON = timedelta(days=92)
IDENTITY_STAT_LIMIT = 64


def _retain_qld_identity_documents(store, identity, allowed):
    """Retain unchecked documents and bound this pass's filesystem probes."""
    documents=list(identity.values())
    if not documents:return documents
    start=getattr(store,'_identity_compaction_cursor',0)%len(documents)
    checked=min(IDENTITY_STAT_LIMIT,len(documents))
    stale=set()
    for offset in range(checked):
        document=documents[(start+offset)%len(documents)]
        root=document['body_sha256']
        if root not in allowed and not (store.path/('body-'+root+'.bin')).is_file():
            stale.add((document['operation'],root))
    next_document=documents[(start+checked)%len(documents)]
    next_key=(next_document['operation'],next_document['body_sha256'])
    kept=[];next_cursor=None
    for document in documents:
        key=(document['operation'],document['body_sha256'])
        if key in stale:continue
        if key==next_key:next_cursor=len(kept)
        kept.append(document)
    store._identity_compaction_cursor=next_cursor if next_cursor is not None else 0
    return kept


def compact_prefix(store, state, now):
    """Fold a proven superseded prefix. Leave recovery and identity roots intact.

    VIC replay receipts currently bind exact historical journal addresses.
    Its legacy authorities remain intact until those receipts can be migrated.
    """
    if state['pending'] or state['hold']:
        return state
    if store.provider=='VIC':
        replay=store.path.parent/'VIC-replay'
        active=state['cache'] or {}
        base=next((number for number,event in reversed_events(state) if event.get('cache') is not None),None)
        live_replay=base is not None and (replay/('cache-%09d.json'%base)).exists()
        if (active.get('local_replay_base') is not None or live_replay or
                (replay/'expired-validation.json').exists() and not state.get('closed_vic_validation')):
            return state
    events = tuple(numbered_events(state))
    if not events:
        return state
    recent_limit=32 if store.provider=='VIC' else 10
    recent_cycles = state['cycles'][-recent_limit:]
    if len(recent_cycles) < recent_limit:
        return state
    protected_at = datetime.fromisoformat(recent_cycles[0]['at'])
    last_operations = {}
    for i, event in events:
        if event['kind'] == 'finish':
            last_operations[event['operation']] = i
    # Retain the last published full generation, plus the entire subsequent
    # episode, and at least the last cycle for each operation.
    def establishes_anchor(event):
        if event['kind'] != 'finish' or event['outcome'] != 'success':
            return False
        cache = event.get('cache') or {}
        if store.provider == 'NSW':
            outcomes = cache.get('outcomes', {})
            return event['operation'] == 'full' and all(
                outcomes.get(member+':full', {}).get('status') == 'accepted' for member in ('NSW','TAS'))
        if store.provider == 'QLD':
            return event['operation'] == 'prices' and any(
                doc.get('operation') == 'prices' for doc in cache.get('documents', []))
        if store.provider in ('VIC','NT'):
            return (event['operation']=='prices' and cache.get('type') in ('VIC.Coherent.v1','NT.Current.v1')
                    and bool(cache.get('accepted')) and not cache.get('pending'))
        return cache.get('type') in ('WA.Operational.v1','WA.Daily.v1') and bool(cache.get('documents'))

    anchors = [i for i,event in events if establishes_anchor(event)]
    if not anchors:
        return state
    last_oauth = next((i for i,event in reversed(events) if 'oauth_lifecycle' in event),anchors[-1])
    boundary = min(anchors[-1], last_oauth, *last_operations.values())
    cutoff = min(now-HORIZON,protected_at)
    prefix = []
    safe_count = 0
    pending = set()
    vic_fresh=store.provider=='VIC' and (state.get('retirement') or {}).get('scope')=='vic_fresh_v1'
    completed=0
    for i,event in events:
        at = datetime.fromisoformat(event['at'])
        if i >= boundary or at >= cutoff:
            break
        server=event.get('server_not_before') or event.get('scheduling',{}).get('server_not_before')
        if server and datetime.fromisoformat(server)>=cutoff:
            break
        if event['kind']=='finish' and datetime.fromisoformat(event['next_due'])>=cutoff:
            break
        if event['kind']=='reserve':
            pending.add(i)
        elif event['kind']=='finish':
            if not set(event['requests'])<=pending:
                break
            pending.difference_update(event['requests'])
        prefix.append((i,event))
        if not pending and event['kind']=='finish':
            safe_count=len(prefix)
            completed+=1
            # Keep filesystem receipt checks and compaction work bounded.
            if vic_fresh and completed>=8:break
    if not safe_count:
        return state

    prefix=prefix[:safe_count]
    last=prefix[-1][0]
    raw=[v for _,v in prefix]
    prefix_ids={i for i,v in prefix if v['kind']=='reserve'}
    removed_cycles=[v for v in raw if v['kind']=='finish']
    if vic_fresh:
        from . import vic_lifecycle
        plan=dict(state['retirement']);receipts=list(plan.get('receipts',[]))
        for cycle in removed_cycles:
            diagnostic=cycle.get('processing_diagnostic') or {}
            requests=cycle.get('requests') or []
            valid=(cycle.get('outcome')=='success' and not cycle.get('hold') and len(requests)==1
                   and diagnostic.get('original_retained') is True
                   and diagnostic.get('retention_verification')=='persistent_readback_sha256')
            if valid:
                try:
                    phases=vic_lifecycle.read(store,requests[0])
                    valid=(all(name in phases for name in ('download_completed','body_persisted',
                                                           'validation_completed','publication_completed'))
                           and not any(name in phases for name in ('failure_observed','cancelled','publication_interrupted'))
                           and phases['download_completed']['envelope']==diagnostic.get('response_envelope')
                           and all(phases['validation_completed'].get(k)==diagnostic.get(k)
                                   for k in ('reason_code','accepted_records','rejected_records')))
                except (OSError,ValueError,KeyError,TypeError,RecursionError,OverflowError):valid=False
            if valid:receipts.append(requests[0])
            elif (cycle.get('outcome')!='success' and
                  vic_lifecycle.retirement_failure_proven(store,cycle)):
                pass  # Failed evidence remains retained; its root is protected.
            else:plan['uncertain']=True
        plan['receipts']=receipts
        state=dict(state,retirement=plan)
    handoffs={v['request'] for v in raw if v['kind']=='handoff'}
    archive=state.get('archived_usage')
    local_state=dict(events=EventView(last,tuple(prefix)),cycles=removed_cycles,handoffs=handoffs)
    if archive is not None:
        local_state['archived_usage']=archive
    charges=[(v.get('endpoint_operation',v['operation']),datetime.fromisoformat(v['at']))
             for _,v in prefix if v['kind']=='reserve']
    totals=routine_projection(local_state,charges,now=now,zone='UTC',operations=())
    fields=('per_operation','recorded_outcomes','processing_outcomes','transport_handoffs_recorded')
    archive_status=Counter((archive or {}).get('http_status_counts',{}))
    archive_status.update(str(v['status']) for v in raw if v['kind']=='response')
    archived=dict({field:totals[field] for field in fields},through=prefix[-1][1]['at'],
                  http_status_counts=dict(archive_status))
    retained_identity=state.get('identity_documents',[])
    if store.provider in ('QLD','WA'):
        identity={(doc['operation'],doc['body_sha256']):doc for doc in retained_identity}
        for event in raw:
            cache=event.get('cache') or {}
            if cache.get('type')=='WA.Operational.v1':
                # The slot has no historical body at the journal root.
                continue
            for doc in cache.get('documents',[]):
                if store.provider=='WA' or doc.get('operation')=='stations':
                    identity[(doc['operation'],doc['body_sha256'])]=doc
        retired=state.get('retirement') or {}
        allowed=set(retired.get('identity',())) | set(retired.get('released_identity',()))
        retained_identity=(_retain_qld_identity_documents(store,identity,allowed)
                           if store.provider=='QLD' else list(identity.values()))
    return dict(state,events=EventView(sequence_tip(state),tuple((i,v) for i,v in events if i>last)),
                identity_documents=retained_identity,
                cycles=state['cycles'][len(removed_cycles):],
                responses={i:status for i,status in state['responses'].items() if i not in prefix_ids},
                handoffs=state['handoffs']-handoffs,archived_usage=archived)
