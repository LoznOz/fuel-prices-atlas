"""Authored populated routine/owner setup on real Core, never operational stores.

The existing disk-directory fixture and pre-seeded Installation are explicit
private-I/O/provisioning seams. --full-component executes actual Core component,
entry manager and sensor platforms. Default mode instead collects FPA entities.
Neither mode measures cold HA bootstrap, POSIX guards or physical HAOS storage.
"""
import argparse
import ast
import asyncio
from collections import Counter
from copy import deepcopy
from datetime import UTC,datetime,timedelta
from hashlib import sha256
import importlib
import json
import logging
from pathlib import Path
import socket
import shutil
import sys
import time
import subprocess
from types import MappingProxyType,SimpleNamespace

HARNESS=Path(__file__).resolve().parents[2]


def initialise(source):
    source=Path(source).resolve(strict=True)
    sys.path.insert(0,str(source));sys.path.insert(0,str(source/'custom_components/fuel_prices_atlas/_vendor'))
    # Actual asyncio/Core remain usable; only non-loopback networking is denied.
    from ipaddress import ip_address
    connect,connect_ex,lookup=socket.socket.connect,socket.socket.connect_ex,socket.getaddrinfo
    def local(host):
        try:return host=='localhost' or ip_address(host).is_loopback
        except ValueError:return False
    def guarded(self,address):
        if isinstance(address,tuple) and not local(address[0]):raise OSError('Offline restore benchmark')
        return connect(self,address)
    def dns(host,*a,**k):
        if host is not None and not local(host):raise OSError('Offline restore benchmark DNS')
        return lookup(host,*a,**k)
    def guarded_ex(self,address):
        if isinstance(address,tuple) and not local(address[0]):raise OSError('Offline restore benchmark')
        return connect_ex(self,address)
    socket.socket.connect=guarded;socket.socket.connect_ex=guarded_ex;socket.getaddrinfo=dns
    import custom_components.fuel_prices_atlas as component
    from custom_components.fuel_prices_atlas import routine_storage as storage,admission_storage as sidecar
    from custom_components.fuel_prices_atlas import fuelcheck_storage
    from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory
    counts=Counter()
    class Counted(DiskDirectory):
        def read(self,name):
            raw=super().read(name);counts['reads']+=1;counts['bytes']+=len(raw)
            provider=next((p for p in ('NSW','VIC','NT') if p in self.path.parts),'shared')
            counts[provider+'_reads']+=1;counts[provider+'_bytes']+=len(raw)
            if name.startswith('e-'):counts['event_reads']+=1
            if name.startswith('attempt-'):counts['sidecar_reads']+=1
            return raw
        def names(self):counts['enumerations']+=1;return super().names()
        def remove(self,name):(self.path/name).unlink()
        def replace(self,stage,name):(self.path/stage).replace(self.path/name)
    storage.PrivateDirectory=Counted;sidecar.Directory=Counted;fuelcheck_storage.PrivateDirectory=Counted
    return source,component,counts


