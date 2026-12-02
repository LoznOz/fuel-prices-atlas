"""Exercise the producer's disposal boundary independently of HA runtime."""

import os

import pytest

from tools.housekeeping.synthetic_ha import synthetic_config
from tools.housekeeping.workspace import Hold, inspect_tree


def test_only_owned_storage_is_disposed(tmp_path):
    protected = tmp_path / ".storage"
    protected.mkdir()
    record = protected / "genuine"
    record.write_text("keep", encoding="utf-8")
    with synthetic_config(tmp_path) as config:
        (config / ".storage" / "synthetic").write_text("disposable", encoding="utf-8")
        with pytest.raises(Hold, match="Protected entry"):
            inspect_tree(config)
    assert not config.exists()
    assert record.read_text(encoding="utf-8") == "keep"
    record.unlink()
    protected.rmdir()


def test_fixture_failure_still_disposes_owned_storage(tmp_path):
    with pytest.raises(RuntimeError, match="synthetic failure"):
        with synthetic_config(tmp_path) as config:
            (config / ".storage" / "synthetic").write_text("disposable", encoding="utf-8")
            raise RuntimeError("synthetic failure")
    assert not config.exists()


def test_replaced_storage_is_held(tmp_path):
    with pytest.raises(Hold, match="was replaced"):
        with synthetic_config(tmp_path) as config:
            storage = config / ".storage"
            storage.rename(tmp_path / "original")
            storage.mkdir()
    assert storage.is_dir()
    assert (tmp_path / "original").is_dir()
    storage.rmdir()
    (tmp_path / "original").rmdir()


def test_hard_link_is_held(tmp_path):
    original = tmp_path / "protected"
    original.write_text("keep", encoding="utf-8")
    with pytest.raises(Hold, match="Hard-linked"):
        with synthetic_config(tmp_path) as config:
            linked = config / ".storage" / "linked"
            os.link(original, linked)
    assert linked.is_file()
    assert original.read_text(encoding="utf-8") == "keep"
    linked.unlink()
    linked.parent.rmdir()


def test_unexpected_sibling_is_held(tmp_path):
    with pytest.raises(Hold, match="Unexpected files"):
        with synthetic_config(tmp_path) as config:
            sibling = config / "unexpected"
            sibling.write_text("keep", encoding="utf-8")
    assert sibling.is_file()
    sibling.unlink()
    (sibling.parent / ".storage").rmdir()
