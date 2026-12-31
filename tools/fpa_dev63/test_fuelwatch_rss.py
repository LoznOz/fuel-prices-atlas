from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from fuelpricesau.adapters import fuelwatch_wa
from custom_components.fuel_prices_atlas import provider_snapshots as snapshots
from custom_components.fuel_prices_atlas.provider_transport import AcquisitionError, Client, ORIGINS
from tools.visual_review.synthetic_wa import item, rss


AFTER_PUBLICATION = datetime(2028, 2, 28, 6, 30, tzinfo=UTC)


def document(body, operation="11-tomorrow", started=AFTER_PUBLICATION):
    envelope = snapshots.Envelope(
        "WA", operation, snapshots.sha(body), started, started + timedelta(seconds=1),
        "trusted_transport",
    )
    return snapshots.Document(body, envelope)


@pytest.mark.parametrize("code, canonical", fuelwatch_wa.PRODUCTS.items())
def test_products_keep_exact_price_and_roll_over_without_new_data(code, canonical):
    source = document(rss(item()), f"{code}-tomorrow")
    snapshot = snapshots.build("WA", (source,))
    row, = snapshot.rows
    assert snapshot.documents == (source,)
    assert row.canonical == canonical and row.price == Decimal("1.799")
    assert row.raw_source_time == "2028-02-29"
    assert row.effective_from == datetime(2028, 2, 28, 22, tzinfo=UTC)
    assert snapshots.eligibility(row, "tomorrow", source.envelope.finished) is None
    midnight = datetime(2028, 2, 28, 16, tzinfo=UTC)
    assert snapshots.eligibility(row, "tomorrow", midnight)
    assert snapshots.eligibility(row, "current", midnight)
    assert snapshots.eligibility(row, "current", row.effective_from) is None
    assert snapshots.eligibility(row, "current", row.effective_until)


@pytest.mark.parametrize(("operation", "local_time", "expected"), [
    ("11-today", (5, 59), None),
    ("11-today", (6, 0), date(2028, 12, 31)),
    ("11-tomorrow", (14, 29), None),
    ("11-tomorrow", (14, 30), date(2029, 1, 1)),
    ("11-tomorrow", (0, 0), None),
])
def test_request_window_uses_perth_civil_day(operation, local_time, expected):
    started = datetime(2028, 12, 31, *local_time, tzinfo=fuelwatch_wa.PERTH)
    assert fuelwatch_wa.request_day(operation, started) == expected


@pytest.mark.parametrize("items", [
    [item(day="2028-02-28")],
    [item(), item(day="2028-03-01", station="Other")],
    [item(day="2028-02-30")],
])
def test_wrong_or_unknown_response_date_cannot_be_replayed(items):
    with pytest.raises(ValueError, match="wa_response_period_conflict"):
        snapshots.build("WA", (document(rss(*items)),))


def test_valid_empty_distinct_from_invalid_or_duplicate_only_feed():
    assert snapshots.build("WA", (document(rss()),)).rows == ()
    for items in ([item(price="sold out")], [item(), item(price="199.8")]):
        with pytest.raises(ValueError, match="wa_no_independent_price_rows"):
            snapshots.build("WA", (document(rss(*items)),))
    partial = snapshots.build("WA", (document(rss(item(), item(), item(station="Other"))),))
    assert [row.station_name for row in partial.rows] == ["Other"]
    assert dict(partial.rejected) == {"duplicate_station_product_period": 2}


def test_same_station_period_conflicts_are_quarantined_across_selectors():
    tomorrow = document(rss(item()))
    today = document(rss(item()), "11-today", datetime(2028, 2, 28, 22, tzinfo=UTC))
    assert len(snapshots.build("WA", (today, tomorrow)).rows) == 1
    conflicting = document(rss(item(price="169.9")), "11-today", today.envelope.started)
    assert snapshots.build("WA", (conflicting, tomorrow)).rows == ()


