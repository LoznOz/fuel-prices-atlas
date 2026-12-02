"""Resolve the co-distributed FuelCheck client in this exact package namespace.

Standalone: nsw_tas_fuel. Vendored: the sibling under the same vendor parent.
No fallback to Atlas, ambient top-level aliases or a second client type family.
"""
from importlib import import_module

def module(name=''):
    if name not in ('','client','native_batch','diagnostics','lossless'):
        raise ValueError('unsupported_native_client_module')
    parent=__package__.rpartition('.')[0]
    qualified=(parent+'.' if parent else '')+'nsw_tas_fuel'
    return import_module(qualified+('.'+name if name else ''))
