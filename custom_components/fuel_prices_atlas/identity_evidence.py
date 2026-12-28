"""Local immutable-journal backfill for saved source aliases. Never transport."""
from datetime import UTC
from hashlib import sha256
import re
from . import provider_snapshots as sources
from .identity_registry import candidate
from .station_identity import alias


def retained(cache, identities):
    hass=getattr(cache,'hass',None)
    if hass is None:return []
    from .routine_policy import KEY
    routine=hass.data.get(KEY)
    result=[]
    for provider in ('QLD','WA'):
        wanted={alias(i):i for i in identities if i[0]==provider}
        if not wanted or cache.compliance_reason(provider,action='lookup'):continue
        evidence=[]
        store=routine.stores.get(provider) if routine else None
        if store is not None:
            state=routine.cached_states.get(provider) or store.state()
            evidence.extend((store,event.get('cache') or {}) for event in reversed(state['events']))
            evidence.append((store,{'documents':list(reversed(state.get('identity_documents',())))}))
        finite=getattr(cache.host,'stores',{}).get(provider)
        if finite is not None:
            with finite.io.locked():
                snapshots,_=finite._chain('s')
            evidence.extend((finite,event) for event in reversed(snapshots))
        seen=set()
        for store,meta in evidence:
            docs=meta.get('documents',())
            if not docs:continue
            for e in docs:
                if provider=='QLD' and (e.get('operation')!='stations' or not any(
                        i[1]=='qld_fpps.sites.v1.'+str(e.get('body_sha256')) for i in wanted.values())):
                    continue
                signature=(e.get('body_sha256'),e.get('operation'))
                if signature in seen:continue
                seen.add(signature)
                try:
                    d=sources.Document(store.io.read('body-'+e['body_sha256']+'.bin'),sources.Envelope.restore(e))
                    if provider=='QLD' and d.envelope.operation=='stations':
                        parsed=sources.validate_document('QLD',d)
                        domain='qld_fpps.sites.v1.'+d.envelope.body_sha256
                        for row in parsed.rows:
                            if not row.accepted:continue
                            raw=row.raw;sid=str(raw.get('S').value);key=alias([provider,domain,sid])
                            if key not in wanted:continue
                            point=[str(raw.get(k).value) for k in ('Lat','Lng')]
                            if None in [raw.get(k).value for k in ('Lat','Lng')]:continue
                            result.append(dict(key=[provider,domain,sid],provider=provider,native=sid,
                                address=raw.get('A').value,point=point,name=raw.get('N').value,
                                brand=None,fingerprint=sha256((provider+'\0'+domain+'\0'+sid).encode()).hexdigest(),
                                source_at=d.envelope.finished.astimezone(UTC).isoformat(),source=d.envelope.body_sha256,historical=True))
                            wanted.pop(key)
                    elif provider=='WA':
                        for row in sources.build_wa((d,)).rows:
                            c=candidate(row);key=alias(c['key'])
                            if key in wanted:
                                c['historical']=True;result.append(c);wanted.pop(key)
                except (ValueError,KeyError,TypeError,OSError):
                    # An unavailable historic alias remains unresolved, never guessed.
                    continue
            if not wanted:break
    return result


def catalogue(cache):
    """QLD reference identity exists independently of a usable fuel observation."""
    snap=getattr(cache.host,'snapshots',{}).get('QLD')
    if snap is None or not hasattr(snap,'documents') or cache.compliance_reason('QLD',action='lookup'):return []
    docs={d.envelope.operation:d for d in snap.documents}
    d=docs.get('stations')
    if d is None or d.envelope.finished is None:return []
    brands={}
    if 'brands' in docs:
        for row in sources.validate_document('QLD',docs['brands']).rows:
            if row.accepted:brands[row.raw.get('BrandId').value]=row.raw.get('Name').value
    result=[];domain='qld_fpps.sites.v1.'+d.envelope.body_sha256
    for row in sources.validate_document('QLD',d).rows:
        if not row.accepted:continue
        raw=row.raw;sid=str(raw.get('S').value)
        if any(raw.get(k).value is None for k in ('Lat','Lng')):continue
        result.append(dict(key=['QLD',domain,sid],provider='QLD',native=sid,
            address=raw.get('A').value,point=[str(raw.get(k).value) for k in ('Lat','Lng')],
            name=raw.get('N').value,brand=brands.get(raw.get('B').value),
            fingerprint=sha256(('QLD\0'+domain+'\0'+sid).encode()).hexdigest(),
            source_at=d.envelope.finished.astimezone(UTC).isoformat(),source=d.envelope.body_sha256,historical=False))
    return result
