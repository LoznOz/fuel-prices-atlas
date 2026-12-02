"""Reproduce the sealed Dev72 NT2 ZIP from this tree and its pinned inventory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[2]
VERSION = "0.2.0b3.dev72+nt2"
DIGEST = "3fa4db3b5b0c0e9074b31c3fde3900cc95413fb3a28c51b5c2caba8b3fc213c4"
PREFIX = "custom_components/fuel_prices_atlas/"
INVENTORY = Path(__file__).with_name("nt2-component-sha256.json")


def rebuild(directory):
    from runpy import run_path
    run_path(str(Path(__file__).resolve().parents[2]/'tools/engineering/gates.py'))['assert_packaging_authorised'](ROOT)
    inventory = json.loads(INVENTORY.read_bytes())
    if len(inventory) != 196:
        raise ValueError("Unexpected sealed inventory size")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"fuel_prices_atlas-{VERSION}.zip"
    checksum = target.with_suffix(".zip.sha256")
    if target.exists() or checksum.exists():
        raise FileExistsError(target)
    with NamedTemporaryFile(dir=directory, suffix=".zip", delete=False) as temporary:
        scratch = Path(temporary.name)
    try:
        with ZipFile(scratch, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
            for name, expected in sorted(inventory.items()):
                source = ROOT / name
                parts = PurePosixPath(name).parts
                if not name.startswith(PREFIX) or ".." in parts or source.resolve() != source:
                    raise ValueError(f"Unsafe sealed source path: {name}")
                body = source.read_bytes()
                if sha256(body).hexdigest() != expected:
                    raise ValueError(f"Sealed source hash differs: {name}")
                entry = ZipInfo(name, (2026, 11, 23, 0, 0, 0))
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry, body, compress_type=ZIP_DEFLATED, compresslevel=9)
        with ZipFile(scratch) as archive:
            if archive.testzip() is not None or set(archive.namelist()) != set(inventory):
                raise ValueError("Rebuilt ZIP failed integrity verification")
        if sha256(scratch.read_bytes()).hexdigest() != DIGEST:
            raise ValueError("Output differs from the sealed byte-for-byte NT2 checksum")
        # A hard link gives create-if-absent semantics without overwriting an existing package.
        target.hardlink_to(scratch)
        with checksum.open("x", encoding="ascii", newline="\n") as result:
            result.write(f"{DIGEST}  {target.name}\n")
    finally:
        scratch.unlink()
    print(f"{target.name}: {len(inventory)} entries, SHA-256 {DIGEST}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    rebuild(cli.parse_args().output)
