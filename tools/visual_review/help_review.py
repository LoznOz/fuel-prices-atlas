"""Development-only Help editorial review using the screen review server."""
from difflib import unified_diff
from hashlib import sha256
import json
from pathlib import Path
import secrets

STATUSES = ('Unreviewed', 'Approved', 'Changes required', 'Rejected')


def combine(directory, atomic_json, single_source=False):
    versions = {}
    limitations = []
    for version in ('before', 'after'):
        path = directory / version / 'help.json'
        versions[version] = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'items': {}, 'limitations': ['Capture unavailable']}
        if version != 'before' or not single_source:
            limitations.extend(version + ': ' + text for text in versions[version]['limitations'])
    if single_source:
        limitations.append('Single published source; no comparison baseline selected.')
    items = {}
    for key in sorted(set(versions['before']['items']) | set(versions['after']['items'])):
        before, after = (versions[v]['items'].get(key) for v in ('before', 'after'))
        current = after.get('text') if after else None
        item = dict(id=key, title=(after or before)['title'], provider=(after or before).get('provider'),
                    before=before.get('text') if before else None, after=current,
                    digest=sha256(current.encode()).hexdigest() if current is not None else None, captures={})
        for version, entry in (('before', before), ('after', after)):
            for device, capture in (entry or {}).get('captures', {}).items():
                item['captures'].setdefault(device, {})[version] = {**capture, 'path': version + '/' + capture['path']}
        items[key] = item
    atomic_json(directory / 'help-manifest.json', dict(items=items, limitations=limitations))


def inventory(directory):
    path = directory / 'help-manifest.json'
    if not path.is_file():
        return {'items': {}, 'limitations': ['Help capture is unavailable for this revision.']}
    value = json.loads(path.read_text(encoding='utf-8'))
    for key, item in value['items'].items():
        text = item.get('after')
        expected = sha256(text.encode()).hexdigest() if isinstance(text, str) else None
        if key != item['id'] or item.get('digest') != expected:
            raise ValueError('Help content digest mismatch')
        item['diff'] = ''.join(unified_diff((item.get('before') or '').splitlines(True),
                                           (text or '').splitlines(True),
                                           fromfile='Previous implementation', tofile='Current implementation'))
    return value


def save(manifest, directory, history, payload, api):
    with api.history_lock(history):
        events = api.read_history(history)
        item = inventory(directory)['items'].get(payload.get('id'))
        if item is None or payload.get('digest') != item['digest']:
            raise ValueError('Help content changed. Reload before saving.')
        decision, comment, proposed = (payload.get(k) for k in ('decision', 'comment', 'proposed'))
        if (decision not in STATUSES or not isinstance(comment, str) or len(comment) > 5000 or
                not isinstance(proposed, str) or len(proposed) > 32000):
            raise ValueError('Invalid Help review fields')
        if decision == 'Approved' and item.get('after') is None:
            raise ValueError('Unavailable Help cannot be approved')
        latest = next((v for v in reversed(events) if v['id'] == item['id']), None)
        if payload.get('previous_event') != (latest['event'] if latest else None):
            raise ValueError('This Help entry changed in another tab. Reload before saving.')
        event = dict(event=secrets.token_hex(12), id=item['id'], digest=item['digest'],
                     revision=manifest['revision'], build=manifest['after']['version'],
                     decision=decision, comment=comment, proposed=proposed, at=api.now())
        api.atomic_json(history, events + [event])
        return event


def render(manifest, directory, token):
    proof = manifest.get('verification', {})
    presentation = manifest.get('review') or dict(status='historical', version=manifest['after']['version'],
        intended_version=None, source_commit=proof.get('commit'), generated_at=manifest['after'].get('captured_at'))
    data = dict(manifest=inventory(directory), revision=manifest['revision'], token=token,
                presentation=presentation, single_source=manifest.get('review',{}).get('single_source',False),
                builds=dict(before=manifest.get('before',{}).get('version'),after=manifest['after']['version']))
    encoded = json.dumps(data).replace('<', '\\u003c')
    template = Path(__file__).with_name('help-review.html').read_text(encoding='utf-8')
    return template.replace('%%DATA%%', encoded).encode()
