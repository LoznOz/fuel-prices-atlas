"""Offline QLD transport for the isolated native HA verification worker.

Only authored payloads are returned. The real client still owns its middleware,
request reservation, response accounting, validation and publication.
"""
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
import json
import logging
from types import SimpleNamespace
from yarl import URL

from custom_components.fuel_prices_atlas.provider_transport import ORIGINS, PATHS


def payloads(now, station_count=1):
    # Adapted from tools/provider_validation/test_identity_continuity.py.
    site = dict(S=1, A='1 Synthetic Street', N='Synthetic station', B=1,
                P='4000', G1=1, G2=1, G3=1, G4=1, G5=1,
                Lat=-28.86, Lng=153.56)
    if not 1 <= station_count <= 2048: raise ValueError('synthetic station count out of range')
    sites = [site]
    prices = [{'SiteId': 1, 'FuelId': 14, 'Price': 1599,
               'TransactionDateUtc': (now - timedelta(minutes=1)).isoformat(), 'CollectionMethod': 'Q'}]
    for number in range(2, station_count + 1):
        sites.append(dict(S=number, A=f'{number} Synthetic Street', N=f'Synthetic station {number}',
                          B=1, P='4720', G1=1, G2=1, G3=1, G4=1, G5=1, Lat=-23.5, Lng=148.0))
        prices.append({'SiteId': number, 'FuelId': 14, 'Price': 2599,
                       'TransactionDateUtc': (now - timedelta(minutes=1)).isoformat(), 'CollectionMethod': 'Q'})
    return {
        'brands': {'Brands': [{'BrandId': 1, 'Name': 'Synthetic brand'}]},
        'types': {'Fuels': [{'FuelId': 14, 'Name': 'Premium Diesel'}]},
        'stations': {'S': sites},
        'prices': {'SitePrices': prices},
    }


class Response:
    status = 200
    headers = {'Content-Type': 'application/json'}

    def __init__(self, body):
        self.body = body
        self.content = self

    async def iter_chunked(self, size):
        yield self.body

    def close(self):
        pass


class SyntheticQLDSession:
    """Implement the aiohttp middleware contract without a network request."""
    def __init__(self, clock=lambda: datetime.now(UTC), station_count=1):
        self.operations = []
        self.clock = clock
        self.station_count = station_count

    @asynccontextmanager
    async def request(self, method, url, *, middlewares, **kwargs):
        target = URL(url)
        if method != 'GET' or str(target.origin()) != ORIGINS['QLD']:
            raise ValueError('synthetic_provider_endpoint_rejected')
        operation = next((op for op, path in PATHS['QLD'].items() if path == target.path), None)
        if operation is None or kwargs.get('allow_redirects') is not False:
            raise ValueError('synthetic_provider_endpoint_rejected')
        request = SimpleNamespace(url=target)

        async def send(_request):
            self.operations.append(operation)
            body = json.dumps(payloads(self.clock(), self.station_count)[operation]).encode()
            return Response(body)

        handler = send
        for middleware in reversed(middlewares):
            following = handler
            async def call(req, middleware=middleware, following=following):
                return await middleware(req, following)
            handler = call
        try:
            response = await handler(request)
        except Exception:
            logging.getLogger(__name__).exception('Synthetic QLD %s middleware failed', operation)
            raise
        logging.getLogger(__name__).info('Synthetic QLD %s response delivered', operation)
        yield response

    def get(self, url, **kwargs):
        return self.request('GET', url, **kwargs)
