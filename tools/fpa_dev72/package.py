"""Seal one Dev72 ZIP using the accepted Dev71 inventory and explicit additions."""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[2]
PREFIX = 'custom_components/fuel_prices_atlas/'
VERSION = '0.2.0b3.dev72+nt2'
BASELINE = '6fe2eb63d403c3578254559f0521790d10d680d2b4c4e6c4fcf0fd1627f644ba'
ADDITIONS = {
    'LICENSE', 'LICENSE-Lucide.txt', 'THIRD_PARTY_NOTICES.md',
    '_vendor/fuelpricesau/data/ABS_ATTRIBUTION.md', 'nt_runtime.py', 'nt_snapshots.py',
}
SOURCE_ONLY = {'_vendor/fuelpricesau/fuelcheck_fixture.py'}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def assemble(baseline, output):
    from runpy import run_path
    run_path(str(Path(__file__).resolve().parents[2]/'tools/engineering/gates.py'))['assert_packaging_authorised'](ROOT)
    require(sha256(baseline.read_bytes()).hexdigest() == BASELINE, 'Dev71 baseline hash mismatch')
    with ZipFile(baseline) as prior:
        names = set(prior.namelist())
        require(len(names) == len(prior.namelist()) == 190 and prior.testzip() is None, 'Dev71 inventory mismatch')
        require(all(name.startswith(PREFIX) and '..' not in PurePosixPath(name).parts for name in names),
                'Dev71 contains an unexpected path')
        names.update(PREFIX + name for name in ADDITIONS)
        payload = {name: (ROOT / name).read_bytes() for name in sorted(names)}
        changed = {name.removeprefix(PREFIX) for name in prior.namelist() if prior.read(name) != payload[name]}
        for name in ('_vendor/fuelpricesau/adapters/fuelwatch_wa.py', '_vendor/nsw_tas_fuel/LICENSE'):
            require(name not in changed, f'Protected source differs from Dev71: {name}')

    component = ROOT / PREFIX
    actual = {path.relative_to(ROOT).as_posix() for path in component.rglob('*')
              if path.is_file() and '__pycache__' not in path.parts}
    require(actual == names | {PREFIX + name for name in SOURCE_ONLY}, 'Unexpected component source inventory')
    manifest = json.loads(payload[PREFIX + 'manifest.json'])
    require(manifest['domain'] == 'fuel_prices_atlas' and manifest['version'] == VERSION, 'Package manifest mismatch')
    require(json.loads(payload[PREFIX + 'integration-build.json'])['release_version'] == VERSION, 'Build record mismatch')
    for name in ('fuelcheck_panel.js', 'fuelcheck_view.py'):
        require(VERSION.encode() in payload[PREFIX + name], f'Runtime version mismatch: {name}')
    require((ROOT / 'LICENSE').read_bytes() == payload[PREFIX + 'LICENSE'], 'MIT notice variant in component')
    require((ROOT / 'src/fuelpricesau/data/ABS_ATTRIBUTION.md').read_bytes() ==
            payload[PREFIX + '_vendor/fuelpricesau/data/ABS_ATTRIBUTION.md'], 'ABS attribution differs')
    require(all(not path.is_symlink() for path in (ROOT / name for name in names)), 'Unexpected symbolic link')
    require(all(not name.endswith(('.zip', '.bin', '.xlsx', '.pdf', '.har', '.env')) for name in names),
            'Development or private artefact in component')

    output.mkdir(parents=True, exist_ok=True)
    target = output / f'fuel_prices_atlas-{VERSION}.zip'
    with ZipFile(target, 'x', compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, body in payload.items():
            entry = ZipInfo(name, (2026, 11, 23, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, body, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as archive:
        require(archive.namelist() == list(payload) and archive.testzip() is None, 'Dev72 archive integrity failure')
        require(all(archive.read(name) == (ROOT / name).read_bytes() for name in payload),
                'Archive and source bytes differ')

    digest = sha256(target.read_bytes()).hexdigest()
    inventory = {name: sha256(body).hexdigest() for name, body in payload.items()}
    target.with_suffix('.zip.sha256').write_text(f'{digest}  {target.name}\n', encoding='ascii', newline='\n')
    (output / 'component-sha256.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(f'{target.name}, {len(payload)} verified source files, SHA-256 {digest}')
    print(f'{len(changed)} modified Dev71 files and {len(ADDITIONS)} approved additions')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    assemble(args.baseline, args.output)
