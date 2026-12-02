"""Coordinate representation comparison; never identity, distance or money.

Original int/Decimal operands stay untouched. A connector must explicitly opt
into this versioned policy after reviewing its source's numeric representation.
"""
from decimal import Decimal
from math import nextafter

POLICY = 'binary64-adjacent-coordinate-representation-v1'


def valid_point(value):
    return (type(value) is tuple and len(value) == 2
            and all(type(v) in (int, Decimal) and Decimal(v).is_finite()
                    and -bound <= v <= bound for v, bound in zip(value, (90, 180))))


def equivalent(left, right):
    """Finite bounded points whose binary64 projections differ by <= one step.

    Not transitive: compare against an anchored source point, never chain or
    cluster neighbours. Equal Decimal values retain their distinct encodings.
    """
    if not valid_point(left) or not valid_point(right):
        return False
    for a, b in zip(left, right):
        x, y = float(a), float(b)
        if x != y and nextafter(x, y) != y:
            return False
    return True
