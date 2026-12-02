"""Assemble Dev71 from the verified Dev70 package inventory and source tree."""

import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[2]
PREFIX = 'custom_components/fuel_prices_atlas/'
BASELINE = 'd6aec0f28ad190b6decde8fc6ac826605581c2a48b77d3f97b3e17d37a5a17e5'
VERSION = '0.2.0b3.dev71+owner1'
EXPECTED_CHANGES = {
    'atlas_ui.js', 'consumer_ui.js', 'fuelcheck_panel.js', 'fuelcheck_view.py',
    'integration-build.json', 'manifest.json', 'monitor_ui.js', 'multi_consumer.py', 'provider_snapshots.py', 'support.py',
}


def assemble(baseline, output):
    from runpy import run_path
    run_path(str(Path(__file__).resolve().parents[2]/'tools/engineering/gates.py'))['assert_packaging_authorised'](ROOT)
    if not __debug__:
        raise RuntimeError('Package verification requires Python assertions')
    assert sha256(baseline.read_bytes()).hexdigest() == BASELINE
    with ZipFile(baseline) as prior:
        names = prior.namelist()
        assert len(names) == len(set(names)) == 190 and prior.testzip() is None
        assert all(name.startswith(PREFIX) and '..' not in PurePosixPath(name).parts for name in names)
        payload = {name: (ROOT / name).read_bytes() for name in names}
        changed = {name.removeprefix(PREFIX) for name in names if payload[name] != prior.read(name)}
        assert changed == EXPECTED_CHANGES, changed ^ EXPECTED_CHANGES

    manifest = json.loads(payload[PREFIX + 'manifest.json'])
    assert manifest['domain'] == 'fuel_prices_atlas' and manifest['version'] == VERSION
    assert json.loads(payload[PREFIX + 'integration-build.json'])['release_version'] == VERSION
    for name in ('fuelcheck_panel.js', 'fuelcheck_view.py'):
        assert VERSION.encode() in payload[PREFIX + name]
    vendor = payload[PREFIX + '_vendor/fuelpricesau/adapters/fuelwatch_wa.py']
    assert vendor == (ROOT / 'src/fuelpricesau/adapters/fuelwatch_wa.py').read_bytes()
    provenance = json.loads(payload[PREFIX + 'CORE_PROVENANCE.json'])
    assert provenance['byte_identical_files']['adapters/fuelwatch_wa.py'] == sha256(vendor).hexdigest()

    output.mkdir(parents=True, exist_ok=True)
    target = output / f'fuel_prices_atlas-{VERSION}.zip'
    with ZipFile(target, 'x', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, body in sorted(payload.items()):
            entry = ZipInfo(name, (2026, 11, 22, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, body, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as archive:
        assert archive.namelist() == sorted(payload) and archive.testzip() is None
        assert all(archive.read(name) == body for name, body in payload.items())

    digest = sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.zip.sha256').write_text(f'{digest}  {target.name}\n', encoding='ascii', newline='\n')
    (output / 'component-sha256.json').write_text(json.dumps({
        name: sha256(body).hexdigest() for name, body in sorted(payload.items())
    }, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(f'{target.name}, {len(payload)} verified files, SHA-256 {digest}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    assemble(args.baseline, args.output)
