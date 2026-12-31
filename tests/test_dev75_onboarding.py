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
from custom_components.fuel_prices_atlas.routine_options import routine_form, native_input, accounting_summary
from custom_components.fuel_prices_atlas import wa_support
from custom_components.fuel_prices_atlas import config_flow, consumer_flow
from tools.fpa_dev75.reconcile_help import reconcile

REGISTERED=(FAMILY,*DEFINITIONS,NT)

@pytest.mark.asyncio
async def test_country_setup_loads_guides_once_off_the_event_loop(monkeypatch):
    """Cold and repeated native country steps preserve the cached catalogue."""
    import asyncio
    from pathlib import Path
    from threading import get_ident
    loop_thread=get_ident(); reads=[]; original=Path.read_text
    def observed(path,*args,**kwargs):
        if path.name=='provider_onboarding.json':reads.append(get_ident())
        return original(path,*args,**kwargs)
    monkeypatch.setattr(Path,'read_text',observed)
    onboarding.guides.cache_clear()
    async def executor(function,*args):return await asyncio.to_thread(function,*args)
    hass=NS(data={},config=NS(country='AU'),async_add_executor_job=executor)
    runtime(hass).definitions=REGISTERED
    flow=NS(hass=hass,_consumer_country=None,_consumer_previous=None,
            async_show_form=lambda **kwargs:kwargs)
    try:
        first=await consumer_flow.country_step(flow)
        second=await consumer_flow.country_step(flow)
        assert first['step_id']==second['step_id']=='consumer_country'
        assert len(reads)==1 and reads[0]!=loop_thread
        assert onboarding.guides.cache_info().hits>0
    finally:
        onboarding.guides.cache_clear()

def test_nsw_request_estimate_is_qualified_and_shows_shared_scope():
    text=accounting_summary('NSW',defaults('NSW'))
    assert '806 scheduled requests' in text
    assert '2,000 (40.3%)' in text
    assert 'not the actual remaining allowance' in text
    assert 'NSW, ACT and TAS share' in text
    limited={**defaults('NSW'),'rolling_limit':100}
    assert 'reaches or exceeds the FPA limit' in accounting_summary('NSW',limited)

def test_nt_request_estimate_explains_upper_bound():
    text=accounting_summary('NT',defaults('NT'))
    assert 'up to 50 outlet batches' in text
    assert 'actual use depends on catalogue size and token expiry' in text

@pytest.mark.parametrize(('provider','count','limit'),[
    ('QLD','1,581','4,000 (39.5%)'),
    ('VIC','46','64 (71.9%)'),
])
def test_price_and_reference_estimates_match_provider_defaults(provider,count,limit):
    text=accounting_summary(provider,defaults(provider))
    assert count+' scheduled requests' in text
    assert limit in text
    assert 'not the actual remaining allowance' in text
    assert 'Validation, recovery and other attempted operations' in text

def test_qld_one_minute_proposal_explains_that_it_exceeds_local_limit():
    proposed={**defaults('QLD'),'price_minutes':1}
    text=accounting_summary('QLD',proposed,proposed=True)
    assert '44,733 scheduled requests' in text
    assert '4,000 (1118.3%)' in text
    assert 'reaches or exceeds the FPA limit' in text
    assert 'not the actual remaining allowance' in text

def test_wa_request_estimate_uses_daily_products_not_both_period_routes():
    text=accounting_summary('WA',defaults('WA'))
    assert 'about 217 requests in 31 days' in text
    assert '700 (31.0%)' in text
    assert 'up to 7 additional current-day requests' in text
    assert 'retries and recovery may add more' in text

def test_native_routine_help_explains_limits_and_links_public_documentation():
    import json
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'custom_components/fuel_prices_atlas/translations/en.json'
    translations=json.loads(path.read_text(encoding='utf-8'))
    description=translations['options']['step']['routine_help']['description']
    assert 'Disabling updates pauses price collection.' in description
    assert 'Increasing the FPA limit does not increase a provider allowance.' in description
    assert 'NSW, ACT and Tasmania share one allowance.' in description
    assert '({documentation_url})' in description and 'https://' not in description


