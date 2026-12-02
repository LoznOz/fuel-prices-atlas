"""Read the complete private owner export; write a local reconciliation receipt.

Never import owner proposals directly into runtime text or commit raw feedback.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def reconcile(value):
    items=value['inventory']['items'];events=value['decisions']
    grouped={key:[] for key in items}
    seen=set()
    for event in sorted(events,key=lambda e:e['at']):
        if event['event'] in seen:
            raise ValueError('duplicate event identity')
        seen.add(event['event'])
        if event['id'] not in items or not all(event.get(k) for k in ('digest','revision','build','decision','at')):
            raise ValueError('incomplete or unknown decision event')
        grouped[event['id']].append(event)
    result=[]
    for key,item in sorted(items.items()):
        if key!=item['id'] or sha256(item['after'].encode()).hexdigest()!=item['digest']:
            raise ValueError('inventory content digest mismatch')
        history=grouped[key]
        applicable=[e for e in history if e['decision']!='Unreviewed']
        latest=history[-1] if history else None
        explicit=applicable[-1] if applicable else None
        result.append(dict(id=key,inventory_digest=item['digest'],
            latest=latest,latest_explicit=explicit,history=history,
            evidence_matches_current=latest['digest']==item['digest'] if latest else None,
            disposition='awaiting_owner_review' if latest and latest['decision']=='Unreviewed'
                else 'implement_or_preserve_latest_explicit' if explicit else 'preserve_unreviewed_content'))
    return dict(revision=value['revision'],items=len(items),events=len(events),reconciliation=result)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();raw=args.input.read_bytes()
    value=reconcile(json.loads(raw.decode('utf-8-sig')))
    value['input_sha256']=sha256(raw).hexdigest()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as stream:json.dump(value,stream,ensure_ascii=False,indent=2)
    print(json.dumps({key:value[key] for key in ('revision','items','events','input_sha256')}))
