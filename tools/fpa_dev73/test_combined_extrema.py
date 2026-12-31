"""Approved combined extrema: synthetic cache, no provider acquisition."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
import pytest
from custom_components.fuel_prices_atlas import monitor_model as model, monitoring, monitor_sensor, wa_support

NOW=datetime(2030,1,1,12,tzinfo=UTC)
SELECTION={'fuel':'premium_diesel','jurisdiction':'AU','sensors':True}


def row(provider='NSW',price='2.00',**extra):
    value={'provider':provider,'source_domain':provider,'station_code':provider,
           'station_name':provider+' authored station','native_fuel':'PD',
           'canonical_fuel':'premium_diesel','price_basis':'AUD/L','price_exact':price,
           'geographical_jurisdiction':provider,'acquired_utc':NOW.isoformat(),
           'display_until':(NOW+timedelta(hours=1)).isoformat()}
    if provider=='WA':value.update(effective_from=(NOW-timedelta(hours=1)).isoformat(),
        effective_until=(NOW+timedelta(hours=23)).isoformat(),
        compliance=wa_support.source_information(('Authored original notice',)))
    if provider=='VIC':value.update(interpretation='delayed',freshness={'publication_delayed':True},
        temporal={'publication_delay_hours':24})
    value.update(extra);return value


class Clock(datetime):
    current=NOW
    @classmethod
    def now(cls,tz=None):return cls.current


def rig(rows,selection=None):
    calls=[]
    def projected(**kwargs):calls.append(kwargs);return deepcopy(rows)
    cache=SimpleNamespace(eligible_projected_rows=projected,compliance_reason=lambda *a,**k:None)
    monitor=SimpleNamespace(hass=SimpleNamespace(data={monitoring.DATA:cache,
        wa_support.REVIEW_KEY:{'entry':{'status':'personal_use_confirmed'}}}),
        owner_id='owner',entry=SimpleNamespace(data={'resource_id':'synthetic'}),
        config={'revision':1,'monitors':[],'favourites':[],'history':{},
                'statistics':deepcopy(selection or SELECTION)},favourite_aliases={},
        last_update_success=True,_closed=False)
    monitor.permitted=lambda *a,**k:monitoring.PriceMonitors.permitted(monitor,*a,**k)
    monitor.statistics_extrema=lambda stats:monitoring.PriceMonitors.statistics_extrema(monitor,stats)
    monitor.data=monitoring.PriceMonitors.evaluate(monitor,deepcopy(monitor.config),NOW)
    entities={rank:monitor_sensor.MonitorPrice(monitor,'statistics',
        {'id':'combined','name':'AU','fuel':monitor.config['statistics']['fuel'],
         'jurisdiction':monitor.config['statistics']['jurisdiction']},rank) for rank in ('lowest','highest')}
    return monitor,entities,calls


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    Clock.current=NOW
    monkeypatch.setattr(monitoring,'datetime',Clock)
    # Availability and helper use real wall clock, so fixture deadlines are in 2030.


@pytest.mark.parametrize('provider',['NSW','VIC','WA'])
@pytest.mark.parametrize('rank,price',[('lowest','1.10'),('highest','3.90')])
def test_each_provider_can_win_either_extreme(provider,rank,price):
    other=next(p for p in ('NSW','VIC','WA') if p!=provider)
    monitor,entities,calls=rig([row(provider,price),row(other,'2.00')])
    selected=entities[rank]
    assert selected.row['provider']==provider and selected.native_value==Decimal(price)
    assert selected.statistics['combined'][rank]==selected.row
    preview=monitoring.PriceMonitors.preview_statistics(monitor,{'fuel':'premium_diesel','jurisdiction':'AU'},'owner')
    assert preview['combined'][rank]==selected.row
    assert len(calls)==2  # One evaluation + the explicitly requested independent preview.
    attrs=selected.extra_state_attributes
    assert attrs['measurement_scope']=='combined' and attrs['station_jurisdiction']==provider
    assert attrs['status']=='price_data_available' and attrs['status_description']=='An eligible saved price is available.'
    assert attrs['temporal_description']
    if provider=='WA':
        assert attrs['source_attribution']==wa_support.SOURCE_NAME
        assert attrs['source_notices'][0]['text']=='Authored original notice'
        assert attrs['price_label']=='Daily' and attrs['source_link']==wa_support.SOURCE_URL
    if provider=='VIC':assert attrs['temporal_class']=='delayed_24h' and attrs['price_label']=='24h delayed'

def test_qld_notices_follow_each_native_price_sensor_surface(monkeypatch):
    """Each synthetic native price result retains both declared source notices."""
    from custom_components.fuel_prices_atlas import provider_compliance
    class NoticeClock(datetime):
        @classmethod
        def now(cls,tz=None):return datetime(2030,12,31,14,30,tzinfo=UTC)
    monkeypatch.setattr(provider_compliance,'datetime',NoticeClock)
    source='Fuel Prices Queensland - State of Queensland data via Informed Sources'
    qld=row('QLD','1.50',compliance={'source':source,'notices':[],'licence_url':'https://example.invalid/licence'})
    monitor,statistics,_=rig([qld])
    monitor.data['monitors']['test']={'cheapest':qld,'nearest':qld}
    monitor.data['favourites']['test']={'current':qld}
    item={'id':'test','name':'Synthetic','fuel':'premium_diesel'}
    sensors=[*statistics.values(),monitor_sensor.MonitorPrice(monitor,'monitors',item,'cheapest'),
             monitor_sensor.MonitorPrice(monitor,'monitors',item,'nearest'),
             monitor_sensor.MonitorPrice(monitor,'favourites',item,'current')]
    year='2031'  # Brisbane has crossed New Year while UTC is still in 2030.
    templates=provider_compliance.REGISTRY['policies']['qld.private.consumer.v1']['notices']
    expected=[{'id':n['notice_id'],'text':n['text'].replace('[year]',year)} for n in templates]
    assert [notice['id'] for notice in expected]==['QLD-4.2','QLD-4.3']
    for sensor in sensors:
        attrs=sensor.extra_state_attributes
        assert attrs['source_attribution']==source
        assert attrs['source_notices']==expected


def test_fixed_scope_and_fuel_not_interactive_selection():
    source=[row('NSW','1.10'),row('VIC','3.00'),row('WA','1.00'),
            row('QLD','.90',canonical_fuel='diesel')]
    monitor,entities,_=rig(source,{'fuel':'premium_diesel','jurisdiction':'VIC','sensors':True})
    assert entities['lowest'].native_value==entities['highest'].native_value==Decimal('3.00')
    monitor.config['statistics']['fuel']='diesel'
    assert all(not e.available for e in entities.values())
    monitor.config['statistics']['fuel']='premium_diesel'
    assert entities['lowest'].unique_id.endswith(':VIC:premium_diesel:combined:lowest')


def test_empty_unknown_delay_and_failed_coordinator_are_distinct():
    monitor,entities,_=rig([])
    assert all(not e.available and e.native_value is None for e in entities.values())
    assert entities['lowest'].extra_state_attributes['matches']==0
    source=row('NSW','1.20',interpretation='delayed')
    monitor,entities,_=rig([source])
    assert entities['lowest'].extra_state_attributes['temporal_class']=='delayed'
    monitor.last_update_success=False
    assert not entities['lowest'].available


def test_cache_reduction_reused_until_real_deadline():
    short=row('NSW','1.00',display_until=(NOW+timedelta(seconds=5)).isoformat())
    long=row('VIC','2.00')
    monitor,entities,calls=rig([short,long])
    with patch.object(model,'combined_extrema',wraps=model.combined_extrema) as reduce:
        for _ in range(5):
            assert entities['lowest'].row['provider']=='NSW'
            assert entities['highest'].row['provider']=='VIC'
        assert reduce.call_count==0 and len(calls)==1
        Clock.current=NOW+timedelta(seconds=6)
        assert entities['lowest'].row['provider']=='VIC'
        for _ in range(5):assert entities['lowest'].row['provider']=='VIC'
        assert reduce.call_count==1 and len(calls)==1
    assert monitor.statistics_extrema(monitor.data['statistics'])[0]['lowest']['provider']=='VIC'


def test_wa_exception_is_extrema_only_and_still_requires_review():
    monitor,entities,_=rig([row('WA','1.00')])
    assert monitor.permitted('WA',surface='statistics')
    assert not monitor.permitted('WA')
    assert entities['lowest'].available
    monitor.hass.data[wa_support.REVIEW_KEY].clear()
    assert not entities['lowest'].available
    assert not monitor.permitted('WA',surface='statistics')


def test_combined_ids_cannot_reuse_any_temporal_history():
    _,entities,_=rig([row()])
    for rank,entity in entities.items():
        assert entity.suggested_object_id=='fpa_au_premium_diesel_combined_'+rank+'_price'
        assert entity.unique_id.endswith(':statistics:v2:AU:premium_diesel:combined:'+rank)
        for period in monitor_sensor.TEMPORAL_CLASSES:
            assert entity.unique_id!=monitor_sensor.statistics_unique_id('synthetic',
                {'fuel':'premium_diesel','jurisdiction':'AU','id':period},rank)


def test_reported_unavailable_and_expired_candidates_never_win():
    groups={'current':{'lowest':row('NSW','.50',availability='reported_unavailable'),
                       'highest':row('NSW','9',display_until=(NOW-timedelta(seconds=1)).isoformat())},
            'delayed_24h':{'lowest':row('VIC','2'),'highest':row('VIC','2')}}
    result,_=model.combined_extrema(groups,NOW)
    assert result['lowest']['provider']==result['highest']['provider']=='VIC'


async def test_native_registry_restart_retirement_preserves_recorder_series(tmp_path):
    """Actual registry + actual Recorder ORM rows; no live DB or provider runtime."""
    from homeassistant import loader
    from homeassistant.core import HomeAssistant
    from homeassistant.config_entries import ConfigEntries
    from homeassistant.helpers import entity_registry as er, device_registry as dr
    from homeassistant.components.recorder.db_schema import Base,States,StatesMeta,StatisticsMeta,Statistics
    from sqlalchemy import create_engine,select
    from sqlalchemy.orm import Session
    from tools.fpa_dev63.test_settings_backup import entry
    engine=create_engine('sqlite:///'+str(tmp_path/'authored-recorder.db'))
    Base.metadata.create_all(engine)
    resource='e'*32
    old_ids=[];old_unique=[]
    for period in monitor_sensor.TEMPORAL_CLASSES:
        for rank in ('lowest','highest'):
            from custom_components.fuel_prices_atlas.entity_naming import statistics_object_id
            old_ids.append('sensor.'+statistics_object_id('AU','premium_diesel',period,rank))
            old_unique.append(monitor_sensor.statistics_unique_id(resource,
                {'fuel':'premium_diesel','jurisdiction':'AU','id':period},rank))
    with Session(engine) as session:
        for i,eid in enumerate(old_ids,1):
            session.add(StatesMeta(metadata_id=i,entity_id=eid))
            session.add(States(state_id=i,metadata_id=i,state=str(2.0+i/100),last_updated_ts=NOW.timestamp()))
            session.add(StatisticsMeta(id=i,statistic_id=eid,source='recorder',
                unit_of_measurement='AUD/L',has_mean=True,has_sum=False))
            session.add(Statistics(id=i,metadata_id=i,start_ts=NOW.timestamp(),
                mean=2.0+i/100,min=2.0,max=3.0))
        session.commit()
    def recorded():
        with Session(engine) as session:
            return (list(session.execute(select(StatesMeta.metadata_id,StatesMeta.entity_id)).all()),
                    list(session.execute(select(StatisticsMeta.id,StatisticsMeta.statistic_id)).all()),
                    list(session.execute(select(Statistics.metadata_id,Statistics.mean)).all()),
                    list(session.execute(select(States.metadata_id,States.state)).all()))
    before=recorded();identities={};new_ids=[]
    for restart in (False,True):
        hass=HomeAssistant(str(tmp_path/'ha'));loader.async_setup(hass)
        hass.config_entries=ConfigEntries(hass,{})
        await hass.config_entries.async_initialize()
        owner=entry('owner','authored-owner',{'resource_id':resource})
        hass.config_entries._entries[owner.entry_id]=owner
        dr.async_setup(hass);await dr.async_load(hass);await er.async_load(hass)
        registry=er.async_get(hass)
        if not restart:
            for i,(eid,uid) in enumerate(zip(old_ids,old_unique)):
                record=registry.async_get_or_create('sensor','fuel_prices_atlas',uid,
                    suggested_object_id=eid.removeprefix('sensor.'),config_entry=owner)
                identities[eid]=(record.id,record.unique_id)
                if i==0:registry.async_update_entity(eid,disabled_by=er.RegistryEntryDisabler.USER)
        monitor,_,_=rig([row()]);hass.data.update(monitor.hass.data)
        monitor.hass=hass;monitor.entry=owner
        callbacks=[]
        monitor.async_add_listener=lambda callback:callbacks.append(callback) or (lambda:None)
        hass.data[monitoring.KEY]=monitor
        additions=[]
        await monitor_sensor.setup(hass,owner,lambda entities:additions.extend(entities))
        assert len(additions)==2 and {e.item_id for e in additions}=={'combined'}
        for eid,(rid,uid) in identities.items():
            record=registry.async_get(eid)
            assert (record.id,record.unique_id)==(rid,uid)
            expected=er.RegistryEntryDisabler.USER if eid==old_ids[0] else er.RegistryEntryDisabler.INTEGRATION
            assert record.disabled_by==expected
        for entity in additions:
            record=registry.async_get_or_create('sensor','fuel_prices_atlas',entity.unique_id,
                suggested_object_id=entity.suggested_object_id,config_entry=owner)
            assert record.entity_id not in old_ids
            if not restart:new_ids.append((record.entity_id,record.id,record.unique_id))
            else:assert (record.entity_id,record.id,record.unique_id) in new_ids
        assert recorded()==before
        # Save exact registry state to exercise the next process's restart input.
        await registry._store.async_save(registry._data_to_save())
        await hass.async_stop()
    engine.dispose()


def test_closed_or_reselected_combined_entity_never_publishes_old_winner():
    monitor,entities,_=rig([row()])
    assert entities['lowest'].available
    monitor._closed=True
    assert entities['lowest'].row is None and not entities['lowest'].available
    monitor._closed=False
    monitor.config['statistics']['jurisdiction']='VIC'
    assert entities['lowest'].row is None


def test_future_effective_and_expired_periods_do_not_win_reduction():
    groups={'daily_locked':{'lowest':row('WA','.50',effective_from=(NOW+timedelta(hours=1)).isoformat()),
                            'highest':row('WA','9',effective_until=(NOW-timedelta(seconds=1)).isoformat())},
            'current':{'lowest':row('NSW','2'),'highest':row('NSW','2')}}
    selected,_=model.combined_extrema(groups,NOW)
    assert selected['lowest']['provider']==selected['highest']['provider']=='NSW'


@pytest.mark.parametrize('basis', [None, 'USD/US gal', 'GBP/L', 'AUD/gal'])
def test_incompatible_price_cannot_enter_an_existing_australian_series(basis):
    australian = row('NSW', '1.99')
    incompatible = row('QLD', '0.01', price_basis=basis)
    monitor, entities, _ = rig([incompatible, australian])
    lowest = entities['lowest']
    assert lowest.native_value == Decimal('1.99')
    assert lowest.native_unit_of_measurement == 'AUD/L'
    assert lowest.state_class == 'measurement'
    assert lowest.unique_id == 'fpa-monitor:synthetic:statistics:v2:AU:premium_diesel:combined:lowest'
    stats = monitor.data['statistics']
    for group in stats['temporal_groups'].values():
        group['lowest'] = incompatible
    stats['combined']['lowest'] = incompatible
    monitor._statistics_extrema_cache = None
    assert lowest.native_value is None
    stats['combined_until'] = NOW.isoformat()
    monitor._statistics_extrema_cache = None
    assert lowest.native_value is None
    assert lowest.native_unit_of_measurement == 'AUD/L'


def test_unknown_basis_cannot_append_to_favourite_history():
    value = model.empty()
    favourite = {'id': 'existing-series', 'retention_days': 28}
    assert model.observe(value, favourite, row(), NOW)
    retained = deepcopy(value['history'])
    incoming = row(price='0.01', price_basis='USD/US gal', acquired_utc=(NOW+timedelta(minutes=1)).isoformat())
    assert not model.observe(value, favourite, incoming, NOW+timedelta(minutes=1))
    assert value['history'] == retained
