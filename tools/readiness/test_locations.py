from copy import deepcopy
from types import SimpleNamespace as NS
from time import perf_counter

import pytest

from custom_components.fuel_prices_atlas.monitoring import PriceMonitors


def owner():
    value = PriceMonitors.__new__(PriceMonitors)
    value._closed = False
    value.config = {'revision': 7, 'monitors':[{'id':'monitor','name':'Synthetic area','origin':'home','radius':20}], 'favourites': [
        {'id': 'one', 'name': 'Synthetic station', 'identity': ['NSW', 'NSW', '1', '_', 'u91']}
    ]}
    value.data = {'favourites': {'one': {'current': {'directions': {
        'latitude': -33.8, 'longitude': 151.2}}, 'points': [object()] * 100000}}}
    value.permitted = lambda provider, viewer: viewer == 'owner'
    return value


def test_names_do_not_wait_for_monitor_lock_history_or_catalogue():
    value = owner()
    value.lock = NS(acquire=lambda: pytest.fail('must not wait for monitor work'))
    value.public = lambda *a: pytest.fail('must not build full price snapshot')
    start = perf_counter()
    snapshots = [value.public_locations('owner') for _ in range(100)]
    elapsed = perf_counter() - start
    assert snapshots[0]['favourites'][0]['name'] == 'Synthetic station'
    assert snapshots[0]['monitors']==[{'id':'monitor','name':'Synthetic area','origin':'home'}]
    assert 'points' not in snapshots[0]['values']['favourites']['one']
    assert elapsed < 1  # Broad CPU guard, not an installed-load performance claim.
    print(f'100 bounded favourite reads: {elapsed:.6f}s')


def test_mutation_privacy_unload_and_independent_output():
    value = owner()
    first = value.public_locations('owner')
    first['favourites'][0]['name'] = 'changed output'
    first['monitors'][0]['name'] = 'changed monitor'
    first['values']['favourites']['one']['location']['latitude'] = 0
    assert value.public_locations('owner')['favourites'][0]['name'] == 'Synthetic station'
    assert value.public_locations('owner')['monitors'][0]['name'] == 'Synthetic area'
    assert value.public_locations('other')['values']['favourites']['one']['location'] is None
    replacement = deepcopy(value.config)
    replacement['revision'] = 8
    replacement['favourites'] = []
    value.config = replacement
    assert value.public_locations('owner')['favourites'] == []
    value._closed = True
    with pytest.raises(ValueError, match='monitor_unavailable'):
        value.public_locations('owner')


@pytest.mark.parametrize('change', ['none', 'configuration', 'unload'])
async def test_location_http_response_rejects_replacement_during_serialisation(change):
    import json
    from yarl import URL
    from custom_components.fuel_prices_atlas.fuelcheck_view import Search
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA
    from custom_components.fuel_prices_atlas.monitoring import KEY

    coordinator = owner()
    coordinator.public_generation = lambda viewer: (coordinator.config['revision'], coordinator._closed)
    async def serialise(function, value):
        if change == 'configuration':
            coordinator.config = {**coordinator.config, 'revision': 8}
        if change == 'unload':
            coordinator._closed = True
        return function(value)
    hass = NS(data={DATA: object(), KEY: coordinator}, async_add_executor_job=serialise)
    class Request(dict):
        headers = {}
        url = URL('http://localhost/api/fuel_prices_atlas/fuelcheck_review')
        content_type = 'application/json'
        body = json.dumps({'operation': 'monitors', 'payload': {'locations_only': True}})
        content_length = len(body)
        app = {'hass': hass}
        async def text(self):
            return self.body
    request = Request(hass_user=NS(id='owner', is_active=True, is_admin=False))
    response = await Search().post(request)
    assert response.status == (200 if change == 'none' else 409)
    payload = json.loads(response.body)
    if change == 'none':
        assert payload['favourites'][0]['name'] == 'Synthetic station'
        assert 'points' not in payload['values']['favourites']['one']
    else:
        assert payload == {'error': 'search_inputs_changed'}
