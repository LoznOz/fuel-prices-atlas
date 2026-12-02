"""Resolve the packaged shared Core; legacy trusted development hosts still work."""
from importlib import import_module
from pathlib import Path
import json,sys
import asyncio

def _release_available():
    marker=Path(__file__).with_name('beta-release.json')
    if not marker.is_file():return False
    try:
        data=json.loads(marker.read_bytes())
        return data['schema']=='fpa.offline-beta.v1' and data['mode']=='sealed_snapshot_only' and sys.version_info>=(3,14,2)
    except (OSError,ValueError,KeyError,TypeError):return False

_BETA_AVAILABLE=_release_available()
_BUNDLED=Path(__file__).with_name('_vendor').exists()

def beta_available():return _BETA_AVAILABLE

def core_module(name):
    if _BUNDLED:
        if not beta_available():raise RuntimeError('Complete compatible offline beta package required')
        absolute=__package__+'._vendor.fuelpricesau.'+name
    else:absolute='fuelpricesau.'+name
    # Existing manually registered development hosts supply the accepted Core.
    # A normal beta install uses only the explicit packaged branch above.
    if absolute in sys.modules:return sys.modules[absolute]
    try:asyncio.get_running_loop()
    except RuntimeError:pass
    else:raise RuntimeError('Cold FPA Core imports must run in the HA import executor')
    return import_module(absolute)

def snapshot_api():return core_module('providers.vic_snapshot')
