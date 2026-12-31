"""Check release version matching without creating Git refs."""

from awesomeversion import AwesomeVersion, AwesomeVersionStrategy
import pytest

from tools.marketplace import verify_release
from tools.marketplace.verify_release import verify_tag


@pytest.mark.parametrize(("version", "prerelease"), [
    ("v1.2.3", False), ("v1.2.3a1", True), ("v1.2.3b1", True), ("v1.2.3rc1", True),
])
def test_guard_compatible_versions_are_loadable(version, prerelease):
    verify_tag(version, version, prerelease)
    accepted = [
        AwesomeVersionStrategy.CALVER, AwesomeVersionStrategy.SEMVER,
        AwesomeVersionStrategy.SIMPLEVER, AwesomeVersionStrategy.BUILDVER,
        AwesomeVersionStrategy.PEP440,
    ]
    assert str(AwesomeVersion(version, ensure_strategy=accepted)) == version
    if prerelease:
        assert AwesomeVersion(version) < AwesomeVersion("v1.2.3")


@pytest.mark.parametrize(("tag", "version", "prerelease"), [
    ("1.2.3", "1.2.3", False),
    ("v1.2.3", "1.2.3", False),
    ("v1.2.3", "v1.2.4", False),
    ("v1.2.3", "v1.2.3", True),
    ("v1.2.3b1", "v1.2.3b1", False),
    ("v1.2.3.dev1", "v1.2.3.dev1", False),
    ("v1.2.3+build", "v1.2.3+build", False),
    ("v01.2.3", "v01.2.3", False),
    ("v1.2.3b01", "v1.2.3b01", True),
])
def test_wrong_channel_mismatch_and_development_versions_are_rejected(tag, version, prerelease):
    with pytest.raises(ValueError, match="Release tag"):
        verify_tag(tag, version, prerelease)


def test_tester_release_is_an_update_from_previous_beta():
    """HA's pinned comparator does not order a beta.dev suffix as PEP 440 does."""
    previous = AwesomeVersion('v0.2.0b5')
    development = AwesomeVersion('v0.2.0b6.dev8')
    tester = AwesomeVersion('v0.2.0b6')
    assert development < previous  # Negative witness for the rejected tag.
    assert previous < tester
    assert development < tester
    verify_tag('v0.2.0b6', 'v0.2.0b6', True)
    assert tester < AwesomeVersion('v0.2.0b7')
    verify_tag('v0.2.0b7', 'v0.2.0b7', True)
    assert AwesomeVersion('v0.2.0b7') < AwesomeVersion('v0.2.0b8')
    verify_tag('v0.2.0b8', 'v0.2.0b8', True)
    with pytest.raises(ValueError, match='Release tag'):
        verify_tag('v0.2.0b6.dev8', 'v0.2.0b6.dev8', True)


def test_full_gate_requires_build_and_manifest_parity(monkeypatch):
    read = verify_release.read
    build_version = "v1.2.3"

    def versioned_read(path):
        data = read(path)
        if path.name == "manifest.json":
            data["version"] = "v1.2.3"
        elif path.name == "integration-build.json":
            data["release_version"] = build_version
        return data

    monkeypatch.setattr(verify_release, "read", versioned_read)
    verify_release.verify(verify_release.ROOT, "v1.2.3", False)
    build_version = "1.2.3"
    with pytest.raises(ValueError, match="Build/version mismatch"):
        verify_release.verify(verify_release.ROOT, "v1.2.3", False)
