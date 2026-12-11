"""Authored scenarios characterize current identities; no migration is implemented."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
import json
import pytest
from custom_components.fuel_prices_atlas import provider_snapshots as s, nt_snapshots, monitor_model as m, monitoring
from custom_components.fuel_prices_atlas.core_bridge import core_module
from custom_components.fuel_prices_atlas.price_measurement import AU_BASIS, basis_label

NOW=datetime(2026,11,26,tzinfo=UTC)

def doc(provider,operation,value,precision=False):
    raw=json.dumps(value).encode()
    if precision:raw=raw.replace(b"-37.1",b"-37.100")
    return s.Document(raw,s.Envelope(provider,operation,s.sha(raw),NOW,NOW,'trusted_transport'))

def rows(provider,updated=False):
    name='Authored renamed' if updated=='name' else 'Authored station'
    lat=-37.11 if updated=="coordinate" else -37.1
    if provider=='QLD':
        site=dict(S=1,A='Authored address',N=name,B=2 if updated=='brand' else 1,P='4000',G1=1,G2=1,G3=1,G4=1,G5=1,Lat=lat,Lng=144.1)
        sites=[site]
        if updated=='unrelated':sites.append(dict(site,S=2,N='Another authored site'))
        return s.build_qld((doc('QLD','stations',{'S':sites},precision=updated=='precision'),doc('QLD','prices',{'SitePrices':[dict(SiteId=1,FuelId=5,CollectionMethod="Q",TransactionDateUtc='2026-11-25T00:00:00Z',Price=1599)]}))).rows
    if provider=='WA':
        raw=(f'<rss><channel><title>FuelWatch Prices</title><item><date>2026-11-26</date><price>159.9</price><trading-name>{name}</trading-name><address>Authored address</address><location>Perth</location><brand>{'Changed brand' if updated=='brand' else 'Authored brand'}</brand><latitude>{'-37.100' if updated=='precision' else lat}</latitude><longitude>144.1</longitude></item></channel></rss>').encode()
        d=s.Document(raw,s.Envelope('WA','11-today',s.sha(raw),NOW,NOW,'trusted_transport'))
        return s.build_wa((d,)).rows
    if provider=='NT':
        ref=dict(Brands=[dict(BrandIdentifier='B',BrandName='Authored new brand' if updated=='brand' else 'Authored brand')],Fuels=[dict(FuelCode='U91',Description='Unleaded 91')],Outlets=[dict(FuelOutletIdentifier='00001',OutletName=name,Address='Authored address',Postcode='0800',Suburb='Darwin',FuelBrandIdentifier='B',Latitude=lat,Longitude=144.1)],UnavailabilityCodes=[])
        price=[dict(FuelOutletIdentifier='00001',AvailableFuel=[dict(FuelCode='U91',Price='159.9',IsAvailable=True,UnavailableCode='',UnavailableEta='')])]
        return nt_snapshots.build((doc('NT','reference',ref,precision=updated=='precision'),doc('NT','prices',price))).rows
    adapter=core_module('adapters.fuelcheck_family')
    selector='TAS' if provider=='TAS' else 'NSW'
    value=dict(stations=[dict(code='1',state=selector,name=name,brand='Changed brand' if updated=='brand' else 'Authored brand',address='Authored address',location=dict(latitude=lat,longitude=144.1))],prices=[dict(stationcode=1,state=selector,fueltype='U91',price=159.9,lastupdated='25/11/2026 12:00:00')])
    raw=json.dumps(value).encode()
    if updated=='precision':raw=raw.replace(b'-37.1',b'-37.100')
    dataset=adapter.build_dataset(raw,adapter.Acquisition(selector,s.sha(raw),NOW,NOW,'trusted_transport'))
    return dataset.observations

def projected(row,provider,at,amount):
    # The synthetic projection stands in for Atlas's admitted Australian rows.
    # A missing source basis must fail this fixture rather than invent a default.
    assert row.basis == AU_BASIS
    return dict(
        provider=provider, source_domain=row.source_domain, station_code=row.station_code,
        native_fuel=row.native_product,
        canonical_fuel=(row.canonical if hasattr(row, 'canonical')
                        else core_module('adapters.fuelcheck_family').canonical_for(row.native_product)),
        station_name=row.station_name, price_exact=amount,
        price_basis=basis_label(row.basis), acquired_utc=at.isoformat(),
    )

@pytest.mark.parametrize(('provider','stable'), [('QLD',False),('WA',False),('NSW',True),('ACT',True),('TAS',True),('NT',True)])
@pytest.mark.parametrize('mutation',['name','coordinate','brand','precision'])
def test_real_projection_and_favourite_history_matching(monkeypatch,provider,stable,mutation):
    if provider=='WA' and mutation=='brand':stable=True
    before,=rows(provider);after,=rows(provider,mutation)
    p=provider if provider!='ACT' else 'NSW'
    old=projected(before,p,NOW,'1.599');new=projected(after,p,NOW+timedelta(minutes=1),'1.699')
    assert (m.favourite_key(m.identity(old))==m.favourite_key(m.identity(new))) is stable
    if provider in ('NSW','ACT','TAS'):
        assert (before.station_fingerprint==after.station_fingerprint) is (mutation=='brand')
    config=m.empty();config['monitors']=[];config['statistics']=None;config['favourites']=[dict(id='F',identity=m.identity(old),retention_days=30)]
    cache=SimpleNamespace(eligible_projected_rows=lambda **kw:[old])
    owner=object.__new__(monitoring.PriceMonitors)
    owner.hass=SimpleNamespace(data={monitoring.DATA:cache});owner.owner_id='authored-owner';owner.permitted=lambda p:True
    monkeypatch.setattr(monitoring,'wa_preview_allowed',lambda *a,**k:False)
    first=owner.evaluate(config,NOW)
    assert first['favourites']['F']['status']=='available'
    cache.eligible_projected_rows=lambda **kw:[new]
    second=owner.evaluate(config,NOW+timedelta(minutes=1))
    assert second['favourites']['F']['status']==('available' if stable else 'no_eligible_price')
    assert len(config['favourites'])==1 # Stored favourites are not erased.
    assert len(config['history']['F'])==(2 if stable else 1) # Churn stops new samples, not old retention.
    assert config['history']['F'][0]['price']=='1.599'


@pytest.mark.parametrize('provider',['QLD','WA','NSW','TAS','NT'])
def test_changed_saved_alias_duplicate_guard_uses_current_provider_key(provider):
    a,=rows(provider);b,=rows(provider,'name')
    old=m.identity(projected(a,provider,NOW,'1.599'))
    new=m.identity(projected(b,provider,NOW,'1.599'))
    config=m.empty();config['favourites']=[dict(id='old',identity=old)]
    assert m.duplicate_favourite(config,dict(identity=new)) is (provider not in ('QLD','WA'))


def test_qld_unrelated_catalogue_addition_changes_unchanged_outlet_consumer_key():
    a,=rows('QLD');b,=rows('QLD','unrelated')
    assert (a.station_code,a.station_name,a.location)==(b.station_code,b.station_name,b.location)
    assert a.source_domain!=b.source_domain
    assert a.station_fingerprint!=b.station_fingerprint