def authored_documents(source,stations,nt_outlets,now):
    from custom_components.fuel_prices_atlas import provider_snapshots as sources,nt_snapshots as nt,onegov_combined as combined
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import adapter
    def extract(path,names,scope):
        tree=ast.parse(path.read_text(encoding='utf-8'))
        nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
        exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),scope)
        return scope
    scope=extract(source/'tools/fpa_vic_01_investigation/test_brand_conflict.py',{'documents'},
        dict(deepcopy=deepcopy,json=json,sources=sources,NOW=now))
    vic=scope['documents'](stations)
    # Keep the authored generator's structure while making its source timestamps
    # relevant to this fixed comparison anchor (the original fixture is historical).
    stamp=(now-timedelta(hours=25)).isoformat().replace('+00:00','Z')
    def current(value):
        if type(value) is dict:return {k:(stamp if k=='updatedAt' else current(v)) for k,v in value.items()}
        if type(value) is list:return [current(v) for v in value]
        return value
    refreshed=[]
    for document in vic:
        body=json.dumps(current(json.loads(document.body))).encode()
        refreshed.append(sources.Document(body,sources.Envelope('VIC',document.envelope.operation,sources.sha(body),now,now,'trusted_transport')))
    vic=tuple(refreshed)
    datasets=[];original_rows=dict(stations=[],prices=[])
    for state in ('NSW','TAS'):
        body=json.dumps({'stations':[dict(code=str(i),name=f'Authored {state} {i}',address='Authored Street',state=state,
            location=dict(latitude=-33 if state=='NSW' else -42,longitude=151 if state=='NSW' else 147)) for i in range(stations)],
            'prices':[dict(stationcode=str(i),fueltype=fuel,price=165.9,lastupdated=(now-timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'),state=state)
                      for i in range(stations) for fuel in ('U91','P95','DL','PDL')]}).encode()
        datasets.append(adapter.build_dataset(body,adapter.Acquisition(state,sources.sha(body),now,now,'trusted_transport')))
        for field,rows in json.loads(body).items():original_rows[field].extend(rows)
    original=combined.encode(original_rows).encode()
    bundle=combined.Bundle(tuple(datasets),evidence={'full':dict(raw=original,started_at=now.isoformat(),finished_at=now.isoformat())})
    scope=extract(source/'tools/fpa_dev72/test_myfuel_nt.py',{'reference','outlets','price_rows','wire'},dict(json=json,NATIVE_FUEL=('U91','Unleaded 91')))
    raw=scope['wire'](scope['reference'](nt_outlets))
    docs=[sources.Document(raw,sources.Envelope('NT','reference',sources.sha(raw),now,now,'trusted_transport'))]
    for i in range(0,nt_outlets,10):
        raw=scope['wire'](scope['price_rows'](tuple(f'{j:05d}' for j in range(i,min(i+10,nt_outlets)))))
        start=now+timedelta(seconds=i//10+1)
        docs.append(sources.Document(raw,sources.Envelope('NT','prices',sources.sha(raw),start,start+timedelta(seconds=1),'trusted_transport')))
    return {'VIC':vic,'NSW':bundle,'NT':nt.Cache(tuple(docs))}


async def seed(hass,source,stations,journal_events,nt_outlets,now,interrupted=False):
    """Reusable authored fixture hook; root native boot may reuse this exact data.

    Must run before production routine restore. Registration/configuration setup
    is a fixture seam; real Host and accounting/cache parsing remain unchanged.
    """
    from homeassistant.config_entries import ConfigEntry
    from custom_components.fuel_prices_atlas import data,local_installation as local,provider_runtime as providers
    from custom_components.fuel_prices_atlas import routine_policy as policy,routine_storage as storage
    from custom_components.fuel_prices_atlas import provider_compliance as compliance,fuelcheck_consumer as family
    from custom_components.fuel_prices_atlas import fuelcheck_connection,nt_runtime,admission_diagnostics as diagnostic,admission_storage as sidecar
    from custom_components.fuel_prices_atlas.vic_beta import CacheState
    owner_user=await hass.auth.async_get_owner()
    if owner_user is None:owner_user=await hass.auth.async_create_user('Synthetic benchmark owner')
    owner_id=owner_user.id
    definitions=(fuelcheck_connection.DEFINITION,*providers.DEFINITIONS,nt_runtime.DEFINITION)
    data.runtime(hass).definitions=definitions
    def entry(kind,identifier,values,options):
        value=ConfigEntry(data=dict(kind=kind,schema_version=1,**values),options=options,
            domain='fuel_prices_atlas',title='Synthetic '+kind,source='user',entry_id=identifier,
            unique_id=identifier,version=1,minor_version=1,discovery_keys=MappingProxyType({}),subentries_data=None)
        hass.config_entries._entries[identifier]=value
        return value
    owner=entry('owner','authored-owner',{'resource_id':'1'*32},{family.OPTION:{'version':1,'enabled':True}})
    controls={};entries={}
    for index,p in enumerate(('NSW','VIC','NT'),2):
        definition=next(d for d in definitions if d.service==policy.POLICIES[p]['service'])
        values=dict(service=definition.service,connection_id=str(index)*32,
            account_id='authored-'+p,credentials={f:'SYNTHETIC-ONLY' for f in definition.credential_fields})
        pid=compliance.binding(p)
        review=compliance.acknowledged_review(pid,SimpleNamespace(data=values),owner_id,now=now) if pid else None
        if review:review['controls']['review_reference']='HA options acknowledgement '+str(index)*32
        options={policy.OPTION:policy.defaults(p)}
        if review:options[compliance.REVIEW_OPTION]=review
        value=entry('provider','authored-'+p,values,options)
        controls[p]=review['controls'] if review else {}
        entries[p]=value
    options={p:{'enabled':False,'compliance':controls.get('NSW' if p=='TAS' else p,{})} for p in ('NSW','TAS','QLD','VIC','WA','NT')}
    installation=local.Installation(hass,Path(hass.config.path('.storage','authored-private')), {p:'authored-'+p for p in options},options)
    hass.data[local.KEY]=installation;hass.data[providers.HOST]=local.PendingProviders(codes=('QLD','VIC','WA','NT'))
    hass.data[providers.HOST].compliance_options={p:controls[p] for p in ('VIC','NT')}
    data.runtime(hass).validator=installation.save_credentials
    hass.data[family.FACTORY]=installation.source
    values=authored_documents(source,stations,nt_outlets,now)
    fixture_hashes={}
    for p,value in values.items():
        path=Path(hass.config.path('.storage','fuel_prices_au_routine_v1',p));path.parent.mkdir(exist_ok=True)
        store=storage.Store(path,p,entries[p].data['account_id'],entries[p].data['connection_id'],policy.POLICIES[p]['default_ceiling'],
            create=True,seed=(),compliance_controls=controls[p])
        if p=='VIC':value=CacheState(value)
        meta=store._cache(value);store.close()
        day=path/(now-timedelta(days=40)).date().isoformat();day.mkdir()
        previous=None;events=[];at=now-timedelta(days=40)
        for cycle in range(max(1,journal_events//4)):
            request=len(events)+1;operation='full' if p=='NSW' else 'prices'
            events.extend([dict(kind='reserve',at=at.isoformat(),operation=operation),dict(kind='handoff',at=at.isoformat(),request=request),
                dict(kind='response',at=at.isoformat(),request=request,status=200),dict(kind='finish',at=at.isoformat(),requests=[request],operation=operation,
                    outcome='success',next_due=at.isoformat(),hold=None,cache=None)])
        events.append(dict(kind='seed_cache',at=at.isoformat(),cache=meta))
        if interrupted and p in ('NSW','NT'):events.append(dict(kind='reserve',at=at.isoformat(),operation='oauth' if p=='NSW' else 'prices'))
        for index,event in enumerate(events,1):
            raw=storage.encode(dict(schema='fpa.routine.event.v1',previous=previous,payload=event))
            (day/f'e-{index:09d}.json').write_bytes(raw);previous=storage.digest(raw)
        fixture_hashes[p]=dict(events=len(events),body_sha256=sorted(f.name for f in path.glob('body-*')),chain_tip=previous)
    target=Path(hass.config.path('.storage','fuel_prices_au_validation_v1'))
    side=sidecar.Store(target,sidecar.binding(entries['NSW'].data['account_id'],entries['NSW'].data['connection_id']),create=True)
    for i in range(32):
        report=diagnostic.Attempt(None,'full',now,correlation_id=f'{i:032x}').report
        report['code_build']['component_version']='0.2.0b5'  # Same readable fixture for b5 and PR6.
        raw=storage.encode(dict(schema='fpa.validation.private.v1',binding=side.binding,sha256=storage.digest(storage.encode(report)),report=report))
        side.io.write_once(f'attempt-{i:032x}.json',raw)
    side.close()
    return owner,fixture_hashes


async def measure(args,source,component,counts,config):
    from homeassistant.core import HomeAssistant
    from homeassistant.bootstrap import async_from_config_dict
    from homeassistant.loader import async_setup as setup_loader
    from homeassistant.setup import async_setup_component
    from homeassistant.helpers.storage import Store as HAStore
    from homeassistant.components.onboarding.const import STEPS
    from custom_components.fuel_prices_atlas import routine_runtime as routine,routine_policy as policy,startup,sensor,monitoring
    from custom_components.fuel_prices_atlas import fuelcheck_consumer as family
    from tools.fpa_startup_02.benchmark_support import process_metrics
    shutil.copytree(source/'custom_components/fuel_prices_atlas',config/'custom_components/fuel_prices_atlas',
        ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    hass=HomeAssistant(str(config));hass.config.skip_pip=True;setup_loader(hass)
    await HAStore(hass,4,'onboarding',private=True).async_save({'done':list(STEPS)})
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
    configuration={'homeassistant':{'name':'Synthetic FPA benchmark','latitude':-33,'longitude':151,
        'elevation':0,'unit_system':'metric','time_zone':'Australia/Sydney','country':'AU',
        'auth_providers':[{'type':'homeassistant'}]},'http':{'server_host':'127.0.0.1','server_port':port}}
    if await async_from_config_dict(configuration,hass) is not hass:raise RuntimeError('Synthetic Core bootstrap failed')
    now=datetime.fromisoformat(args.at)
    owner,hashes=await seed(hass,source,args.stations,args.events,args.nt_outlets,now,args.interrupted)
    host=routine.Host(hass,clock=lambda:now+timedelta(minutes=2));entities=[]
    provider_resources={};original_prepare=routine.Host.prepare
    def measured_prepare(self,p,*a,**k):
        wall=time.perf_counter();cpu=time.thread_time();memory=process_metrics()
        try:return original_prepare(self,p,*a,**k)
        finally:provider_resources[p]=dict(wall_seconds=time.perf_counter()-wall,cpu_seconds=time.thread_time()-cpu,
            memory_before=memory,memory_after=process_metrics())
    routine.Host.prepare=measured_prepare
    from custom_components.fuel_prices_atlas import nt_snapshots as nt
    original_parse=nt.adapter._parse
    def counted_parse(body):counts['nt_decodes']+=1;return original_parse(body)
    if args.counts:nt.adapter._parse=counted_parse
    async def forward(entry,platforms):await sensor.async_setup_entry(hass,entry,lambda added,**kw:entities.extend(added))
    if not args.full_component:hass.config_entries.async_forward_entry_setups=forward
    gaps=[];active=True
    async def heartbeat():
        last=time.perf_counter()
        while active:
            await asyncio.sleep(.01);value=time.perf_counter();gaps.append(value-last);last=value
    pulse=asyncio.create_task(heartbeat());await asyncio.sleep(.05)
    counts.clear();before=process_metrics();begin=time.perf_counter();cpu=time.process_time();result=None
    try:
        if args.full_component:
            if not await async_setup_component(hass,'fuel_prices_atlas',{'fuel_prices_atlas':{}}):
                raise RuntimeError(str({k:v for k,v in hass.data.items() if isinstance(k,str) and k.startswith('_fpa_startup')}))
            host=hass.data[policy.KEY]
            routine_seconds=startup.startup_timings(hass)['elapsed_seconds']['routine_restore']
            from homeassistant.config_entries import ConfigEntryState
            if owner.state is ConfigEntryState.NOT_LOADED:assert await hass.config_entries.async_setup(owner.entry_id)
            assert owner.state is ConfigEntryState.LOADED
            await hass.async_block_till_done()
            entities.extend(s for s in hass.states.async_all() if s.domain=='sensor')
        else:
            await startup.executor(hass,'routine_restore',host.restore)
            routine_seconds=time.perf_counter()-begin;hass.data[policy.KEY]=host
            await component.async_setup_entry(hass,owner)
        viewer=await hass.auth.async_get_owner()
        projected=await hass.async_add_executor_job(lambda:hass.data[family.DATA].eligible_projected_rows(now=now+timedelta(minutes=2),viewer_id=viewer.id))
        eligible=Counter(row['provider'] for row in projected)
        ready=time.perf_counter()-begin
        result=dict(schema='fpa.routine-benchmark.v1',source=str(source),at=args.at,stations_per_domain=args.stations,
            nt_outlets=args.nt_outlets,journal_events=args.events,interrupted=args.interrupted,fixture=hashes,
            full_component=args.full_component,routine_seconds=routine_seconds,owner_and_data_ready_seconds=ready,cpu_seconds=time.process_time()-cpu,
            timings=startup.startup_timings(hass),logical_io=dict(counts),memory_before=before,memory_after=process_metrics(),
            provider_resources=provider_resources,
            rows={p:len(s.rows) for p,s in host.snapshots.items()},nsw_rows={p:len(s.observations) for p,s in host.datasets.items()},
            pending={p:len(s['pending']) for p,s in host.cached_states.items()},entities_collected=len(entities),
            eligible_owner_rows=dict(eligible),eligibility_clock=(now+timedelta(minutes=2)).isoformat(),
            limitations=__doc__,provider_requests=0)
        assert set(host.datasets)=={'NSW','TAS'} and set(host.snapshots)=={'VIC','NT'} and len(entities)>0
        assert len(host.snapshots['VIC'].rows)==args.stations and len(host.snapshots['NT'].rows)==args.nt_outlets
        assert eligible['VIC']==args.stations and eligible['NT']==args.nt_outlets and eligible['NSW']>0 and eligible['TAS']>0,dict(eligible)
        return result
    finally:
        active=False;await pulse
        routine.Host.prepare=original_prepare;nt.adapter._parse=original_parse
        if gaps and result is not None:result['heartbeat_gap_max_seconds']=max(gaps)
        if monitoring.KEY in hass.data:await hass.data[monitoring.KEY].async_shutdown()
        await host.drain_owner(owner);await hass.async_add_executor_job(host.close)
        await hass.async_stop(force=True)


def main():
    logging.basicConfig(level=logging.WARNING)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True);parser.add_argument('--scratch',type=Path,required=True)
    parser.add_argument('--at',required=True);parser.add_argument('--stations',type=int,default=256)
    parser.add_argument('--nt-outlets',type=int,default=220);parser.add_argument('--events',type=int,default=1000)
    parser.add_argument('--interrupted',action='store_true');parser.add_argument('--smoke',action='store_true')
    parser.add_argument('--full-component',action='store_true');parser.add_argument('--counts',action='store_true');args=parser.parse_args()
    if not 1<=args.stations<=4096 or not 1<=args.nt_outlets<=500 or not 4<=args.events<=10000:parser.error('Authored workload outside bounds')
    source,component,counts=initialise(args.source)
    overlay=HARNESS.parent/'fpa-ui-review-01/.ui-review/native-assets/frontend20261125.4'
    if overlay.is_dir():sys.path.insert(0,str(overlay))
    from tools.fpa_startup_02.benchmark_support import fresh_leaf
    root=fresh_leaf(args.scratch,'restore-benchmark')
    # Whole native Core config is retained in registered scratch for controlled
    # closeout; the storage-only pytest context intentionally rejects code trees.
    config=root/'config';config.mkdir();(config/'.storage').mkdir()
    result=asyncio.run(measure(args,source,component,counts,config))
    result['source_commit']=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    runtime_files={str(p.relative_to(source)).replace('\\','/'):sha256(p.read_bytes()).hexdigest()
        for p in sorted((source/'custom_components/fuel_prices_atlas').rglob('*')) if p.is_file() and '__pycache__' not in p.parts}
    result['runtime_files_sha256']=sha256(json.dumps(runtime_files,sort_keys=True).encode()).hexdigest()
    result['decoder_count_instrumentation']=args.counts
    if args.smoke:result={k:result[k] for k in ('rows','nsw_rows','pending','entities_collected','fixture')}
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
