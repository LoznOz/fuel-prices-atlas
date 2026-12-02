"""Reusable numeric policy conformance; no provider data or transport."""
from decimal import Decimal
import math
import pytest
from custom_components.fuel_prices_atlas._vendor.fuelpricesau.coordinate_representation import equivalent

@pytest.mark.parametrize('latitude', [-90., -37.814, -12.46, 0., 35., 90.])
def test_equal_or_adjacent_valid_binary64_values(latitude):
    direction=0 if latitude else 1
    a=(Decimal(str(latitude)),Decimal('144'))
    b=(Decimal(str(math.nextafter(latitude,direction))),Decimal('144.0'))
    assert equivalent(a,b) and equivalent(b,a)
    beyond=math.nextafter(math.nextafter(latitude,direction),direction)
    assert not equivalent(a,(Decimal(str(beyond)),b[1]))

@pytest.mark.parametrize('bad', [True, '0', 0., Decimal('NaN'), Decimal('Infinity'), Decimal('90.01'), None])
def test_invalid_coordinate_values_are_not_equivalent(bad):
    assert not equivalent((bad,Decimal(144)),(bad,Decimal(144)))

def test_relation_is_not_transitive_or_geographic_or_decimal_context_dependent():
    from decimal import localcontext
    x=-37.814;y=math.nextafter(x,-90);z=math.nextafter(y,-90)
    point=lambda n:(Decimal(str(n)),Decimal(144))
    with localcontext() as c:
        c.prec=6
        assert equivalent(point(x),point(y)) and equivalent(point(y),point(z))
        assert not equivalent(point(x),point(z))
    assert not equivalent(point(x),point(x+.000001))
    assert equivalent((Decimal('-37.100'),Decimal(144)),(Decimal('-37.1'),144))
