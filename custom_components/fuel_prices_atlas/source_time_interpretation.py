"""Scoped NSW v2 inference for presentation/provenance, never price eligibility.

Decision TZ-FINAL-20261029: retained NSW DST-gap records plus independent UTC
transport correlation, corroborated by TAS transition records/client convention.
This is a strong inference, not a provider declaration or event-meaning binding.
"""
from datetime import UTC, datetime
from .core_bridge import core_module

EVIDENCE='FPA-ENH-008/TZ-FINAL-20261029'
METHOD='nsw-fuelcheck-v2-inferred-utc-v1'

def timezone_metadata(selector):
    if selector!='NSW':
        return {'source_timezone':'unknown','source_timezone_interpretation':
            {'status':'unknown','operational_use':False}}
    return {'source_timezone':'UTC','source_timezone_interpretation':{
        'status':'inferred','confidence':'strong','method':METHOD,'evidence_reference':EVIDENCE,
        'scope':'NSW-side FuelCheck v2 provisional source domain, including ACT records',
        'event_meaning':'unknown','operational_use':False}}

def source_projection(selector,raw,acquired):
    """Preserve raw source elsewhere; never fill authoritative source_instant.

    Future, unsupported, undated or invalid acquisition cases withhold the
    derived instant. Eligible-cache decisions remain acquisition-based.
    """
    metadata=timezone_metadata(selector)
    value=None;reason=None
    if selector!='NSW':reason='outside_reviewed_inference_scope'
    else:
        parsed=core_module('adapters.nsw_provisional_v2').wall_time(raw)
        if parsed is None:reason='unsupported_source_time'
        elif type(acquired) is not datetime or acquired.utcoffset() is None:
            reason='trusted_acquisition_instant_required'
        else:
            candidate=parsed.replace(tzinfo=UTC)
            if candidate>acquired.astimezone(UTC):reason='source_after_acquisition'
            else:value=candidate.isoformat()
    return {**metadata,'source_update_zone':'UTC (inferred; event meaning unknown)' if selector=='NSW' else 'unknown',
        'inferred_source_instant':value,'source_time_interpretation_hold':reason}
