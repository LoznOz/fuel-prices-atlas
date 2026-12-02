"""Regression coverage for the first Atlas API activity request."""
import asyncio
import json
from pathlib import Path
import sys
from threading import get_ident
from types import SimpleNamespace

import pytest
from yarl import URL

from custom_components.fuel_prices_atlas.fuelcheck_view import Search


class UsageRequest(dict):
    headers = {}
    url = URL('http://localhost/api/fuel_prices_atlas/fuelcheck_review')
    content_type = 'application/json'
    body = '{"operation":"api_usage","payload":{"time_zone":"Australia/Perth"}}'
    content_length = len(body)

    def __init__(self, hass, *, admin=True):
        super().__init__(hass_user=SimpleNamespace(is_active=True, is_admin=admin))
        self.app = {'hass': hass}

    async def text(self):
        return self.body


@pytest.mark.parametrize('policy_file', ('valid', 'missing', 'corrupt'))
async def test_first_and_overlapping_usage_reads_keep_file_io_in_worker(monkeypatch, policy_file):
    from custom_components.fuel_prices_atlas.fuelcheck_consumer import DATA

    module = 'custom_components.fuel_prices_atlas.api_usage'
    monkeypatch.delitem(sys.modules, module, raising=False)
    reads = []
    event_loop = get_ident()
    original_read = Path.read_text

    def read_text(path, *args, **kwargs):
        if path.name == 'api_usage_policies.json':
            reads.append(get_ident())
            assert reads[-1] != event_loop
            if policy_file == 'missing':
                raise FileNotFoundError(path.name)
            if policy_file == 'corrupt':
                return '{"schema":"fpa.api_usage_policy.v1","providers":{'
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'read_text', read_text)
    hass = SimpleNamespace(data={DATA: object()}, async_add_executor_job=asyncio.to_thread)
    for response in await asyncio.gather(*(Search().post(UsageRequest(hass)) for _ in range(4))):
        assert response.status == 200
        result = json.loads(response.body)
        assert result['history_provider_requests'] == 0
        assert len(result['providers']) == 4
        for item in result['providers']:
            assert item['provider_account_remaining'] is None
            assert bool(item['policy_evidence_reviewed_on']) == (policy_file == 'valid')
            if policy_file != 'valid':
                assert 'installed component files' in item['policy_notes']
    assert len(reads) == 1