@pytest.mark.parametrize(("body", "reason"), [
    (b"<rss>", "invalid_wa_rss_xml"),
    (b"<!DOCTYPE rss><rss/>", "xml_declarations_forbidden"),
    ("<!DOCTYPE rss><rss/>".encode("utf-16"), "invalid_wa_xml_encoding"),
    (rss(item(), title=""), "unreviewed_wa_scope"),
    (rss().replace(b"</channel>", b"<other><item/></other></channel>"), "unsupported_rss"),
])
def test_invalid_xml_and_unreviewed_scopes_are_rejected(body, reason):
    with pytest.raises(ValueError, match=reason):
        snapshots.build("WA", (document(body),))


def test_vendored_adapter_matches_shared_source():
    from pathlib import Path
    packaged = Path(snapshots.fuelwatch.__file__)
    assert packaged.read_bytes() == Path(fuelwatch_wa.__file__).read_bytes()


def test_copyright_stays_bound_to_the_response_and_row():
    from custom_components.fuel_prices_atlas.wa_support import source_information

    notice = 'Copyright 2025 FuelWatch. All Rights Reserved.'
    body = rss(item()).replace(b'</title>', f'</title><copyright>{notice}</copyright>'.encode())
    snapshot = snapshots.build('WA', (document(body),))
    assert snapshot.source_notices == (notice,)
    assert snapshot.rows[0].source_notice == notice
    assert snapshot.documents[0].body == body
    attribution = source_information(snapshot.source_notices)
    assert attribution['notices'][0]['text'] == notice
    assert attribution['source'] == 'FuelWatch, Government of Western Australia'
    assert attribution['licence_url'] == 'https://www.fuelwatch.wa.gov.au/'
    assert not source_information(())['notices']


@pytest.mark.parametrize('case', ['confirm', 'decline', 'write_error', 'unload', 'new_owner', 'wrong_connection'])
async def test_wa_review_persists_and_restores_only_its_binding(monkeypatch, case):
    from types import SimpleNamespace as Namespace
    from custom_components.fuel_prices_atlas import startup, wa_support

    owner = Namespace(id='a' * 32, is_active=True)
    callbacks = []
    entry = Namespace(entry_id='fixture', options={'retained': True}, async_on_unload=callbacks.append,
                      data={'service': wa_support.SERVICE, 'account_id': 'account', 'connection_id': 'connection'})
    stored = {}
    stages = []

    async def load():
        return stored.get('receipt')

    async def write(hass, entry, receipt):
        if case == 'write_error':
            raise OSError('authored disk failure')
        stored['receipt'] = receipt
        if case == 'unload':
            callbacks.pop()()

    async def get_owner():
        return owner

    monkeypatch.setattr(wa_support, 'receipt_store', lambda *_: Namespace(async_load=load))
    monkeypatch.setattr(wa_support, 'write_receipt', write)
    monkeypatch.setattr(startup, 'report_options', lambda hass, p, stage, error: stages.append((p, stage)))
    hass = Namespace(data={}, auth=Namespace(async_get_owner=get_owner))
    flow = Namespace(hass=hass, config_entry=entry, async_abort=lambda **kw: kw,
                     async_show_form=lambda **kw: kw, async_create_entry=lambda **kw: kw)
    await wa_support.attach_entry(hass, entry)
    assert wa_support.review_status(hass) == 'confirmation_required'
    result = await wa_support.confirmation_step(flow, {'acknowledge': case != 'decline'})
    if case == 'decline':
        assert result['errors'] == {'base': 'provider_use_confirmation_required'}
        assert not stored
    elif case in ('write_error', 'unload'):
        assert result['errors'] == {'base': 'provider_use_save_failed'}
        assert wa_support.review_status(hass) == 'confirmation_required'
        assert stages == [('WA', 'fuelwatch_review_save')]
    else:
        assert result['data'] == {'retained': True}
        assert wa_support.review_status(hass) == 'personal_use_confirmed'
        callbacks.pop()()
        if case == 'new_owner':
            owner.id = 'b' * 32
        if case == 'wrong_connection':
            entry.data['connection_id'] = 'replacement'
        await wa_support.attach_entry(hass, entry)
        assert wa_support.review_status(hass) == {
            'confirm': 'personal_use_confirmed', 'new_owner': 'owner_review_required',
            'wrong_connection': 'review_unavailable',
        }[case]
    assert wa_support.WA_ENABLE_OPTION not in entry.options


