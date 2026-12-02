"""Seal the consolidated component from the reviewed Git inventory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT=Path(__file__).resolve().parents[2]
PREFIX='custom_components/fuel_prices_atlas/'
VERSION=json.loads((ROOT/PREFIX/'manifest.json').read_text())['version']
# Complete authoritative library packages are retained, including contract
# helpers. A manifest must not describe files silently stripped from the ZIP.
SOURCE_ONLY=set()


def require(condition,message):
    if not condition:raise ValueError(message)


def assemble(output):
    from runpy import run_path
    gates=run_path(str(Path(__file__).resolve().parents[2]/'tools/engineering/gates.py'))
    acceptance=gates['assert_packaging_authorised'](ROOT)
    command=['git','-c',f'safe.directory={ROOT.as_posix()}','-C',str(ROOT)]
    require(not subprocess.check_output(command+['status','--porcelain','--',PREFIX],text=True).strip(),
            'Checkpoint the reviewed component before packaging')
    tracked=set(subprocess.check_output(command+['ls-files','--',PREFIX],text=True).splitlines())
    names=sorted(tracked-SOURCE_ONLY)
    actual={p.relative_to(ROOT).as_posix() for p in (ROOT/PREFIX).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    require(actual==tracked,'Unreviewed component files')
    require(all(not (ROOT/name).is_symlink() and not name.endswith(('.zip','.bin','.har','.env','.log')) for name in names),'Unexpected artifact')
    payload={name:(ROOT/name).read_bytes() for name in names}
    sealed=gates['canonical']({name.removeprefix('custom_components/'):sha256(body).hexdigest() for name,body in payload.items()})
    require(sealed==acceptance['package_sha256'],'Component changed after acceptance')
    manifest=json.loads(payload[PREFIX+'manifest.json'])
    require(manifest['domain']=='fuel_prices_atlas' and manifest['version']==VERSION,'Manifest mismatch')
    require(json.loads(payload[PREFIX+'integration-build.json'])['release_version']==VERSION,'Build mismatch')
    for name in ('fuelcheck_panel.js','fuelcheck_view.py'):
        require(VERSION.encode() in payload[PREFIX+name],'Runtime version mismatch')
    require((ROOT/'LICENSE').read_bytes()==payload[PREFIX+'LICENSE'],'Licence mismatch')
    provenance=json.loads(payload[PREFIX+'LIBRARY_PROVENANCE_STARTUP04.json'])
    authoritative={row['path']:row['sha256'] for row in provenance['files']}
    require(sha256(payload[PREFIX+'_vendor/fuelpricesau/data/ABS_ATTRIBUTION.md']).hexdigest()==authoritative['data/ABS_ATTRIBUTION.md'],'ABS notice mismatch')
    require(not output.exists(),'Fresh output directory required; accepted deliveries cannot be overwritten')
    output.mkdir(parents=True,exist_ok=False)
    target=output/f'fuel_prices_atlas-{VERSION}.zip'
    with ZipFile(target,'x',compression=ZIP_DEFLATED,compresslevel=9) as archive:
        for name,body in payload.items():
            info=ZipInfo(name,(2026,11,28,0,0,0));info.external_attr=0o100644<<16
            archive.writestr(info,body,compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(target) as archive:
        require(archive.testzip() is None and archive.namelist()==names,'ZIP inventory failure')
        require(all(archive.read(name)==body for name,body in payload.items()),'ZIP byte mismatch')
    digest=sha256(target.read_bytes()).hexdigest()
    target.with_suffix('.zip.sha256').write_text(f'{digest}  {target.name}\n',encoding='ascii')
    inventory={name:sha256(body).hexdigest() for name,body in payload.items()}
    (output/'component-sha256.json').write_text(json.dumps(inventory,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(package=target.name,sha256=digest,files=len(names)),indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('output',type=Path)
    parser.add_argument('--version',default=VERSION)
    args=parser.parse_args();VERSION=args.version
    assemble(args.output)
