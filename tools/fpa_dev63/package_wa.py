"""Build and verify the offline WA development ZIP against Dev65 identity3."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[2]
PREFIX = "custom_components/fuel_prices_atlas/"
BASELINE = "d666b2e0105768beaab4c9e124e01d7dfe6f1242e8489e78a3567ae4c5ac467f"
VERSION = "0.2.0b3.dev69+ownerfinal1"
VENDORED = "_vendor/fuelpricesau/adapters/fuelwatch_wa.py"
ADDED = (VENDORED, "wa_acquisition.py", "wa_cache.py")
EXPECTED_CHANGES = {
    "CORE_PROVENANCE.json", "__init__.py", "api_usage.py", "atlas_ui.js", "config_flow.py", "fuelcheck_panel.js",
    "consumer_presentation.py", "consumer_ui.js", "fuelcheck_view.py", "integration-build.json",
    "local_installation.py", "manifest.json", "monitor_ui.js", "monitoring.py",
    "multi_consumer.py", "provider_snapshots.py", "provider_transport.py", "routine_options.py", "routine_policy.py", "routine_runtime.py", "routine_storage.py", "strings.json", "support.py",
    "translations/en.json", "wa_support.py",
}


def main():
    from runpy import run_path
    run_path(str(Path(__file__).resolve().parents[2]/'tools/engineering/gates.py'))['assert_packaging_authorised'](ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    assert sha256(args.baseline.read_bytes()).hexdigest() == BASELINE

    with ZipFile(args.baseline) as prior:
        names = prior.namelist()
        assert len(names) == len(set(names)) == 187 and prior.testzip() is None
        assert all(name.startswith(PREFIX) and ".." not in Path(name).parts for name in names)
        payload = {name: (ROOT / name).read_bytes() for name in names}
        assert {name.removeprefix(PREFIX) for name in names if payload[name] != prior.read(name)} == EXPECTED_CHANGES
        for name in ADDED:
            payload[PREFIX + name] = (ROOT / PREFIX / name).read_bytes()
    assert payload[PREFIX + VENDORED] == (ROOT / "src/fuelpricesau/adapters/fuelwatch_wa.py").read_bytes()
    provenance = json.loads(payload[PREFIX + "CORE_PROVENANCE.json"])
    assert provenance["byte_identical_files"]["adapters/fuelwatch_wa.py"] == sha256(payload[PREFIX + VENDORED]).hexdigest()
    manifest = json.loads(payload[PREFIX + "manifest.json"])
    assert manifest["domain"] == "fuel_prices_atlas" and manifest["version"] == VERSION
    assert json.loads(payload[PREFIX + "integration-build.json"])["release_version"] == VERSION
    assert f"FPA_FRONTEND_BUILD='{VERSION}'".encode() in payload[PREFIX + "fuelcheck_panel.js"]
    assert f"PANEL_ASSET_VERSION='{VERSION}'".encode() in payload[PREFIX + "fuelcheck_view.py"]

    args.output_directory.mkdir(parents=True, exist_ok=True)
    target = args.output_directory / f"fuel_prices_atlas-{VERSION}.zip"
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=9) as candidate:
        for name, data in sorted(payload.items()):
            entry = ZipInfo(name, (2026, 11, 22, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            candidate.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(target) as candidate:
        assert candidate.namelist() == sorted(payload) and candidate.testzip() is None
        assert all(candidate.read(name) == data for name, data in payload.items())
    checksum = sha256(target.read_bytes()).hexdigest()
    sidecar = target.with_suffix(".zip.sha256")
    with sidecar.open("x", encoding="ascii", newline="\n") as output:
        output.write(f"{checksum}  {target.name}\n")
    print(f"{target.name}, {len(payload)} verified files, SHA-256 {checksum}")


if __name__ == "__main__":
    main()
