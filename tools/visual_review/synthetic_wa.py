"""Offline FuelWatch fixture shared by acquisition and native HA tests."""
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from yarl import URL

from custom_components.fuel_prices_atlas.provider_transport import ORIGINS

METRO_TITLE = 'FuelWatch Prices For All Metro Regions'


def item(day='2028-02-29', price='179.9', station='Example Fuel'):
    return (f'<item><date>{day}</date><price>{price}</price>'
            f'<trading-name>{station}</trading-name><address>1 Example Street</address>'
            '<location>Perth</location><brand>Example</brand>'
            '<latitude>-31.95</latitude><longitude>115.86</longitude></item>')


def rss(*items, title=METRO_TITLE):
    return (f'<rss version="2.0"><channel><title>{title}</title>'
            + ''.join(items) + '</channel></rss>').encode()


class SyntheticWAFeed:
    def __init__(self):
        self.requests = []

    def get(self, url, *, params, middlewares, allow_redirects, **kwargs):
        target = URL(url)
        if (str(target.origin()) != ORIGINS['WA'] or target.path != '/fuelwatch/fuelWatchRSS'
                or allow_redirects is not False or params.get('Day') not in ('today', 'tomorrow')):
            raise ValueError('synthetic_provider_endpoint_rejected')
        day = datetime.now(UTC).astimezone(ZoneInfo('Australia/Perth')).date()
        if params['Day'] == 'tomorrow':
            day += timedelta(days=1)
        body = rss(item(day=day.isoformat()))

        async def send(_request):
            self.requests.append(dict(params))
            async def chunks(_size):
                yield body
            return SimpleNamespace(status=200, headers={'Content-Type': 'application/rss+xml'},
                                   content=SimpleNamespace(iter_chunked=chunks))

        @asynccontextmanager
        async def response():
            handler = send
            for middleware in reversed(middlewares):
                following = handler
                async def call(request, middleware=middleware, following=following):
                    return await middleware(request, following)
                handler = call
            yield await handler(SimpleNamespace(url=target))
        return response()
