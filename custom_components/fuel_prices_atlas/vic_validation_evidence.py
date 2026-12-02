"""Bounded structural admission evidence; never source values or raw identities."""
from collections import Counter
import hashlib

MAX_SAMPLES = 16
# These are independent row exclusions already enforced by exact Core receipts.
ROW_EXCLUSIONS = frozenset(('not_reported_available', 'missing_or_null_numeric_quantity',
    'numeric_zero_meaning_unapproved', 'coordinate_discrepancy', 'station_metadata_conflict',
    'unmatched_or_rejected_brand', 'unmatched_or_rejected_station',
    'station_metadata_unresolved', 'station_metadata_regression','station_identity_continuity_conflict'))


def source_context(documents):
    return {'source_envelopes': {d.envelope.operation: d.envelope.public() for d in documents},
            'reference_generation': hashlib.sha256(''.join(
                d.envelope.operation + ':' + d.envelope.body_sha256
                for d in sorted(documents, key=lambda d:d.envelope.operation)
                if d.envelope.operation != 'prices').encode()).hexdigest()}


def canonical(publication, documents):
    """Issue counts overlap; unique excluded candidates are counted separately."""
    prepared = publication.prepared
    from .core_bridge import core_module
    same = core_module('adapters.servo_saver_vic').same
    counts = Counter(); fatal_counts = Counter(); samples = []; first_fatal = None; excluded = 0
    for candidate, decision in zip(prepared.candidates, publication.decisions, strict=True):
        codes = decision.rejection_codes
        if not codes: continue
        excluded += 1; counts.update(codes)
        fatal = [code for code in codes if code not in ROW_EXCLUSIONS]
        # Exact Core reports this for either coordinate operand. A missing
        # catalogue row accounts for one operand only. Missing embedded
        # coordinates still fail the independent check.
        if 'unmatched_or_rejected_station' in codes and 'price_coordinates_missing_or_invalid' in fatal:
            loc = candidate.embedded_station.get('location').value
            if loc.get('latitude').value is not None and loc.get('longitude').value is not None:
                fatal.remove('price_coordinates_missing_or_invalid')
        fatal_counts.update(fatal)
        item = None
        if len(samples) < MAX_SAMPLES or fatal and first_fatal is None:
            differences = []
            reference = candidate.reference_station
            if reference is not None:
                for field in ('name', 'address', 'contactPhone', 'brandId'):
                    if not same(candidate.embedded_station.get(field), reference.raw.get(field)):
                        differences.append('fuelStation.' + field)
                for field in ('latitude','longitude'):
                    embedded=candidate.embedded_station.get('location').value
                    catalogue=reference.raw.get('location').value
                    if hasattr(embedded,'get') and hasattr(catalogue,'get') and not same(embedded.get(field),catalogue.get(field)):
                        differences.append('fuelStation.location.'+field)
            # Body identity + source indexes allow exact private replay correlation.
            # Neither native station IDs nor coordinates/names/amounts are exported.
            item = {'record_path': list(decision.record_path),
                    'catalogue_row_index': reference.index if reference is not None else None,
                    'rejection_codes': list(codes), 'different_fields': differences,
                    'scope': 'snapshot_fatal' if fatal else 'record_excluded',
                    'severity': 'snapshot_error' if fatal else 'record_error',
                    'rule': 'exact_documented_provider_admission_v1'}
            if 'unmatched_or_rejected_station' in codes:
                item['station_reference_match'] = 'missing_from_validated_catalogue'
            if len(samples) < MAX_SAMPLES: samples.append(item)
        if fatal and first_fatal is None:
            first_fatal = {**item, 'first_fatal_code': fatal[0]}
    return {**source_context(documents), 'all_issue_counts': dict(sorted(counts.items())),
            'fatal_issue_counts': dict(sorted(fatal_counts.items())),
            'excluded_observations': excluded, 'eligible_observations': len(publication.core.prices),
            'issue_samples': samples, 'issue_sample_limit': MAX_SAMPLES,
            'issue_samples_truncated': excluded > MAX_SAMPLES,
            'first_fatal_condition': first_fatal,
            'publication_decision': 'reject_snapshot' if first_fatal else 'eligible_for_coverage_check',
            'published_observations': 0, 'unpublished_eligible_observations': len(publication.core.prices),
            'core_admission': 'exact_receipts_validated', 'runtime_publication': 'not_committed'}