def test_interrupted_wa_publication_retains_last_good_and_charge(monkeypatch, tmp_path):
    from pathlib import Path
    from runpy import run_path
    from custom_components.fuel_prices_atlas import provider_storage

    fixture = Path(__file__).resolve().parents[1] / 'fpa_vic_station_drift' / 'disk_fixture.py'
    monkeypatch.setattr(provider_storage, 'PrivateDirectory', run_path(str(fixture))['DiskDirectory'])
    start = AFTER_PUBLICATION
    grant = provider_storage.Grant('WA', 'synthetic-only', start, start + timedelta(days=2),
                                   {'11-tomorrow': 2}, 2)
    directory = tmp_path / 'wa'
    original = document(rss(item()))
    store = provider_storage.Store(directory, 'WA', create=True, grant=grant)
    store.reserve('11-tomorrow', start, timedelta(hours=6))
    store.save((original,), status='acquired')

    def stop_before_commit(stage):
        if stage == 'before_snapshot':
            raise OSError('authored interruption')

    store.fault = stop_before_commit
    next_day = start + timedelta(days=1)
    store.reserve('11-tomorrow', next_day, timedelta(hours=6))
    with pytest.raises(OSError):
        store.save((document(rss(item(day='2028-03-01')), started=next_day),), status='acquired')
    store.close()
    restored = provider_storage.Store(directory, 'WA')
    try:
        state = restored.restore()
        assert state['attempts'] == 2
        assert state['requires_review'] is True
        assert state['documents'] == (original,)
        with pytest.raises(provider_storage.StorageError, match='budget_exhausted'):
            restored.reserve('11-tomorrow', next_day, timedelta(hours=6))
    finally:
        restored.close()


class TransportFixture:
    provider = "WA"

    def __init__(self, body):
        self.body = body
        self.events = []
        self.client = None
        self.after_reserve = None
        self.now = AFTER_PUBLICATION

    async def execute(self, function, *args):
        return function(*args)

    def reserve(self, operation, started, gap):
        self.events.append(("reservation", operation, started, gap))
        if self.after_reserve:
            self.after_reserve()
        return "example-reservation"

    def get(self, url, *, params, middlewares, allow_redirects, **kwargs):
        from contextlib import asynccontextmanager
        from types import SimpleNamespace
        from yarl import URL

        assert not allow_redirects
        assert url == ORIGINS["WA"] + "/fuelwatch/fuelWatchRSS"
        assert params == {"Product": "11", "Day": "tomorrow"}
        middleware, = middlewares

        async def iter_chunked(size):
            yield self.body

        async def send(_):
            self.events.append(("dispatch",))
            return SimpleNamespace(status=200, headers={"Content-Type": "application/rss+xml"},
                                   content=SimpleNamespace(iter_chunked=iter_chunked))

        @asynccontextmanager
        async def response():
            yield await middleware(SimpleNamespace(url=URL(url)), send)

        return response()


