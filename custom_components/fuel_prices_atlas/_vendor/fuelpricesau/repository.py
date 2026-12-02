
from __future__ import annotations
from dataclasses import dataclass,field
from .adapter_conformance import validate_scope_metadata
from .core_contract import ProviderBatch
from .models import ProviderId,Station,PriceObservation
from decimal import Decimal
from .exact_prices import check_cache_compatibility, validate_exact_observation, ExactPriceError

@dataclass(frozen=True,slots=True)
class ReconcileResult:
    stations_upserted:int=0
    stations_removed:int=0
    prices_upserted:int=0
    prices_removed:int=0

@dataclass(slots=True)
class InMemoryRepository:
    stations:dict[tuple[str,str],Station]=field(default_factory=dict)
    prices:dict[tuple[str,str,str],PriceObservation]=field(default_factory=dict)

    def apply_batch(self,batch:ProviderBatch)->ReconcileResult:
        """Reconcile complete scopes; price absence never deletes station metadata.

        Failed batches do nothing. Partial/geographic and incremental batches
        are upsert-only. Contradictory scope metadata fails before any mutation.
        """
        if not batch.status.succeeded:
            return ReconcileResult()
        issues=validate_scope_metadata(batch.status.provider,batch)
        if issues:
            raise ValueError("Invalid batch scope: " + ", ".join(issue.failure.value for issue in issues))
        # Preflight every collision before deletion/upsert. Legacy keys omit the
        # namespace and basis; exact data must not overwrite an incompatible key.
        staged = dict(self.prices)
        exact_keys = set()
        namespaces = {key[:2]: value.provenance.namespace for key,value in self.prices.items()
                      if type(value.price) is Decimal}
        for observation in batch.prices:
            key = (str(observation.provider), str(observation.station_id), str(observation.product.native_code))
            current = staged.get(key)
            check_cache_compatibility(current, observation)
            if type(observation.price) is Decimal:
                validate_exact_observation(observation)
                namespace = observation.provenance.namespace
                if key[:2] in namespaces and namespaces[key[:2]] != namespace:
                    raise ExactPriceError("Station namespace collision")
                namespaces[key[:2]] = namespace
                if key in exact_keys:
                    raise ExactPriceError("Duplicate exact cache observation")
                exact_keys.add(key)
            staged[key] = observation
        provider=str(batch.scope.provider)
        dataset=batch.scope.dataset
        incoming_stations={(provider,str(s.native_id)):s for s in batch.stations}
        for record in (*batch.prices, *batch.availability):
            key=(provider,str(record.station_id))
            station=incoming_stations.get(key) or self.stations.get(key)
            if batch.scope.complete and station is not None and not batch.scope.covers_jurisdiction(station.jurisdiction):
                raise ValueError("Invalid batch scope: record outside declared jurisdictions")
        station_keys={(provider,str(s.native_id)) for s in batch.stations}
        price_keys={(provider,str(p.station_id),str(p.product.native_code)) for p in batch.prices}

        removed_stations=removed_prices=0
        is_full_prices=dataset=="prices"
        is_reference=dataset=="reference"
        authoritative=batch.scope.can_reconcile_absence and batch.quarantined_count == 0

        # Authoritative removal is restricted to explicit structured jurisdiction membership.
        scope_jurisdictions=batch.scope.jurisdiction_set
        # Preserve the existing complete-reference reconciliation path. A
        # fuel-filtered reference response cannot establish station absence.
        if authoritative and is_reference:
            for key,s in list(self.stations.items()):
                if key[0]==provider and s.jurisdiction in scope_jurisdictions and key not in station_keys:
                    del self.stations[key]; removed_stations+=1
                    # Removing a station also removes its price records.
                    for pk in [x for x in self.prices if x[0]==provider and x[1]==key[1]]:
                        del self.prices[pk]; removed_prices+=1

        if authoritative and is_full_prices:
            # Use cached station membership even when a station has no returned
            # price/metadata row. Unknown membership cannot justify removal.
            for key in list(self.prices):
                station=self.stations.get(key[:2]) or incoming_stations.get(key[:2])
                in_products=batch.scope.product_subset is None or key[2] in batch.scope.product_subset
                if (key[0]==provider and station is not None
                    and station.jurisdiction in scope_jurisdictions
                    and in_products and key not in price_keys):
                    del self.prices[key]; removed_prices+=1

        for s in batch.stations:
            self.stations[(provider,str(s.native_id))]=s
        for p in batch.prices:
            self.prices[(provider,str(p.station_id),str(p.product.native_code))]=p
        return ReconcileResult(len(batch.stations),removed_stations,len(batch.prices),removed_prices)

    def stations_for_provider(self,provider:ProviderId)->tuple[Station,...]:
        return tuple(v for (p,_),v in self.stations.items() if p==str(provider))
