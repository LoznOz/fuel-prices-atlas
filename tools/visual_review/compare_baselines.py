"""Report changed, missing and new captures against an approved visual manifest.

Both manifests use fpa.visual-review.v1 and live beside their images directory.
Compare like-for-like captures only; a mismatch needs review, not a baseline update.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def captures(path):
    manifest = json.loads(path.read_bytes())
    if manifest.get('schema') != 'fpa.visual-review.v1':
        raise ValueError(f'Unexpected manifest schema: {path}')
    root = path.resolve().parent
    result = {}
    for item in manifest['items']:
        for engine, pair in item['captures'].items():
            key = f'{item["id"]}:{engine}'
            record = pair['after']
            target = (root / record['path']).resolve()
            if not target.is_relative_to(root / 'images') or key in result:
                raise ValueError(f'Unsafe or duplicate capture: {key}')
            digest = sha256(target.read_bytes()).hexdigest()
            if record['sha256'] != digest:
                raise ValueError(f'PNG does not match manifest: {key}')
            result[key] = (item['dimensions'], digest)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('approved', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    approved, candidate = captures(args.approved), captures(args.candidate)
    changed = sorted(key for key in approved.keys() & candidate.keys() if approved[key] != candidate[key])
    missing = sorted(approved.keys() - candidate.keys())
    new = sorted(candidate.keys() - approved.keys())
    print(json.dumps({'matched':len(approved.keys() & candidate.keys()) - len(changed),
                      'changed':changed, 'missing':missing, 'new':new}, indent=2))
    raise SystemExit(1 if changed or missing or new else 0)
