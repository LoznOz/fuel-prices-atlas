
from fuelpricesau.geometry_runtime import ABSJurisdictionGeometry
from fuelpricesau.provider_relevance import SearchCircle

G=ABSJurisdictionGeometry()
def hits(lat,lon,r):
    return {j for j in ('NSW','VIC','QLD','SA','WA','TAS','NT','ACT') if G.intersects_circle(j,SearchCircle(lat,lon,r))}

def test_named_abs_acceptance_cases():
    assert hits(-28.686,153.524,25)=={'NSW'}
    assert hits(-28.176,153.545,25)=={'NSW','QLD'}
    assert hits(-28.167,153.537,25)=={'NSW','QLD'}
    assert hits(-35.281,149.130,25)=={'ACT','NSW'}
    assert hits(-36.081,146.916,25)=={'NSW','VIC'}
    assert hits(-28.999,140.999,50)=={'NSW','QLD','SA'}
    assert hits(-31.677,128.883,100)=={'WA','SA'}
    assert hits(-12.463,130.846,50)=={'NT'}
    assert hits(-42.882,147.327,50)=={'TAS'}

def test_mildura_warning_case():
    assert hits(-34.185,142.162,100)=={'NSW','VIC'}

def test_unknown_jurisdiction_and_negative_radius_are_rejected():
    import pytest
    with pytest.raises(KeyError): G.intersects_circle('XX',SearchCircle(-30,150,10))
    with pytest.raises(ValueError): G.intersects_circle('NSW',SearchCircle(-30,150,-1))
