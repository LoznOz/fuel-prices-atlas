"""Pure persistent station continuity and compatibility. No I/O or transport."""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
import hashlib
import json
import unicodedata
from uuid import uuid4
from math import nextafter, inf

from ._vendor.fuelpricesau.coordinate_representation import equivalent

SCHEMA = 'fpa.station-identity.v1'
PROFILES={'QLD':'native','WA':'site','NSW':'existing','TAS':'existing','VIC':'existing','NT':'existing'}


def text(value):
    return ' '.join(unicodedata.normalize('NFKC', value or '').casefold().split())


def alias(value):
    if type(value) not in (list, tuple) or len(value) < 3 or any(type(v) is not str or not v for v in value[:3]):
        raise ValueError('identity_alias_invalid')
    return json.dumps(list(value[:3]), ensure_ascii=True, separators=(',', ':'))


def point(value):
    return tuple(Decimal(v) for v in value)


def same_site(record, candidate):
    return (text(record['address']) == text(candidate['address'])
            and equivalent(point(record['point']), point(candidate['point'])))


def empty():
    return dict(schema=SCHEMA, revision=0, records={}, aliases={}, issues={}, bindings={}, decisions={}, pending_import={})


def validate(state):
    if (type(state) is not dict or set(state) != {'schema','revision','records','aliases','issues','bindings','decisions','pending_import'}
            or state['schema'] != SCHEMA or type(state['revision']) is not int or state['revision'] < 0
            or any(type(state[k]) is not dict for k in ('records','aliases','issues','bindings','decisions','pending_import'))):
        raise ValueError('identity_registry_schema')
    if len(state['records'])>20000 or any(len(state[k])>10000 for k in ('aliases','bindings','decisions','issues','pending_import')):
        raise ValueError('identity_registry_capacity_requires_review')
    allowed={'uid','provider','native','address','point','name','brand','detected_at','source_at','source','key','active','change','review_reason','blocked','redirect_to','episode_ended_at','previous_site','brand_source','anchor_source'}
    for uid, record in state['records'].items():
        if type(record) is not dict or set(record)-allowed:raise ValueError('identity_registry_record_fields')
        if (type(uid) is not str or len(uid) != 64 or any(c not in '0123456789abcdef' for c in uid)
                or type(record) is not dict or record.get('provider') not in PROFILES
                or record.get('uid') != uid or not equivalent(point(record['point']), point(record['point']))
                or any(type(record.get(k)) is not str or not 0<len(record[k])<=4096 for k in ('address','name'))):
            raise ValueError('identity_registry_record')
        if (type(record.get('native')) is not str or not 0<len(record['native'])<=256
                or type(record.get('source')) is not str or len(record['source'])!=64
                or any(c not in '0123456789abcdef' for c in record['source'])
                or type(record.get('point')) is not list or len(record['point'])!=2
                or any(type(v) is not str or len(v)>128 for v in record['point'])):
            raise ValueError('identity_registry_record')
        if (type(record.get('active')) is not bool or alias(record.get('key'))!=alias([record['provider'],*record['key'][1:]])
                or len(record['key'])!=3 or record.get('brand') is not None and (type(record['brand']) is not str or len(record['brand'])>4096)):
            raise ValueError('identity_registry_record')
        change=record.get('change')
        if change is not None:
            if (type(change) is not dict or not {'previous_name','current_name','previous_brand','current_brand','detected_at'}<=set(change)
                    or set(change)-{'previous_name','current_name','previous_brand','current_brand','detected_at','source_at'}
                    or any(v is not None and (type(v) is not str or len(v)>4096) for v in change.values())):
                raise ValueError('identity_registry_change')
            if datetime.fromisoformat(change['detected_at']).utcoffset() is None:raise ValueError('identity_registry_time')
        for key in ('detected_at','source_at'):
            if datetime.fromisoformat(record[key]).utcoffset() is None:
                raise ValueError('identity_registry_time')
    for key,reason in state['issues'].items():
        if alias(json.loads(key))!=key or type(reason) is not str or len(reason)>120:raise ValueError('identity_registry_issue')
    for ref,item in state['pending_import'].items():
        if type(ref) is not str or not 0<len(ref)<=128 or type(item) is not dict or set(item)!={'alias','source_scope','claim'} or alias(json.loads(item['alias']))!=item['alias']:
            raise ValueError('identity_registry_import')
        if item['claim'] is not None:
            test=empty();test['records'][item['claim']['uid']]=item['claim'];validate(test)
    for key, uid in state['aliases'].items():
        if alias(json.loads(key)) != key or uid not in state['records']:
            raise ValueError('identity_registry_alias')
    for name in ('aliases','decisions'):
        for key,uid in state[name].items():
            if uid not in state['records'] or json.loads(key)[0]!=state['records'][uid]['provider']:
                raise ValueError('identity_registry_scope')
    for ref,binding in state['bindings'].items():
        if (type(ref) is not str or not 0<len(ref)<=128 or type(binding) is not dict
                or set(binding)!={'alias','uid'} or binding['uid'] not in state['records']
                or alias(json.loads(binding['alias']))!=binding['alias']
                or json.loads(binding['alias'])[0]!=state['records'][binding['uid']]['provider']):
            raise ValueError('identity_registry_binding')
    for uid,record in state['records'].items():
        target=root(state,uid)
        if target not in state['records'] or state['records'][target]['provider']!=record['provider']:
            raise ValueError('identity_registry_redirect')
    return state


