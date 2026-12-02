from dataclasses import FrozenInstanceError

import pytest

import fuelpricesau
from fuelpricesau.models import NativeStationId, NativeStationNamespace, ProviderId


def identity(**changes):
    values = {
        "provider": ProviderId("fixture-provider"),
        "namespace": NativeStationNamespace("fixture.catalog-a"),
        "raw_id": "001",
    }
    values.update(changes)
    return NativeStationId(**values)


def test_normal_construction_preserves_fields():
    value = identity()
    assert value.provider == "fixture-provider"
    assert value.namespace == "fixture.catalog-a"
    assert value.raw_id == "001"


def test_plain_strings_are_valid_newtype_runtime_values():
    assert NativeStationId(
        provider="fixture-provider", namespace="fixture.catalog-a", raw_id="001"
    ) == identity()


def test_equal_components_produce_equal_identity():
    assert identity() == identity()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider", ProviderId("another-provider")),
        ("namespace", NativeStationNamespace("fixture.catalog-b")),
        ("raw_id", "002"),
    ],
)
def test_each_component_distinguishes_identity(field, value):
    assert identity(**{field: value}) != identity()


def test_identity_supports_dictionary_keys_without_namespace_collisions():
    first = identity()
    other_namespace = identity(namespace=NativeStationNamespace("fixture.catalog-b"))
    other_provider = identity(provider=ProviderId("another-provider"))
    records = {first: "first", other_namespace: "second", other_provider: "third"}
    records[identity()] = "updated"
    assert len(records) == 3
    assert records[first] == "updated"
    assert records[other_namespace] == "second"
    assert records[other_provider] == "third"
    assert hash(first) == hash(identity())


@pytest.mark.parametrize("field", ["provider", "namespace", "raw_id"])
def test_identity_fields_are_frozen(field):
    with pytest.raises(FrozenInstanceError):
        setattr(identity(), field, "replacement")


def test_identity_is_slotted():
    assert not hasattr(identity(), "__dict__")


def test_construction_requires_keywords():
    with pytest.raises(TypeError):
        NativeStationId(ProviderId("fixture-provider"), NativeStationNamespace("fixture.catalog-a"), "001")


@pytest.mark.parametrize("field", ["provider", "namespace", "raw_id"])
@pytest.mark.parametrize("value", [None, 1, 1.5, True, b"identifier"])
def test_non_string_components_are_rejected(field, value):
    with pytest.raises(TypeError, match=field):
        identity(**{field: value})


@pytest.mark.parametrize("field", ["provider", "namespace", "raw_id"])
def test_empty_components_are_rejected(field):
    with pytest.raises(ValueError, match=field):
        identity(**{field: ""})


@pytest.mark.parametrize("field", ["provider", "namespace"])
@pytest.mark.parametrize("value", [" ", "\t\n", " leading", "trailing ", " both "])
def test_whitespace_only_or_padded_provider_and_namespace_are_rejected(field, value):
    with pytest.raises(ValueError, match=field):
        identity(**{field: value})


@pytest.mark.parametrize("field", ["provider", "namespace"])
@pytest.mark.parametrize("value", ["embedded\nnewline", "embedded\x00nul", "embedded\u200bformat"])
def test_non_printable_provider_and_namespace_are_rejected(field, value):
    with pytest.raises(ValueError, match=field):
        identity(**{field: value})


@pytest.mark.parametrize("raw_id", [" ", "   ", "\t", "\n", "\t\n", " \t\r\n ", "\u00a0\u2003"])
def test_whitespace_only_raw_ids_are_rejected(raw_id):
    with pytest.raises(ValueError, match="raw_id"):
        identity(raw_id=raw_id)


@pytest.mark.parametrize("raw_id", [" abc ", " 001 ", " leading", "trailing ", "\tABC\n"])
def test_nonblank_raw_ids_with_surrounding_whitespace_are_preserved_exactly(raw_id):
    assert identity(raw_id=raw_id).raw_id == raw_id


@pytest.mark.parametrize("raw_id", ["001", "ABC", "A B", "MiXeD", "\u00e9", "e\u0301", "a\x00b"])
def test_raw_id_is_preserved_exactly(raw_id):
    assert identity(raw_id=raw_id).raw_id == raw_id


@pytest.mark.parametrize(
    ("left", "right"),
    [("001", "1"), ("MiXeD", "mixed"), ("\u00e9", "e\u0301"), (" 001 ", "001")],
)
def test_raw_id_is_not_normalized_for_equality(left, right):
    assert identity(raw_id=left) != identity(raw_id=right)


def test_namespace_is_opaque_and_not_case_folded():
    namespace = NativeStationNamespace("Fixture catalog/Register:A")
    assert identity(namespace=namespace).namespace == namespace
    assert identity(namespace=namespace) != identity(namespace=namespace.lower())


def test_jurisdiction_is_not_an_identity_field():
    with pytest.raises(TypeError, match="jurisdiction"):
        identity(jurisdiction="fixture-region")


def test_public_package_exports_reference_the_canonical_types():
    assert fuelpricesau.NativeStationId is NativeStationId
    assert fuelpricesau.NativeStationNamespace is NativeStationNamespace
    assert {"NativeStationId", "NativeStationNamespace"} <= set(fuelpricesau.__all__)
