"""Own the private storage created by one offline pytest fixture."""

from contextlib import contextmanager
import os
from pathlib import Path
from tempfile import mkdtemp

import pytest

from tools.housekeeping.workspace import (
    Hold,
    ancestors,
    check_default_stream,
    exclusive_delete_probe,
    file_snapshot,
    inspect_tree,
    plain,
)


@contextmanager
def synthetic_config(parent):
    """Allocate a fresh test config and dispose of only its own storage."""
    ancestors(parent, reject_git=True)
    root = Path(mkdtemp(prefix="synthetic-ha-", dir=parent))
    storage = root / ".storage"
    storage.mkdir()
    identities = {}
    for path in (root, storage):
        info = plain(path, True)
        if not info.st_ino:
            raise Hold(f"Cannot establish synthetic Home Assistant directory identity: {path}")
        identities[path] = (info.st_dev, info.st_ino)
    try:
        yield root
    finally:
        def snapshot():
            ancestors(storage, reject_git=True)
            check_default_stream(root)
            for path, expected in identities.items():
                info = plain(path, True)
                if (info.st_dev, info.st_ino) != expected:
                    raise Hold(f"Synthetic Home Assistant directory was replaced: {path}")
            if set(root.iterdir()) != {storage}:
                raise Hold(f"Unexpected files outside synthetic Home Assistant storage: {root}")
            return inspect_tree(storage)

        tree = snapshot()
        if os.name == "nt":
            for path in (root, storage):
                exclusive_delete_probe(path)
            for name in (*tree["dirs"], *tree["files"]):
                exclusive_delete_probe(storage / name)
        if snapshot() != tree:
            raise Hold(f"Synthetic Home Assistant storage changed during teardown: {storage}")
        for name, expected in tree["files"].items():
            path = storage / name
            ancestors(path.parent, reject_git=True)
            if file_snapshot(path) != expected:
                raise Hold(f"Synthetic Home Assistant file changed before disposal: {path}")
            if os.name == "nt":
                exclusive_delete_probe(path)
            path.unlink()
        for name in sorted(tree["dirs"], key=lambda name: len(Path(name).parts), reverse=True):
            path = storage / name
            ancestors(path, reject_git=True)
            path.rmdir()
        storage.rmdir()
        root.rmdir()


@pytest.fixture
def synthetic_ha_config(tmp_path):
    with synthetic_config(tmp_path) as root:
        yield root
