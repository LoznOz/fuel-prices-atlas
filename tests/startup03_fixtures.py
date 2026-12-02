"""Authored evidence fixtures for independent Core acceptance, never live data."""
from datetime import UTC,datetime
from decimal import Decimal
from hashlib import sha256
from fuelpricesau.exact_prices import PriceBasis,PriceProvenance,SourceField,TimeMeaning,exact_observation
from fuelpricesau.models import CanonicalProduct,Coordinates,ProviderProduct,Station,TemporalClass
from fuelpricesau.repository import InMemoryRepository

NOW=datetime(2026,11,29,0,30,tzinfo=UTC)
def exact_repository(amount='180.00'):
    # Explicit synthetic unit/currency/time meaning, not a FuelCheck production
    # binding. Unlike the legacy float fixture, this enters the exact codec.
    product=ProviderProduct('fuelcheck','U91','Authored U91',CanonicalProduct.U91)
    provenance=PriceProvenance(provider='fuelcheck',namespace='SYNTHETIC.NSW.v1',station_id='A',
        native_product='U91',source_amount=Decimal(amount),source_unit=SourceField(True,'c/L'),
        source_currency=SourceField(True,'AUD'),source_timestamp=SourceField(True,'2026-11-29T11:30:00+11:00'),
        acquisition_id=sha256(b'SYNTHETIC source '+amount.encode()).hexdigest(),source_index=0,
        encoding_id='synthetic.cents-per-litre',encoding_version='1',multiplier=Decimal('0.01'),
        encoding_basis=PriceBasis('AUD',Decimal('1'),'L'),retrieval_started_at=NOW,retrieval_finished_at=NOW,
        source_instant=datetime.fromisoformat('2026-11-29T11:30:00+11:00'),time_meaning=TimeMeaning.OBSERVED,
        source_timezone=SourceField(True,'Australia/Sydney'))
    observation=exact_observation(product=product,provenance=provenance,temporal_class=TemporalClass.CURRENT)
    station=Station('fuelcheck','A','Authored station',Coordinates(-28.6,153.6),jurisdiction='NSW')
    repo=InMemoryRepository();repo.stations[('fuelcheck','A')]=station
    repo.prices[('fuelcheck','A','U91')]=observation
    return repo

def family_body(amount='199.9',stamp='30/09/2026 12:34:56'):
    return ('{"stations":[{"code":"123","state":"NSW",'
        '"name":"Authored station","brand":"Authored","address":"Authored address",'
        '"location":{"latitude":-28.1,"longitude":153.2}}],'
        '"prices":[{"stationcode":"123","state":"NSW","fueltype":"PDL","price":'+amount+
        ',"lastupdated":"'+stamp+'"}]}').encode()