@pytest.mark.parametrize('flow_type',['config','options'])
def test_native_setup_help_has_readable_steps_and_public_documentation(flow_type):
    import json
    from pathlib import Path
    path=Path(__file__).resolve().parents[1]/'custom_components/fuel_prices_atlas/translations/en.json'
    description=json.loads(path.read_text(encoding='utf-8'))[flow_type]['step']['help']['description']
    assert '**Provider setup**' in description and '\n1. ' in description and '\n3. ' in description
    assert 'Saving credentials does not verify them or start updates.' in description
    assert description.endswith('({documentation_url})') and 'https://' not in description


@pytest.mark.asyncio
async def test_native_help_flows_supply_public_links_and_return_to_settings(monkeypatch):
    from custom_components.fuel_prices_atlas import routine_options
    from custom_components.fuel_prices_atlas.routine_policy import KEY

    assert issubclass(config_flow.FPAConfigFlow, consumer_flow.ConsumerFlowMixin)
    assert issubclass(config_flow.FPAOptionsFlow, consumer_flow.ConsumerFlowMixin)
    async def back(): return 'returned'
    flow=NS(async_show_form=lambda **kw:kw, async_step_init=back)
    result=await consumer_flow.ConsumerFlowMixin.async_step_help(flow)
    assert result['description_placeholders']['documentation_url'].endswith('/docs/user/PROVIDERS.md')
    assert await consumer_flow.ConsumerFlowMixin.async_step_help(flow,{}) == 'returned'

    monkeypatch.setattr(routine_options,'provider',lambda entry:'NSW')
    flow=NS(config_entry=NS(options={}),hass=NS(data={KEY:object()}),
            async_show_form=lambda **kw:kw,_provider_options_copy=lambda:{'options_provider':'NSW'},
            async_step_provider_settings=back)
    result=await routine_options.help_step(flow)
    assert result['description_placeholders']['documentation_url'].endswith('/docs/user/CONFIGURATION.md')
    assert result['description_placeholders']['estimate']
    assert await routine_options.help_step(flow,{}) == 'returned'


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
    with pytest.raises(Exception):schema({'advanced':{'rolling_limit':0}})
    with pytest.raises(Exception):schema({'advanced':{'catalogue_hours':-1}})


@pytest.mark.asyncio
async def test_actual_fuelwatch_form_has_no_interval_or_credentials():
    flow=NS(config_entry=NS(options={}),async_show_form=lambda **kw:kw)
    form=await wa_support.options_step(flow)
    assert form['step_id']=='wa_dormant'
    assert native_input('WA', form['data_schema']({}))=={'enabled':False,'resume_after_review':False,'rolling_limit':700}

@pytest.mark.asyncio
async def test_fuelwatch_advanced_initial_value_uses_saved_limit():
    current={**defaults('WA'),'rolling_limit':123}
    flow=NS(config_entry=NS(options={'routine_updates':current}),async_show_form=lambda **kw:kw)
    form=await wa_support.options_step(flow)
    value=native_input('WA',form['data_schema']({}))
    assert value['rolling_limit']==123
    assert value['resume_after_review'] is False

@pytest.mark.parametrize('provider',['NSW','QLD','VIC','NT'])
def test_native_advanced_initial_values_preserve_saved_configuration(provider):
    service=next(r['service'] for r in onboarding.catalog(REGISTERED) if r['provider']==provider)
    current={**defaults(provider),'catalogue_hours':48,'rolling_limit':42}
    flow=NS(config_entry=NS(data={'service':service}),_provider_options_copy=lambda:{},
            async_show_form=lambda **kw:kw)
    schema=routine_form(flow,current,{},'')['data_schema']
    value=native_input(provider,schema({}))
    assert value['catalogue_hours']==48
    assert value['rolling_limit']==42
    assert value['resume_after_review'] is False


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
