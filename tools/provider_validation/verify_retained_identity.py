"""Opt-in private offline identity assessment. Outputs counts, never station records."""
from pathlib import Path
from hashlib import sha256
from types import SimpleNamespace
from datetime import UTC,datetime,timedelta
from copy import deepcopy
import argparse,json,zipfile
from custom_components.fuel_prices_atlas import identity_evidence,identity_registry,station_identity as m,provider_snapshots as s


def body(record):
    path=Path(record['path']);raw=path.read_bytes()
    assert sha256(raw).hexdigest()==record['container_sha256']
    if path.suffix.casefold()!='.zip':return raw
    with zipfile.ZipFile(path) as archive:
        found=[archive.read(v) for v in archive.infolist() if not v.is_dir() and v.file_size<=32*1024*1024]
    matches=[v for v in found if sha256(v).hexdigest()==record['body_sha256']]
    assert len(matches)==1
    return matches[0]


def verify(index):
    records=json.loads(Path(index).read_text(encoding='utf-8'))['records'];results=[]
    for provider in ('QLD','WA'):
        record=next(v for v in records if v['provider']==provider and ('stations' in v or 'items' in v))
        raw=body(record);now=datetime(2026,10,22,tzinfo=UTC)
        operation='stations' if provider=='QLD' else '11-today'
        document=s.Document(raw,s.Envelope(provider,operation,s.sha(raw),now,now,'trusted_transport'))
        if provider=='QLD':
            cache=SimpleNamespace(host=SimpleNamespace(snapshots={provider:SimpleNamespace(documents=[document])}),compliance_reason=lambda *a,**kw:None)
            candidates=identity_evidence.catalogue(cache)
        else:candidates=[identity_registry.candidate(row) for row in s.build_wa([document]).rows]
        state,current=m.reconcile(m.empty(),candidates,[],now.isoformat())
        unchanged,again=m.reconcile(state,candidates,[],now.isoformat())
        assert unchanged==state and again==current
        eligible=[c for c in candidates if m.alias(c['key']) in current]
        chosen=next(c for c in eligible if sum(m.same_site(c,v) for v in candidates)==1)
        ref={'id':'private-compatibility-check','identity':[*chosen['key'],'_','_']}
        state,current=m.reconcile(state,candidates,[ref],now.isoformat());uid=m.resolve(state,ref['identity'],current,ref['id'])
        updated=deepcopy(chosen);updated.update(name=chosen['name']+' [authored change]',brand='Authored changed brand',source_at=(now+timedelta(days=1)).isoformat(),source='f'*64)
        updated['key']=[provider,'authored-next-generation',chosen['native']] if provider=='QLD' else [*chosen['key'][:2],'authored-next-alias']
        updated['native']=updated['key'][2]
        next_state,latest=m.reconcile(state,[updated],[ref],(now+timedelta(days=1)).isoformat())
        assert m.resolve(next_state,updated['key'],latest)==uid and m.resolve(next_state,ref['identity'],latest,ref['id'])==uid
        m.validate(json.loads(json.dumps(next_state)))
        assert sha256(Path(record['path']).read_bytes()).hexdigest()==record['container_sha256']
        results.append(dict(provider=provider,input_records=len(candidates),persistent_records=len(state['records']),unresolved_source_aliases=len(state['issues']),unique_current_aliases=len(current),idempotent=True,authored_material_update_preserves_handle=True,original_container_unchanged=True,provider_requests=0))
    return results

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--index',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    result=verify(a.index);Path(a.output).write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))
