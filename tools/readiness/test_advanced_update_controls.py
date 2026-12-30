"""Native sections must preserve the original scheduling/accounting schema."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest
from custom_components.fuel_prices_atlas import routine_options
from custom_components.fuel_prices_atlas.routine_policy import POLICIES, defaults, parse


@pytest.mark.parametrize('provider', ['NSW', 'QLD', 'VIC', 'NT'])
def test_collapsed_section_retains_existing_defaults_and_saved_values(provider):
    current = {**defaults(provider), 'enabled': True, 'catalogue_hours': 240,
               'rolling_limit': 12}
    flow = NS(config_entry=NS(data={'service': POLICIES[provider]['service']}),
              _provider_options_copy=lambda: {}, async_show_form=lambda **kw: kw)
    form = routine_options.routine_form(flow, current, {}, '')
    schema = form['data_schema']
    placeholders=form['description_placeholders']
    assert placeholders['default_price_minutes']==str(defaults(provider)['price_minutes'])
    assert placeholders['default_catalogue_hours']==str(defaults(provider)['catalogue_hours'])
    assert placeholders['default_rolling_limit']==str(defaults(provider)['rolling_limit'])
    value = routine_options.native_input(provider, schema({}))
    resume = value.pop('resume_after_review')
    assert resume is False
    assert parse(provider, {'version': 1, **value}) == current
    assert list(str(key) for key in schema.schema) == ['enabled', 'price_minutes', 'advanced', 'restore_defaults']
    section = next(value for key, value in schema.schema.items() if str(key) == 'advanced')
    assert section.options == {'collapsed': True}


@pytest.mark.parametrize('provider', list(POLICIES))
def test_nested_advanced_values_cannot_override_enablement_or_add_authority(provider):
    advanced = {'rolling_limit': defaults(provider)['rolling_limit'], 'resume_after_review': False}
    if provider != 'WA':
        advanced['catalogue_hours'] = 168
    outer = {'enabled': False, 'advanced': advanced}
    if provider != 'WA':
        outer['price_minutes'] = defaults(provider)['price_minutes']
    assert routine_options.native_input(provider, outer)['enabled'] is False
    with pytest.raises(ValueError):
        routine_options.native_input(provider, {**outer, 'advanced': {**advanced, 'enabled': True}})
    with pytest.raises(ValueError):
        routine_options.native_input(provider, {**outer, 'rolling_limit': 999999})


@pytest.mark.parametrize('provider', list(POLICIES))
@pytest.mark.parametrize('advanced', [None, {}, {'resume_after_review': False}])
def test_untouched_advanced_section_preserves_saved_limits_without_resuming(provider, advanced):
    current = {**defaults(provider), 'enabled': True, 'rolling_limit': 12}
    if provider != 'WA':
        current['catalogue_hours'] = 240
    data = {'enabled': False}
    if provider != 'WA':
        data['price_minutes'] = current['price_minutes']
    if advanced is not None:
        data['advanced'] = advanced
    value = routine_options.native_input(provider, data, current)
    assert value['enabled'] is False and value['rolling_limit'] == 12
    assert value['resume_after_review'] is False
    if provider != 'WA':
        assert value['catalogue_hours'] == 240


@pytest.mark.parametrize('provider', ['NSW', 'QLD', 'VIC', 'NT'])
def test_nested_limit_and_interval_bounds_still_apply(provider):
    current = defaults(provider)
    flow = NS(config_entry=NS(data={'service': POLICIES[provider]['service']}),
              _provider_options_copy=lambda: {}, async_show_form=lambda **kw: kw)
    schema = routine_options.routine_form(flow, current, {}, '')['data_schema']
    with pytest.raises(Exception):
        schema({'advanced': {'rolling_limit': 0}})
    with pytest.raises(Exception):
        schema({'advanced': {'catalogue_hours': 1}})


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', list(POLICIES))
@pytest.mark.parametrize('collapsed', [False, True])
async def test_actual_native_submission_reuses_the_existing_pause_path(provider, collapsed):
    from custom_components.fuel_prices_atlas.local_installation import KEY as LOCAL
    from custom_components.fuel_prices_atlas.routine_policy import KEY, OPTION
    from custom_components.fuel_prices_atlas.wa_support import WA_ENABLE_OPTION
    current = {**defaults(provider), 'enabled': True}
    original = {OPTION: current, 'existing': {'preserve': True}}
    if provider == 'WA':
        original[WA_ENABLE_OPTION] = True
    entry = NS(data={'service': POLICIES[provider]['service']}, options=original)
    calls = []
    host = NS(stores={provider: object()}, paused=set(), clients={},
              apply_provider_options=AsyncMock(),
              prepare=lambda *args, **kw: calls.append((args, kw)))
    async def executor(function):
        return function()
    hass = NS(data={KEY: host, LOCAL: NS(options={provider: {'enabled': False}})},
              async_add_executor_job=executor)
    flow = NS(hass=hass, config_entry=entry,
              async_create_entry=lambda **kw: dict(type='create_entry', **kw))
    inner = {'rolling_limit': current['rolling_limit'], 'resume_after_review': False}
    data = {'enabled': False, 'advanced': inner}
    if provider != 'WA':
        data['price_minutes'] = current['price_minutes']
        inner['catalogue_hours'] = current['catalogue_hours']
    if collapsed:
        del data['advanced']
    result = await routine_options.step(flow, data)
    expected = {**current, 'enabled': False}
    assert result['data'][OPTION] == expected
    assert result['data']['existing'] is original['existing']
    assert entry.options is original and current['enabled'] is True
    if provider == 'NSW':
        assert calls == [((provider, expected), {'first': False})]
        assert host.paused == {'NSW'}
        host.apply_provider_options.assert_not_awaited()
    else:
        host.apply_provider_options.assert_awaited_once()
        assert host.apply_provider_options.await_args.args[:2] == (provider, expected)


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', list(POLICIES))
async def test_native_restore_defaults_prepares_reviewable_draft_without_saving(provider):
    from custom_components.fuel_prices_atlas.routine_policy import KEY, OPTION
    from custom_components.fuel_prices_atlas.wa_support import WA_ENABLE_OPTION
    original={**defaults(provider),'enabled':False,'rolling_limit':12}
    options={OPTION:original,'existing':{'preserve':True}}
    if provider=='WA':options[WA_ENABLE_OPTION]=False
    entry=NS(data={'service':POLICIES[provider]['service']},options=options)
    host=NS(stores={provider:object()},apply_provider_options=AsyncMock())
    flow=NS(hass=NS(data={KEY:host}),config_entry=entry,
            _provider_options_copy=lambda:{},async_show_form=lambda **kw:kw)
    submitted={'enabled':False,'restore_defaults':True,'advanced':{}}
    if provider!='WA':submitted['price_minutes']=original['price_minutes']
    result=await routine_options.step(flow,submitted)
    assert result['step_id'] in ('routine_updates','wa_dormant')
    assert result['errors']=={}
    assert flow._routine_review_draft=={**defaults(provider),'enabled':False,'resume_after_review':False}
    assert entry.options is options and options[OPTION] is original
    host.apply_provider_options.assert_not_awaited()


@pytest.mark.parametrize('provider', list(POLICIES))
def test_native_restore_defaults_rejects_unexpected_flat_fields(provider):
    current=defaults(provider)
    submitted={'enabled':False,'restore_defaults':True,'unexpected':True}
    if provider!='WA':submitted['price_minutes']=current['price_minutes']
    with pytest.raises(ValueError):
        routine_options.reset_draft(provider,current,submitted)


@pytest.mark.parametrize('provider', list(POLICIES))
def test_invalid_update_values_identify_the_field_and_preserve_bounds(provider):
    current=defaults(provider)
    assert routine_options.validation_error(provider,{**current,'rolling_limit':0})=='routine_request_limit_invalid'
    assert routine_options.validation_error(provider,{**current,'rolling_limit':True})=='routine_request_limit_invalid'
    assert routine_options.validation_error(provider,{**current,'catalogue_hours':23})=='routine_catalogue_interval_invalid'
    assert routine_options.validation_error(provider,{**current,'price_minutes':POLICIES[provider]['minimum_minutes']-1})=='routine_price_interval_invalid'
    assert routine_options.validation_error(provider,current) is None


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', list(POLICIES))
async def test_invalid_limit_returns_specific_explanation_without_applying(provider):
    from custom_components.fuel_prices_atlas.routine_policy import KEY, OPTION
    current=defaults(provider)
    options={OPTION:current}
    host=NS(stores={provider:object()},apply_provider_options=AsyncMock())
    flow=NS(hass=NS(data={KEY:host}),
            config_entry=NS(data={'service':POLICIES[provider]['service']},options=options),
            _provider_options_copy=lambda:{},async_show_form=lambda **kw:kw)
    submitted={'enabled':False,'advanced':{'rolling_limit':0}}
    if provider!='WA':submitted['price_minutes']=current['price_minutes']
    result=await routine_options.step(flow,submitted)
    assert result['errors']['base']=='routine_request_limit_invalid'
    assert flow.config_entry.options is options and options[OPTION] is current
    host.apply_provider_options.assert_not_awaited()
