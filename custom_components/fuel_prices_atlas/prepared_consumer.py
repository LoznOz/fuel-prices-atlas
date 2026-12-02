"""Bounded preparation for one immutable consumer generation; no I/O/dispatch.

Proofs bind the actual frozen observation/station objects, never just source hashes.
Every eligibility read still checks its clock, mode and current policy. Requests
retain their own generation while a replacement is prepared. Mutable response
metadata is copied; permission decisions and mandatory notices are never cached.
"""
from copy import deepcopy
from collections import OrderedDict
import json
from datetime import datetime, timedelta, timezone
from threading import RLock
from zoneinfo import ZoneInfo

from . import provider_snapshots as sources

declarations = sources.core_module('exact_declarations')
models = sources.core_module('models')


def _reusable(observation, station):
    """Unknown/mutable adapter objects keep their original full-check path."""
    if type(observation) is not models.PriceObservation or type(station) is not models.Station:
        return False
    provenance = observation.provenance
    declaration = provenance.declaration_receipt
    admission = provenance.admission_receipt
    stamps = (observation.retrieved_at, provenance.retrieval_started_at,
              provenance.retrieval_finished_at, provenance.source_instant,
              declaration.retrieval_started_at, declaration.retrieval_finished_at,
              admission.source_changed_at)
    # A frozen datetime can still contain an application-defined mutable tzinfo.
    return all(type(stamp) is datetime and type(stamp.tzinfo) in (timezone, ZoneInfo)
               for stamp in stamps)


class PreparedGeneration:
    def __init__(self):
        self._lock = RLock()
        self._admitted = {}
        self._geography = {}
        self._geography_revision = None
        self._references = {}
        self._scopes = OrderedDict()
        self._scope_revision = None

    def scope(self, domains, origin, radius):
        from . import consumer_presentation as presentation
        geometry=presentation.geometry()
        # Loaded boundary objects are immutable. Reload/replacement, metadata
        # revision or implementation replacement starts a distinct cache key.
        revision=(geometry,type(geometry).intersects_circle,id(geometry._features),
                  json.dumps(geometry.metadata,sort_keys=True))
        def intersects(code,circle):
            key=(revision,code,circle.latitude,circle.longitude,circle.radius_km)
            with self._lock:
                if self._scope_revision!=revision:
                    self._scopes.clear()
                    self._scope_revision=revision
                if key not in self._scopes:
                    value=geometry.intersects_circle(code,circle)
                    self._scopes[key]=value
                    while len(self._scopes)>32:self._scopes.popitem(last=False)
                self._scopes.move_to_end(key)
                return self._scopes[key]
        # Only immutable geometric booleans are cached; current status and
        # permissions/recovery members are projected anew on every read.
        return presentation.scope(domains,origin,radius,intersects)

    def eligibility_reader(self,now):
        # A reader is used by one synchronous request, never retained by a
        # generation or shared with another request/thread.
        prepared={}
        def policy():
            if not prepared:
                p=sources.exact.DelayedEligibilityPolicy(as_of=now,
                    fresh_for=timedelta(hours=24),expire_after=sources.MAX_AGE['VIC'],
                    providers=(sources.vic.PROVIDER,))
                prepared.update(policy=p,signature=self._signature(p))
            return prepared['policy']
        def assess(p,observation,station):
            return self._assess_prepared(p,observation,station,prepared['signature'])
        return lambda row,mode:sources._eligibility(row,mode,now,assess,policy)

    def eligibility(self, row, mode, now):
        return sources._eligibility(row, mode, now, self._assess_delayed)

    def _assess_delayed(self, policy, observation, station):
        return self._assess_prepared(policy,observation,station,self._signature(policy))

    def _signature(self,policy):
        # Construction validates the policy too; keep its public assess semantics.
        policy.validate()
        signature = (type(policy), policy.policy_id, policy.fresh_for,
                     policy.expire_after, policy.providers,
                     tuple(getattr(sources.exact, name) for name in
                           ('MIN_DELAY','ADMISSION_ID','VIC_AUTHORITY_SHA256','NAMESPACE_POLICY','GEOGRAPHY_POLICY','TIME_POLICY')),
                     tuple(getattr(declarations, name) for name in
                           ('VIC_LOCATOR','VIC_VERSION','VIC_AUTHORITY_SHA256','VIC_OPERATION','VIC_PRICE_FIELD','VIC_PRODUCTS')),
                     type(policy).assess, sources.exact._digest, declarations._digest,
                     sources.exact.ProviderAdmissionReceipt.validate,
                     sources.exact.ProviderAdmissionReceipt.validate_provenance,
                     sources.exact.ProviderAdmissionReceipt.validate_observation,
                     sources.exact.ProviderAdmissionReceipt.validate_station,
                     declarations.ProviderDeclarationReceipt.validate,
                     declarations.ProviderDeclarationReceipt.validate_provenance)
        return signature

    def _assess_prepared(self,policy,observation,station,signature):
        key = (id(observation), id(station))
        with self._lock:
            proof = self._admitted.get(key)
            if (proof is None or proof[0] is not observation or proof[1] is not station
                    or proof[2] != signature):
                value = policy.assess(observation, station)
                # Keep strong references against object-ID reuse. Failed checks
                # never create a proof. New/replaced objects get the full check.
                if _reusable(observation, station):
                    self._admitted[key] = (observation, station, signature)
                return value
        # Freshness and clock rollback are not immutable admission properties.
        from .core_bridge import core_module
        exact = sources.exact
        age = exact._elapsed(policy.as_of, observation.retrieved_at)
        if age < timedelta(0):
            raise core_module('exact_prices').ExactPriceError('Acquisition after delayed query time')
        freshness = core_module('fixtures').FreshnessState
        if age > policy.expire_after:
            return freshness.EXPIRED
        return freshness.FRESH if age <= policy.fresh_for else freshness.STALE

    def geography(self, point):
        from .vic_beta import _classifier
        classifier = _classifier()
        revision = (classifier.sha256, classifier.states, type(classifier).classify)
        key = (id(classifier), revision, point.latitude, point.longitude)
        with self._lock:
            if self._geography_revision != (id(classifier), revision):
                self._geography.clear()
                self._geography_revision = (id(classifier), revision)
            if key not in self._geography:
                self._geography[key] = classifier.classify(point)
            return dict(self._geography[key])

    def references(self, candidate):
        """Same reference rows/order as row_metadata, indexed once per bundle."""
        from .provider_compliance import source_value
        documents = candidate.receipt.sources[2:]
        key = tuple(id(document) for document in documents)
        with self._lock:
            cached = self._references.get(key)
            if cached is None or any(a is not b for a, b in zip(cached[0], documents)):
                indexes = []
                for document in documents:
                    operation = document.acquisition.operation.value
                    field = {'fuel_types':'FuelId', 'brands':'BrandId'}.get(operation)
                    if field is None:
                        continue
                    values = {}
                    for row in document.rows:
                        identity = row.raw.get(field).value
                        values.setdefault(identity, []).append(
                            {'operation':operation, 'fields':source_value(row.raw)})
                    indexes.append((operation, values))
                cached = (tuple(documents), indexes)
                self._references[key] = cached
            identities = {'fuel_types':candidate.raw.get('FuelId').value,
                          'brands':candidate.reference_station.raw.get('B').value}
            return deepcopy([row for operation, values in cached[1]
                             for row in values.get(identities[operation], ())])
