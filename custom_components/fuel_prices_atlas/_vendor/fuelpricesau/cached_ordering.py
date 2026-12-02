"""Shared exact consumer ordering after independently validated eligibility.

Does not admit observations, change temporal classes or compare incompatible
price bases. Callers supply homogeneous AUD/L projections and unrounded Core
distances. Canonical repositories and their stricter query paths remain intact.
"""
def ordered(rows,*,ranking,limit,offset=0):
    if ranking not in ('nearest','cheapest') or type(limit) is not int or not 1<=limit<=100:raise ValueError('invalid_ordering')
    if type(offset) is not int or offset<0:raise ValueError('invalid_offset')
    def key(item):
        r,d=item
        leading=(r.price,d) if ranking=='cheapest' else (d,r.price)
        return (*leading,r.station_name.casefold(),r.provider,r.source_domain,r.station_code,r.native_product)
    return tuple(sorted(rows,key=key)[offset:offset+limit])