@pytest.mark.parametrize("case", ["valid", "wrong_day", "too_early", "unload", "rollover"])
async def test_transport_reserves_before_send_and_never_returns_wrong_day(case):
    body = rss(item(day="2028-02-28") if case == "wrong_day" else item())
    fixture = TransportFixture(body)
    client = Client("WA", fixture, fixture, {}, fixture.execute,
                    clock=lambda: fixture.now, enabled=True, legacy_compliance_guard=lambda:True)
    if case == "too_early":
        fixture.now -= timedelta(seconds=1)
    if case == "unload":
        fixture.after_reserve = lambda: setattr(client, "enabled", False)
    if case == "rollover":
        fixture.after_reserve = lambda: setattr(fixture, "now", fixture.now + timedelta(days=1))
    if case == "valid":
        result = await client.acquire("11-tomorrow")
        assert result.body == body
    else:
        with pytest.raises(AcquisitionError):
            await client.acquire("11-tomorrow")
    observed = [event[0] for event in fixture.events]
    assert observed == ([] if case == "too_early" else ["reservation"]
                        if case in {"unload", "rollover"} else ["reservation", "dispatch"])

def test_cached_station_scope_controls_future_capability_independent_of_publication(monkeypatch):
    from types import SimpleNamespace
    from custom_components.fuel_prices_atlas import fuelcheck_consumer, multi_consumer

    earlier = AFTER_PUBLICATION - timedelta(hours=1)
    today = document(rss(item(day='2028-02-28')), '11-today', started=earlier - timedelta(minutes=1))
    tomorrow = document(rss(item(price='169.9')))
    host = SimpleNamespace(snapshots={'WA': snapshots.build('WA', (today,))}, states={}, options={},
        hass=SimpleNamespace(data={'_fpa_wa_use_review':{'entry':{'status':'personal_use_confirmed'}}}))
    cache = multi_consumer.Cache(fuelcheck_consumer.Cache((), enabled=True), host)
    request = dict(enabled=True, mode='unified', fuel='premium_diesel', radius_km=12,
                   origin={'latitude': -31.95, 'longitude': 115.86},
                   browse=dict(ranking='cheapest', offset=0, limit=10, compact=True))

    def query(at, **changes):
        return cache.query({**request, **changes}, now=at)

    result = query(earlier)
    assert result['results'][0]['price_exact'] == '1.799'
    assert cache.lookup_private('Example Fuel','synthetic-user')['total_matches']==1
    retained=host.snapshots['WA']
    host.hass.data['_fpa_wa_use_review']['entry']['status']='review_unavailable'
    assert query(earlier)['results']==[] and host.snapshots['WA'] is retained
    assert cache.lookup_private('Example Fuel','synthetic-user')['total_matches']==0
    host.hass.data['_fpa_wa_use_review']['entry']['status']='personal_use_confirmed'
    assert query(earlier)['results'][0]['price_exact']=='1.799' and host.snapshots['WA'] is retained
    assert cache.lookup_private('Example Fuel','synthetic-user')['total_matches']==1
    assert result['price_period']['state'] == 'not_yet_published'
    assert result['price_period']['expected_publication'] == '2028-02-28T14:30:00+08:00'
    assert query(earlier, mode='tomorrow')['results'] == []
    assert 'price_period' not in query(earlier, fuel='u91')
    assert 'price_period' not in query(earlier, origin={'latitude': -33.86, 'longitude': 151.21})
    assert 'price_period' not in query(earlier, origin={'latitude': -17.96, 'longitude': 122.24})

    after = AFTER_PUBLICATION + timedelta(minutes=1)
    assert query(after, mode='tomorrow')['price_period']['state'] == 'no_eligible_saved_prices'
    host.snapshots['WA'] = snapshots.build('WA', (today, tomorrow))
    # Current and future rows from the same point share a single calculation
    # for this query. A different origin must not inherit the earlier distance.
    with monkeypatch.context() as count_distance:
        distance = multi_consumer.rank._distance_km
        calls = []
        def counted(origin, point):
            calls.append((origin, point))
            return distance(origin, point)
        count_distance.setattr(multi_consumer.rank, '_distance_km', counted)
        assert query(after)['results'][0]['price_exact'] == '1.799'
        first_origin, _ = calls[0]
        assert len(calls) == 1
        assert 'price_period' not in query(after, origin={'latitude': -17.96, 'longitude': 122.24})
        assert len(calls) > 1 and all(origin != first_origin for origin, _ in calls[1:])
    future = query(after, mode='tomorrow')
    assert future['results'][0]['price_exact'] == '1.699'
    assert future['price_period']['state'] == 'available'
    assert future['tomorrow_effective_from'] == '2028-02-28T22:00:00+00:00'
    assert future['price_period']['available_until'] == '2028-02-28T22:00:00+00:00'
    publication = datetime.fromisoformat(result['price_period']['expected_publication'])
    assert publication.astimezone(ZoneInfo('Australia/Sydney')).strftime('%H:%M') == '17:30'
    assert query(AFTER_PUBLICATION)['price_period']['state'] == 'no_eligible_saved_prices'
    assert query(after, mode='tomorrow', enabled=False).get('price_period') is None
    assert not query(datetime.fromisoformat(future['price_period']['available_until']), mode='tomorrow')['results']

    from dataclasses import replace
    from custom_components.fuel_prices_atlas.price_measurement import PriceBasis
    saved = host.snapshots['WA']
    for basis in (None, PriceBasis('USD', Decimal(1), 'US gal'), PriceBasis('GBP', Decimal(1), 'L')):
        host.snapshots['WA'] = replace(saved, rows=tuple(replace(row, basis=basis) for row in saved.rows))
        assert not query(after)['results']
        invalid_future = query(after, mode='tomorrow')
        assert not invalid_future['results'] and 'price_period' not in invalid_future

    host.snapshots['WA'] = snapshots.build('WA', (tomorrow,))
    assert query(after)['price_period']['state'] == 'available'
    assert query(after)['results'] == []
    host.snapshots.clear()
    assert 'price_period' not in query(after)


