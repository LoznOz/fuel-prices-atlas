"""Measurement contract for the Australian Atlas feed and existing HA series."""
from decimal import Decimal

from .core_bridge import core_module

PriceBasis = core_module('exact_prices').PriceBasis
basis_label = core_module('measurements').basis_label

# An explicit comparison scope and a fixed unit for existing Recorder series.
# Neither the winning provider nor HA distance preferences can change this unit.
AU_BASIS = PriceBasis('AUD', Decimal(1), 'L')
AU_PRICE_UNIT = basis_label(AU_BASIS)


def australian_row(row):
    """Accept only values explicitly admitted for the existing AUD/L series."""
    return row is not None and row.get('price_basis') == AU_PRICE_UNIT
