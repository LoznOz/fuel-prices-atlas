"""Check the source layout for an Atlas Marketplace release without publishing."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[2]
DOMAIN = "fuel_prices_atlas"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def verify_tag(tag, version, prerelease):
    number = r"(?:0|[1-9][0-9]*)"
    pattern = rf"v{number}\.{number}\.{number}"
    if prerelease:
        pattern += rf"(?:a|b|rc){number}"
    require(re.fullmatch(pattern, tag) and version == tag,
            "Release tag must match the version exactly and use the selected v-prefixed channel")


def verify(root, tag, prerelease):
    component = root / "custom_components" / DOMAIN
    require(sorted(item.name for item in component.parent.iterdir()) == [DOMAIN], "Expected one component")
    metadata = read(root / "hacs.json")
    manifest = read(component / "manifest.json")
    require(metadata["name"] == manifest["name"] == "Fuel Prices Atlas", "Repository or integration name")
    require(re.fullmatch(r"20\d\d\.\d{1,2}\.\d+", metadata["homeassistant"]), "Missing Core release floor")
    require(not any(key in metadata for key in ("hacs", "zip_release", "filename", "content_in_root",
                                                "persistent_directory")), "Expected integration source layout")
    require(manifest["domain"] == DOMAIN and manifest["config_flow"] is True, "Domain or config-flow mismatch")
    require(manifest["categories"] == ["local_services"], "Catalog category mismatch")
    for key in ("documentation", "issue_tracker"):
        require(manifest[key].startswith("https://github.com/LoznOz/fuel-prices-atlas"), key)
    require(manifest["codeowners"] and manifest["integration_type"] and manifest["iot_class"], "Manifest ownership/type")
    require((component / "__init__.py").is_file() and (component / "config_flow.py").is_file(), "Missing integration entry point")
    translation = read(component / "translations/en.json")
    for step in ("consumer_country", "consumer_jurisdiction", "consumer_defaults", "credentials"):
        require(step in translation["config"]["step"], f"Missing English flow: {step}")
    brand = component / "brand"
    pins = read(brand / "branding-v5.json")["assets"]
    for name, pin in pins.items():
        raw = (brand / name).read_bytes()
        require(sha256(raw).hexdigest() == pin["sha256"], f"Brand hash mismatch: {name}")
        require(raw[:16] == b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" and
                list(struct.unpack(">II", raw[16:24])) == pin["size"], f"Invalid PNG: {name}")
    require(pins["icon.png"]["size"] == [256, 256] and pins["icon@2x.png"]["size"] == [512, 512], "Brand sizes")
    require(not (component / "strings.json").exists(), "Ship finished translations for a custom integration")
    require(manifest["version"] == read(component / "integration-build.json")["release_version"], "Build/version mismatch")
    if tag is not None:
        verify_tag(tag, manifest["version"], prerelease)
    print(f"PASS Atlas source layout, metadata, English flow and brand pins. Minimum {metadata['homeassistant']}.")
    print(f"PASS matching release version {tag}." if tag else "Readiness snapshot only. Release tag gate not run.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Proposed exact GitHub release tag, required at release acceptance")
    parser.add_argument("--prerelease", action="store_true")
    args = parser.parse_args()
    if args.prerelease and args.tag is None:
        parser.error("--prerelease requires --tag")
    verify(ROOT, args.tag, args.prerelease)
