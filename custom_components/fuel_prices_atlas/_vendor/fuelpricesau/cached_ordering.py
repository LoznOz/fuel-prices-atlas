"""Shared exact consumer ordering after independently validated eligibility.

Does not admit observations, change temporal classes or compare incompatible
price bases. Callers supply explicitly declared comparable projections and
unrounded kilometre Core distances. Historical unannotated projections retain
their prevalidated homogeneous-basis contract; no currency is inferred for them.
Canonical repositories and their stricter query paths remain intact.
"""
from .exact_prices import PriceBasis
from .measurements import convert_price


def ordered(rows,*,ranking,limit,offset=0):
    if ranking not in ('nearest','cheapest') or type(limit) is not int or not 1<=limit<=100:raise ValueError('invalid_ordering')
    if type(offset) is not int or offset<0:raise ValueError('invalid_offset')
    values = list(rows)
    bases = {getattr(row, 'basis', None) for row, distance in values}
    if None in bases and len(bases) > 1:
        raise ValueError('explicit_price_basis_required')
    declared = bases - {None}
    if any(type(basis) is not PriceBasis for basis in declared):
        raise ValueError('invalid_price_basis')
    for basis in declared:
        basis.__post_init__()
    if len({basis.currency for basis in declared}) > 1:
        raise ValueError('incompatible_currency')
    target = next(iter(declared), None)
    convert = len(declared) > 1
    if not declared:
        units = {getattr(row, 'unit', None) for row, distance in values}
        if len(units) > 1:
            raise ValueError('incompatible_price_basis')
    def key(item):
        r,d=item
        price = convert_price(r.price, r.basis, target) if convert else r.price
        leading=(price,d) if ranking=='cheapest' else (d,price)
        return (*leading,r.station_name.casefold(),r.provider,r.source_domain,r.station_code,r.native_product)
    values.sort(key=key)
    return tuple(values[offset:offset+limit])
