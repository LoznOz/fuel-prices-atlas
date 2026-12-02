"""Victoria presentation facts. No transport, eligibility policy or inferred dates.

Only the documented per-fuel price-change instant is supplied by the caller.
Other provider timestamps remain unknown until their semantics are evidenced.
"""
from datetime import datetime
from .provider_snapshots import utc

LABEL = 'Victoria — 24-hour-delayed public data'
BLOCKER = 'vic_current_terms_and_derived_use_permission_unverified'


def facts(*, source_price_changed_at=None, retrieved_at=None, now=None):
    def instant(value):
        return utc(value).isoformat() if value is not None else None

    changed, retrieved = instant(source_price_changed_at), instant(retrieved_at)
    if now is not None:
        now = utc(now)
    return dict(
        source='Service Victoria — Servo Saver', label=LABEL,
        publication_delay_hours=24, publication_model='unverified',
        source_price_changed_at=changed, data_retrieved_at=retrieved,
        retailer_submitted_at=None, price_effective_at=None,
        dataset_published_at=None, dataset_generated_at=None,
        source_price_age_seconds=(now-utc(source_price_changed_at)).total_seconds()
            if now is not None and source_price_changed_at is not None else None,
        acquisition_age_seconds=(now-utc(retrieved_at)).total_seconds()
            if now is not None and retrieved_at is not None else None,
        live_pump_price_and_availability_confirmed=False,
        timestamp_note='Price changed is a provider field; submission, effective and publication times are unknown.',
    )


def readiness():
    from . import provider_compliance as pc
    policy=pc.REGISTRY['policies'][pc.binding('VIC')]
    return dict(label=LABEL, publication_delay_hours=24,
                publication_model='unverified', activation_blocker=policy.get('activation_blocker'),
                implementation_readiness=policy.get('readiness'),
                live_pump_price_and_availability_confirmed=False,
                price_status_message=LABEL+'. Live pump price & availability is not confirmed. Live activation requires separate authority.')
