
from fuelpricesau.models import ProviderId
from fuelpricesau.provider_relevance import SearchCircle, JurisdictionCoverage, relevant_providers

FUELCHECK=ProviderId("fuelcheck"); QLD=ProviderId("qld_fpps")

class FakeGeometry:
    def __init__(self, hits): self.hits=set(hits)
    def intersects_circle(self,jurisdiction,search): return jurisdiction in self.hits

COVERAGES=(
    JurisdictionCoverage("NSW",FUELCHECK),
    JurisdictionCoverage("ACT",FUELCHECK),
    JurisdictionCoverage("TAS",FUELCHECK),
    JurisdictionCoverage("QLD",QLD),
)

def test_single_state_search_selects_one_provider():
    r=relevant_providers(SearchCircle(-28.68,153.52,25),COVERAGES,FakeGeometry({"NSW"}))
    assert r==frozenset({FUELCHECK})

def test_cross_border_search_selects_both_providers():
    r=relevant_providers(SearchCircle(-28.2,153.5,100),COVERAGES,FakeGeometry({"NSW","QLD"}))
    assert r==frozenset({FUELCHECK,QLD})

def test_multi_jurisdiction_provider_is_deduplicated():
    r=relevant_providers(SearchCircle(-35.3,149.1,50),COVERAGES,FakeGeometry({"NSW","ACT"}))
    assert r==frozenset({FUELCHECK})

def test_relevance_is_not_configuration_aware():
    # No configured-provider input exists by design: geometry answers relevance only.
    r=relevant_providers(SearchCircle(-28.2,153.5,100),COVERAGES,FakeGeometry({"NSW","QLD"}))
    assert QLD in r