def test_national_extrema_can_include_eligible_wa_without_profile_changes():
    from custom_components.fuel_prices_atlas.monitoring import price_statistics

    rows = [
        {'provider': 'NSW', 'canonical_fuel': 'diesel', 'price_basis': 'AUD/L', 'price_exact': '1.902'},
        {'provider': 'WA', 'canonical_fuel': 'diesel', 'price_basis': 'AUD/L', 'price_exact': '1.899', 'effective_from': '2028-02-28T22:00:00+00:00'},
    ]
    national = price_statistics(rows, {'fuel': 'diesel', 'jurisdiction': 'AU'})
    assert national['jurisdictions'] == ['NSW', 'WA']
    assert national['partial_sources'] == ['WA']
    assert national['coverage_complete'] is False
    assert any(group['lowest']['provider'] == 'WA' for group in national['temporal_groups'].values())
    state = price_statistics(rows, {'fuel': 'diesel', 'jurisdiction': 'NSW'})
    assert state['jurisdictions'] == ['NSW']


def test_wa_acquisition_age_matches_newest_document_without_changing_expiry():
    from types import SimpleNamespace
    from custom_components.fuel_prices_atlas import fuelcheck_consumer, multi_consumer
    older = document(rss(item(day='2028-02-27')), '4-today', AFTER_PUBLICATION - timedelta(hours=25))
    newer = document(rss(item(day='2028-02-29')), '11-tomorrow', AFTER_PUBLICATION)
    snapshot = snapshots.build('WA', (older, newer))
    host = SimpleNamespace(snapshots={'WA': snapshot}, states={}, options={},
        hass=SimpleNamespace(data={'_fpa_wa_use_review':{'entry':{'status':'personal_use_confirmed'}}}))
    cache = multi_consumer.Cache(fuelcheck_consumer.Cache((), enabled=True), host)
    now = AFTER_PUBLICATION + timedelta(minutes=1)
    result = cache.domain_status(now)['WA']
    assert result['acquisition_finished_at'] == newer.envelope.finished.isoformat()
    assert result['age_seconds'] == (now - newer.envelope.finished).total_seconds()