class IdentityTraversalLimit(ValueError):
    """A bounded maintenance-only identity lookup could not finish safely."""


def root(state,uid,*,max_hops=None):
    seen=set()
    while uid in state['records'] and state['records'][uid].get('redirect_to'):
        if uid in seen:raise ValueError('identity_alias_cycle')
        if max_hops is not None and len(seen)>=max_hops:raise IdentityTraversalLimit('identity_traversal_limit')
        seen.add(uid);uid=state['records'][uid]['redirect_to']
    return uid


def resolve(state, identity, current=None,reference_id=None,*,max_hops=None):
    key = alias(identity)
    binding=state['bindings'].get(reference_id)
    if binding and binding['alias']==key:return root(state,binding['uid'],max_hops=max_hops)
    if identity[1]=='fpa.identity.v1':
        record=state['records'].get(identity[2])
        return root(state,identity[2],max_hops=max_hops) if record and record['provider']==identity[0] else root(state,state['aliases'].get(key),max_hops=max_hops)
    if key in state['issues']:
        return None
    return root(state,(current or {}).get(key) or state['aliases'].get(key),max_hops=max_hops)


def consumer_key(state, identity, current=None,reference_id=None):
    uid = resolve(state, identity, current,reference_id)
    # Unresolved references stay scoped and cannot acquire another stream.
    return (identity[0], uid, identity[4]) if uid else (*identity[:3], identity[4])


