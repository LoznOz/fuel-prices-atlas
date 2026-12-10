"""Explicit exact quantity conversions; no country, FX, provider or HA policy.

Price amounts use their declared currency's major unit. A source minor-unit
scale belongs in existing exact provenance, before these functions are called.
Non-terminating volume ratios remain rational; rounding is presentation-only.
"""
from decimal import Decimal
from fractions import Fraction
import math

from .exact_prices import PriceBasis

_LITRES = {'L': Fraction(1), 'mL': Fraction(1, 1000),
           'US gal': Fraction(3785411784, 1000000000),
           'imp gal': Fraction(454609, 100000)}
_KILOMETRES = {'km': Fraction(1), 'm': Fraction(1, 1000),
               'mi': Fraction(1609344, 1000000)}


def _exact(value):
    if type(value) not in (int, Decimal, Fraction):
        raise ValueError('exact_measurement_required')
    if type(value) is Decimal and not value.is_finite() or value < 0:
        raise ValueError('invalid_measurement')
    return Fraction(value)


def convert_price(amount, source, target):
    """Return the exact amount per target volume, in the same currency only.

    An unqualified gallon is deliberately unsupported: US and imperial gallons
    differ. Unknown quantities and cross-currency comparisons are not inferred.
    """
    if type(source) is not PriceBasis or type(target) is not PriceBasis:
        raise ValueError('explicit_price_basis_required')
    source.__post_init__()
    target.__post_init__()
    if source.currency != target.currency:
        raise ValueError('incompatible_currency')
    if source.denominator_unit not in _LITRES or target.denominator_unit not in _LITRES:
        raise ValueError('unsupported_volume_basis')
    original = _exact(source.denominator_quantity) * _LITRES[source.denominator_unit]
    desired = _exact(target.denominator_quantity) * _LITRES[target.denominator_unit]
    if original <= 0 or desired <= 0:
        raise ValueError('invalid_volume_basis')
    return _exact(amount) * desired / original


def convert_distance(value, source, target):
    """Convert explicit straight-line distance units without changing geometry."""
    if source not in _KILOMETRES or target not in _KILOMETRES:
        raise ValueError('unsupported_distance_unit')
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError('invalid_measurement')
        value = Decimal(str(value))  # Distances may be calculated binary floats.
    return _exact(value) * _KILOMETRES[source] / _KILOMETRES[target]


def basis_label(basis):
    """Stable numeric measurement label; never a localized comparison key."""
    if type(basis) is not PriceBasis:
        raise ValueError('explicit_price_basis_required')
    basis.__post_init__()
    if basis.denominator_quantity == 1:
        return basis.currency + '/' + basis.denominator_unit
    return f'{basis.currency}/({basis.denominator_quantity} {basis.denominator_unit})'