@pytest.mark.parametrize('title', [fuelwatch_wa.METRO_TITLE, 'FuelWatch daily prices'])
def test_regional_prices_use_the_same_admission_ranking_and_attribution(title):
    from types import SimpleNamespace
    from custom_components.fuel_prices_atlas import fuelcheck_consumer, multi_consumer
    from custom_components.fuel_prices_atlas.monitoring import price_statistics

    documents = []
    for product, base in (('4', '169.9'), ('11', '149.9')):
        for selector, day in (('today', '2028-02-28'), ('tomorrow', '2028-02-29')):
            metro = item(day=day, price='189.9')
            regional = (item(day=day, price=base, station='Example regional fuel')
                        .replace('Perth', 'Regional WA').replace('-31.95', '-32.30'))
            body = rss(metro, regional, title=title)
            documents.append(document(body, f'{product}-{selector}'))

    snapshot = snapshots.build('WA', documents)
    assert len(snapshot.rows) == 8
    assert snapshot.source_selections == (title,)
    assert not snapshot.rejected
    host = SimpleNamespace(snapshots={'WA': snapshot}, states={}, options={},
        hass=SimpleNamespace(data={'_fpa_wa_use_review':{'entry':{'status':'personal_use_confirmed'}}}))
    cache = multi_consumer.Cache(fuelcheck_consumer.Cache((), enabled=True), host)
    now = AFTER_PUBLICATION + timedelta(minutes=1)
    assert cache.domain_status(now)['WA']['coverage_status'] == 'coverage_unverified'
    for fuel, exact in (('diesel', '1.699'), ('premium_diesel', '1.499')):
        for mode in ('unified', 'tomorrow'):
            for ranking in ('cheapest', 'nearest'):
                result = cache.query(dict(enabled=True, mode=mode, fuel=fuel, radius_km=60,
                    origin={'latitude': -32.30, 'longitude': 115.86},
                    browse=dict(ranking=ranking, offset=0, limit=10, compact=True)), now=now)
                first, second = result['results']
                assert first['station_name'] == 'Example regional fuel'
                assert first['suburb'] == 'Regional WA'
                assert second['station_name'] == 'Example Fuel'
                assert first['price_exact'] == exact and first['source_selection'] == title
                assert first['compliance']['source'] == 'FuelWatch, Government of Western Australia'
                assert first['effective_from'].startswith('2028-02-28' if mode == 'tomorrow' else '2028-02-27')

    from custom_components.fuel_prices_atlas import monitoring, wa_support
    cache.presets['home'] = ('Home', multi_consumer.Coordinates(-32.30, 115.86))
    cache.reference_presets['home'] = cache.presets['home']
    monitor = SimpleNamespace(owner_id='owner', permitted=lambda _: False,
        hass=SimpleNamespace(data={monitoring.DATA: cache, wa_support.REVIEW_KEY: {
            'entry': {'status': 'personal_use_confirmed'},
        }}))
    monitored = monitoring.PriceMonitors.evaluate(monitor, {
        'monitors': [{'id': 'home', 'origin': 'home', 'radius': 60, 'fuel': 'diesel'}],
        'favourites': [], 'history': {}, 'statistics': None,
    }, now)
    assert monitored['monitors']['home']['cheapest'] is None
    for ranking in ('cheapest', 'nearest'):
        assert monitored['wa_monitor_preview']['home'][ranking]['station_name'] == 'Example regional fuel'

    rows = cache.eligible_projected_rows(now=now)
    national = price_statistics(rows, {'fuel': 'diesel', 'jurisdiction': 'AU'})
    assert national['temporal_groups']['daily_locked']['lowest']['station_name'] == 'Example regional fuel'
    assert national['partial_sources'] == ['WA'] and not national['coverage_complete']
