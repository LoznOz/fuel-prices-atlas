"""Seed ONLY a new synthetic native Core fixture using real storage APIs.

No captured response, real credential, transport, filesystem seam or HA facade.
The subsequent fresh process performs all measured setup/entity/lifecycle work.
"""
import argparse
import ast
import asyncio
from copy import deepcopy
from datetime import UTC,datetime,timedelta
import json
import os
from pathlib import Path
import sys
from types import MappingProxyType,SimpleNamespace

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from core_worker import code_copy

def seed_private(hass,root,owner_id):
    from custom_components.fuel_prices_atlas import local_installation as local,managed_extensions as extra
    from custom_components.fuel_prices_atlas import provider_compliance as compliance,routine_policy,routine_storage
    from custom_components.fuel_prices_atlas import provider_snapshots as sources,vic_beta
    from custom_components.fuel_prices_atlas.fuelcheck_storage import PrivateDirectory
    from custom_components.fuel_prices_atlas.provider_transport import FIELDS
    now=datetime.now(UTC)
    grant={'start':(now-timedelta(days=1)).isoformat(),'end':(now+timedelta(days=1)).isoformat(),
        'limit':4,'confirmed_remaining':64}
    configuration={'VIC':{'enabled':False,'grant':grant}}
    parsed=local.configuration(configuration)
    storage=Path(hass.config.path('.storage'));storage.mkdir(mode=0o700,exist_ok=True)
    original=storage/'fuel_prices_au_private'
    accounts,_=local.prepare(original,parsed)
    account,available,_=extra.prepare(storage/'fuel_prices_au_private_managed_v1',parsed,accounts,original/'NSW')
    assert available
    connection='d'*32
    review=compliance.acknowledged_review(compliance.binding('VIC'),
        SimpleNamespace(data={'account_id':account,'connection_id':connection}),owner_id,now=now)
    options={routine_policy.OPTION:routine_policy.defaults('VIC'),compliance.REVIEW_OPTION:review}
    assert options[routine_policy.OPTION]['enabled'] is False
    parent=storage/'fuel_prices_au_routine_v1';io=PrivateDirectory(parent,create=True);io.close()
    store=routine_storage.Store(parent/'VIC','VIC',account,connection,64,create=True,
        seed=(),compliance_controls=review['controls'])
    try:
        # Extract only this reviewed authored generator, never import test
        # fixtures/monkeypatches or retained provider evidence.
        source=root/'tools/fpa_vic_01_investigation/test_brand_conflict.py'
        function=next(n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='documents')
        scope={'deepcopy':deepcopy,'json':json,'sources':sources,'NOW':now}
        exec(compile(ast.Module(body=[function],type_ignores=[]),str(source),'exec'),scope)
        accepted=scope['documents'](64);pending=scope['documents'](64,conflicts=1)
        store.seed_cache(vic_beta.CacheState(accepted=accepted,pending=pending),now)
        for n in range(250):store._append('resume',now+timedelta(microseconds=n))
        token=store.reserve('prices',now+timedelta(seconds=1),timedelta(minutes=1));store.handoff(token,now+timedelta(seconds=1))
        state=store.state();expected={'accepted_rows':64,'pending_attempts':len(state['pending']),
            'charged_attempts':len(store.charges()),'journal_events':len(state['events'])}
        assert expected['pending_attempts'] and expected['charged_attempts']==1
    finally:store.close()
    return {'purpose':'SYNTHETIC CI ONLY','local_installation':configuration,'expected':expected,
        'provider_data':{'schema_version':1,'kind':'provider','connection_id':connection,
            'service':routine_policy.POLICIES['VIC']['service'],'account_id':account,
            # Deliberately fake values required by the saved connection shape.
            # There is no transport authority: both activation switches are off.
            'credentials':dict.fromkeys(FIELDS['VIC'],'SYNTHETIC-NEVER-DISPATCH')},
        'provider_options':options}

async def prepare(args):
    from homeassistant.bootstrap import async_from_config_dict
    from homeassistant.core import HomeAssistant
    from homeassistant.loader import async_setup as setup_loader
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.auth.const import GROUP_ID_ADMIN
    home=args.home.resolve();assert home.parent==Path('/var/lib') and home.name.startswith('fpa-startup04-')
    config=home/'core-config';assert not config.exists();config.mkdir(mode=0o700)
    code_copy(args.root,config);sys.path.insert(0,str(config))
    hass=HomeAssistant(str(config));hass.config.skip_pip=True
    setup_loader(hass)
    try:
        assert await async_from_config_dict({'homeassistant':{'name':'SYNTHETIC seed','latitude':-33.8732,
            'longitude':151.2065,'elevation':0,'unit_system':'metric','time_zone':'Australia/Sydney'},
            'http':{'server_host':'127.0.0.1','server_port':args.http_port}},hass) is hass
        owner=await hass.auth.async_create_user('SYNTHETIC CI',group_ids=[GROUP_ID_ADMIN],local_only=True)
        assert owner.is_owner
        profile=await hass.async_add_executor_job(seed_private,hass,args.root,owner.id)
        # seed_private performs the first real component import in HA's executor.
        # These are cached imports; never cold-import shared Core on the loop.
        from custom_components.fuel_prices_atlas import validate_entry
        from custom_components.fuel_prices_atlas.const import LOCATION_TYPE
        common={'version':1,'minor_version':1,'domain':'fuel_prices_atlas','source':'user','discovery_keys':MappingProxyType({})}
        provider=ConfigEntry(**common,title='SYNTHETIC VIC',entry_id='e'*32,unique_id='d'*32,
            data=profile['provider_data'],options=profile['provider_options'],subentries_data=())
        owner_entry=ConfigEntry(**common,title='SYNTHETIC owner',entry_id='b'*32,unique_id='a'*32,
            data={'schema_version':1,'kind':'owner','resource_id':'a'*32},options={'radius_km':5},
            subentries_data=[{'subentry_type':LOCATION_TYPE,'title':'SYNTHETIC place','unique_id':'c'*32,
                'data':{'schema_version':1,'resource_id':'c'*32,'name':'SYNTHETIC place','latitude':-33.8732,
                    'longitude':151.2065,'radius_km':5,'emit_status':True}}])
        # Test-state preparation only: real ConfigEntry objects serialized by the
        # real Core manager/Store. No setup/platform method is replaced. A new
        # worker later loads and sets them up through the unmodified manager.
        validate_entry(provider);validate_entry(owner_entry)
        manager=hass.config_entries;assert not manager.async_entries('fuel_prices_atlas')
        manager._entries[provider.entry_id]=provider;manager._entries[owner_entry.entry_id]=owner_entry
        await manager._store.async_save(manager._data_to_save())
        def write():
            (home/'fixture-profile.json').write_text(json.dumps(profile,indent=2))
        await hass.async_add_executor_job(write)
    finally:await hass.async_stop()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--home',type=Path,required=True);args=parser.parse_args()
    assert sys.platform=='linux' and os.geteuid()!=0
    from core_prerequisites import warm_processor,loopback_port
    warm_processor()
    from native_guard import install
    install(args.home)
    args.http_port=loopback_port()
    asyncio.run(prepare(args));print(json.dumps({'status':'PASS','scope':'fresh synthetic populated Core fixture preparation'}))

if __name__=='__main__':main()
