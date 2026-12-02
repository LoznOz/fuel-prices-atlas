"""Read-only HA onboarding presentation for registered, configurable connectors.

Availability comes from the live native registry, never from this guide inventory.
No credential values, discovery, acquisition, or persistent preferences.
"""
from functools import lru_cache
from copy import deepcopy
import json
from pathlib import Path


@lru_cache(maxsize=1)
def guides():
    return json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf-8'))


def catalog(definitions):
    from .routine_policy import POLICIES, defaults
    result = []
    for definition in definitions:
        guide = guides().get(definition.service)
        if guide is None:
            continue  # Unknown rights/setup guidance never advertise availability.
        view = definition.presentation
        labels = dict(view.credential_labels) if view else {}
        provider = next((p for p, value in POLICIES.items()
                         if value['service'] == definition.service), None)
        if provider is None:
            continue
        result.append({**deepcopy(guide), 'service': definition.service, 'provider': provider,
            'title': view.provider_title if view else definition.title,
            'regions': list(definition.regions),
            'credentials': [{'field': key, 'label': labels.get(key, key), 'required': True}
                            for key in definition.credential_fields],
            'defaults': defaults(provider),
            'minimum_minutes': POLICIES[provider]['minimum_minutes'],
            'maximum_ceiling': POLICIES[provider]['maximum_ceiling']})
    return result
