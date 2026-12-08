"""Atlas-native connector/schema checks; no transport or installed HA state."""
from dataclasses import replace
from types import SimpleNamespace as NS
from urllib.parse import urlsplit
import pytest
from custom_components.fuel_prices_atlas import provider_onboarding as onboarding
from custom_components.fuel_prices_atlas.data import runtime
from custom_components.fuel_prices_atlas.config_flow import FPAConfigFlow
from custom_components.fuel_prices_atlas.fuelcheck_connection import DEFINITION as FAMILY
from custom_components.fuel_prices_atlas.provider_runtime import DEFINITIONS
from custom_components.fuel_prices_atlas.nt_runtime import DEFINITION as NT
from custom_components.fuel_prices_atlas.routine_policy import defaults
from custom_components.fuel_prices_atlas.routine_options import routine_form, native_input
from custom_components.fuel_prices_atlas import wa_support
from custom_components.fuel_prices_atlas import config_flow, consumer_flow
from tools.fpa_dev75.reconcile_help import reconcile

REGISTERED=(FAMILY,*DEFINITIONS,NT)


def test_only_registered_reviewed_providers_are_selectable():
    rows=onboarding.catalog(REGISTERED)
    assert {r['provider'] for r in rows}=={'NSW','QLD','VIC','WA','NT'}
    assert all('AU' in r['countries'] and 'SA' not in r['regions'] for r in rows)
    assert onboarding.catalog(())==[]
    assert onboarding.catalog((replace(FAMILY,service='unknown'),))==[]
    for row in rows:
        assert row['defaults']==defaults(row['provider'])
        assert row['defaults']['enabled'] is False
        assert all(urlsplit(url).scheme=='https' for _,url in row['links'])
    rows[0]['countries'].append('ZZ')
    assert 'ZZ' not in onboarding.catalog(REGISTERED)[0]['countries']


@pytest.mark.parametrize('definition',REGISTERED,ids=lambda d:d.service)
def test_guidance_credential_fields_equal_native_schema(definition):
    hass=NS(data={});runtime(hass).definitions=(definition,)
    flow=FPAConfigFlow();flow.hass=hass
    schema=flow._credential_schema(definition.service)
    row=onboarding.catalog((definition,))[0]
    assert [str(key) for key in schema.schema]==[f['field'] for f in row['credentials']]
    assert [f['label'] for f in row['credentials']]==[dict(definition.presentation.credential_labels)[key] for key in definition.credential_fields]
    assert all(f['required'] for f in row['credentials'])
    if definition.credential_fields:
        with pytest.raises(Exception):schema({})
    else:assert schema({})=={}


@pytest.mark.parametrize('provider',['NSW','QLD','VIC','NT'])
def test_actual_native_routine_defaults_and_boundaries(provider):
    service=next(r['service'] for r in onboarding.catalog(REGISTERED) if r['provider']==provider)
    flow=NS(config_entry=NS(data={'service':service}),_provider_options_copy=lambda:{},
        async_show_form=lambda **kw:kw)
    form=routine_form(flow,defaults(provider),{},'')
    schema=form['data_schema'];value=native_input(provider, schema({}))
    assert value=={k:v for k,v in defaults(provider).items() if k!='version'}|{'resume_after_review':False}
    with pytest.raises(Exception):schema({'price_minutes':0})
    with pytest.raises(Exception):schema({'rolling_limit':0})


@pytest.mark.asyncio
async def test_actual_fuelwatch_form_has_no_interval_or_credentials():
    flow=NS(config_entry=NS(options={}),async_show_form=lambda **kw:kw)
    form=await wa_support.options_step(flow)
    assert form['step_id']=='wa_dormant'
    assert native_input('WA', form['data_schema']({}))=={'enabled':False,'resume_after_review':False,'rolling_limit':700}


@pytest.mark.asyncio
@pytest.mark.parametrize('definition',REGISTERED,ids=lambda d:d.service)
@pytest.mark.parametrize('outcome',['success','failure','cancelled'])
async def test_native_credential_step_success_failure_and_cancel(monkeypatch,definition,outcome):
    from custom_components.fuel_prices_atlas.data import ValidatedConnection
    hass=NS(data={});runtime(hass).definitions=(definition,)
    flow=FPAConfigFlow();flow.hass=hass;flow._service=definition.service;flow._regions=list(definition.regions)
    async def ready(hass):return True
    async def validate(service,values):return (None,'invalid_auth') if outcome=='failure' else (ValidatedConnection('synthetic-account'),None)
    monkeypatch.setattr(config_flow,'async_ready',ready)
    monkeypatch.setattr(flow,'_validate',validate)
    monkeypatch.setattr(flow,'_active',lambda:outcome!='cancelled')
    monkeypatch.setattr(flow,'_abort_if_unique_id_configured',lambda:None)
    monkeypatch.setattr(flow,'async_create_entry',lambda **kw:dict(type='create_entry',**kw))
    monkeypatch.setattr(flow,'async_show_form',lambda **kw:dict(type='form',**kw))
    monkeypatch.setattr(flow,'async_abort',lambda **kw:dict(type='abort',**kw))
    result=await flow.async_step_credentials({key:'synthetic-value' for key in definition.credential_fields})
    assert result['type']=={'success':'create_entry','failure':'form','cancelled':'abort'}[outcome]
    if outcome=='success':
        assert result['data']['service']==definition.service
        assert len(runtime(hass).accepted)==1
    else:assert not runtime(hass).accepted
    if outcome=='failure':assert result['errors']=={'base':'invalid_auth'}


@pytest.mark.asyncio
async def test_native_jurisdiction_selection_does_not_advertise_unavailable_source(monkeypatch):
    monkeypatch.setattr(consumer_flow,'availability',lambda flow,code:'unavailable' if code=='SA' else 'setup_required')
    flow=NS(_consumer_previous=None,_consumer_add=False,async_show_form=lambda **kw:kw)
    result=await consumer_flow.jurisdiction_step(flow)
    selector=next(iter(result['data_schema'].schema.values()))
    assert 'SA' not in [option['value'] for option in selector.config['options']]


def test_reconciliation_keeps_changes_required_across_later_unreviewed_event():
    from hashlib import sha256
    digest=sha256(b'Help').hexdigest()
    common=dict(id='x',digest=digest,revision='Dev73',build='dev73',comment='',proposed='proposal')
    result=reconcile({'revision':'Dev74','inventory':{'items':{'x':{'id':'x','after':'Help','digest':digest}}},'decisions':[
        dict(common,event='a',decision='Changes required',at='1'),
        dict(common,event='b',decision='Unreviewed',at='2')]})
    row=result['reconciliation'][0]
    assert row['latest_explicit']['decision']=='Changes required'
    assert row['latest']['decision']=='Unreviewed'
    assert row['disposition']=='awaiting_owner_review'