def reconcile(prior, candidates, references, detected_at):
    """Prepare a complete immutable replacement; caller commits before publishing.

    candidates are one verified native station per current source alias. Fuel
    products/availability/prices are deliberately not identity inputs.
    """
    validate(prior)
    result = deepcopy(prior)
    records, saved = result['records'], result['aliases']
    issues, current = {}, {}
    candidates = list(candidates)
    reference_items=[v if type(v) is dict else {'id':None,'identity':v} for v in references]
    referenced = {alias(v['identity']) for v in reference_items}
    issues.update({k:v for k,v in prior['issues'].items() if k in referenced and v=='legacy_episode_requires_review'})
    ids={v['id'] for v in reference_items if v['id'] is not None}
    result['bindings']={k:v for k,v in result['bindings'].items() if k in ids}
    # Retain only referenced aliases. Old generation itself remains rollback data.
    saved = result['aliases'] = {k:v for k,v in saved.items() if k in referenced or k in result['decisions']}
    native_index={};site_index={};name_index={};occupied={}
    def cells(c):
        x,y=map(float,point(c['point']))
        for a in (x,nextafter(x,-inf),nextafter(x,inf)):
            for b in (y,nextafter(y,-inf),nextafter(y,inf)):
                yield (c['provider'],text(c['address']),a,b)
    def index_record(r):
        if r.get('redirect_to'):return
        if r.get('active',True):native_index.setdefault((r['provider'],r['native']),[]).append(r['uid'])
        if PROFILES[r['provider']]=='site':
            x,y=map(float,point(r['point']))
            site_index.setdefault((r['provider'],text(r['address']),x,y),[]).append(r['uid'])
            name_index.setdefault((r['provider'],text(r['address']),text(r['name'])),[]).append(r['uid'])
    for record in records.values():index_record(record)
    for c in candidates:
        if PROFILES[c['provider']]!='site' or c.get('historical'):continue
        x,y=map(float,point(c['point']));key=(c['provider'],text(c['address']),x,y,c['source_at'])
        signature=(text(c['name']),text(c.get('brand')))
        first,multiple=occupied.get(key,(signature,False))
        conflict=signature[0]!=first[0] or bool(signature[1] and first[1] and signature[1]!=first[1])
        occupied[key]=((first[0],first[1] or signature[1]),multiple or conflict)
    for c in candidates:
        key = alias(c['key']); provider = c['provider'];profile=PROFILES[provider]
        if not equivalent(point(c['point']), point(c['point'])) or not text(c['address']):
            issues[key] = 'identity_evidence_invalid'; continue
        if profile=='existing':
            uid = hashlib.sha256(alias(c['key']).encode()).hexdigest()
            matches = [records[uid]] if uid in records else []
        elif key in prior['decisions']:
            uid=prior['decisions'][key];matches=[records[uid]]
        elif key in prior['aliases']:
            uid = root(prior,prior['aliases'][key])
            matches = [records[uid]]
        elif profile=='native':
            matches = [records[uid] for uid in native_index.get((provider,c['native']),())]
        else:
            ids=[]
            for cell in cells(c):
                for uid in site_index.get(cell,()):
                    if uid not in ids:ids.append(uid)
                    if len(ids)>1:break
                if len(ids)>1:break
            matches=[records[uid] for uid in ids]
        if profile=='site' and not matches:
            possible=[records[uid] for uid in name_index.get((provider,text(c['address']),text(c['name'])),())[:2]]
            if possible:
                issues[key]='station_continuity_requires_review'
                for r in possible:r['review_reason']='station_continuity_requires_review'
                continue
        # Two distinguishable WA records at a common site cannot silently merge.
        signature=(text(c['name']),text(c.get('brand')))
        collocated=False
        if profile=='site' and not c.get('historical'):
            for cell in cells(c):
                first,multiple=occupied.get((*cell,c['source_at']),(signature,False))
                if multiple or first[0]!=signature[0] or first[1] and signature[1] and first[1]!=signature[1]:collocated=True;break
        if len(matches)>1 or collocated:
            issues[key] = 'station_association_ambiguous'
            for r in matches:r['review_reason']='station_association_ambiguous'
            if profile=='site' and not matches:
                blocked=c['fingerprint']
                records.setdefault(blocked,dict(uid=blocked,provider=provider,native=c['native'],
                    address=c['address'],point=list(c['point']),anchor_source=c['source'],brand_source=c['source'] if c.get('brand') is not None else None,name=c['name'],brand=c.get('brand'),
                    detected_at=detected_at,source_at=c['source_at'],source=c['source'],key=c['key'],
                    active=False,blocked=True,change=None,review_reason='station_association_ambiguous'))
                index_record(records[blocked])
            continue
        if matches and any(r.get('review_reason')=='station_association_ambiguous' for r in matches) and key not in prior['decisions']:
            issues[key]='station_association_ambiguous';continue
        if matches and not c.get('historical') and not matches[0].get('active',True):
            issues[key]='closed_station_episode_reappeared';continue
        if matches and profile in ('native','site') and not same_site(matches[0],c):
            issues[key] = 'station_continuity_requires_review'
            records[matches[0]['uid']]['review_reason']='station_continuity_requires_review'
            continue
        if matches:
            old = matches[0]; uid = old['uid']
            if c['source_at'] < old['source_at']:
                current[key] = uid
                if key in referenced: saved[key] = uid
                continue
            material = text(c['name']) != text(old['name']) or (c.get('brand') is not None and old.get('brand') is not None and text(c['brand']) != text(old['brand']))
            if material and c['source_at']==old['source_at']:
                issues[key]='metadata_order_requires_review'
                records[uid]['review_reason']='metadata_order_requires_review'
                continue
            records[uid].pop('review_reason',None)
            records[uid]['source_at']=c['source_at']
            if not material:
                records[uid].update(name=c['name'],source=c['source'],key=c['key'])
                if c.get('brand') is not None:records[uid].update(brand=c['brand'],brand_source=c['source'])
            if material:
                changed = dict(previous_name=old['name'], current_name=c['name'],
                               previous_brand=old.get('brand'),current_brand=c.get('brand'),
                               detected_at=detected_at, source_at=c['source_at'])
                # Anchor never moves by chaining neighbouring representations.
                records[uid] = {**old,'name':c['name'],'brand':c.get('brand') if c.get('brand') is not None else old.get('brand'),
                                'brand_source':c['source'] if c.get('brand') is not None else old.get('brand_source',old['source']),
                                'source_at':c['source_at'],'source':c['source'],'key':c['key'],'change':changed}
        else:
            uid = hashlib.sha256(alias(c['key']).encode()).hexdigest() if profile=='existing' else hashlib.sha256(uuid4().bytes).hexdigest()
            records[uid] = dict(uid=uid,provider=provider,native=c['native'],
                                address=c['address'],point=list(c['point']),anchor_source=c['source'],brand_source=c['source'] if c.get('brand') is not None else None,active=True,name=c['name'],brand=c.get('brand'),
                                detected_at=detected_at,source_at=c['source_at'],source=c['source'],key=c['key'],change=None)
            index_record(records[uid])
        current[key] = uid
        if key in referenced: saved[key] = uid
    for item in reference_items:
        if item['id'] is None:continue
        existing=result['bindings'].get(item['id'])
        if existing and existing['alias']==alias(item['identity']):continue
        uid=resolve(result,item['identity'],current)
        if uid:result['bindings'][item['id']]=dict(alias=alias(item['identity']),uid=uid)
    result['pending_import']={k:v for k,v in result['pending_import'].items() if k in ids and k not in result['bindings']}
    result['decisions']={k:v for k,v in result['decisions'].items() if k in referenced or k in current}
    # Missing saved source aliases are never linked merely by native-ID text.
    for key in referenced:
        if key not in saved and key not in current and resolve(result,json.loads(key),current) is None:
            issues[key] = 'legacy_station_evidence_required'
    result['issues'] = issues
    if result != prior:
        result['revision'] = prior['revision']+1
    validate(result)
    return result, current
