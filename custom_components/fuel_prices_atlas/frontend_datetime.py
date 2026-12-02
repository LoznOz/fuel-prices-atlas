"""Compose public frontend code with the shared date/time utility, without an endpoint."""
from pathlib import Path


def script(name):
    """Names are internal constants, never request input. Each module has its own scope."""
    root = Path(__file__).parent
    return (root / 'frontend_datetime.js').read_text(encoding='utf-8') + '\n' + ('\n'.join((root / f).read_text(encoding='utf-8') for f in ('consumer_ui.js','atlas_ui.js','monitor_ui.js')) + '\n' if name == 'fuelcheck_panel.js' else '') + (root / name).read_text(encoding='utf-8')
