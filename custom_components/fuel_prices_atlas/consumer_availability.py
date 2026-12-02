"""Read explicit stock reports from retained consumer documents; never acquire."""
from datetime import UTC,datetime
from . import provider_snapshots as snapshots


def unavailable_keys(snapshot,now):
    """A missing/expired/uninterpretable response cannot assert unavailable fuel."""
    if snapshot.provider not in ('QLD','VIC'):return frozenset()
    docs={d.envelope.operation:d for d in snapshot.documents}
    prices=docs.get('prices');end=prices.envelope.finished if prices else None
    if end is None or not end<=now<=end+snapshots.MAX_AGE[snapshot.provider]:return frozenset()
    parsed={key:snapshots.validate_document(snapshot.provider,doc) for key,doc in docs.items()}
    adapter=snapshots.qld if snapshot.provider=='QLD' else snapshots.vic
    prepared=adapter.prepare_prices(parsed['prices'],stations=parsed['stations'],types=parsed.get('types'),brands=parsed.get('brands'))
    result=set()
    for candidate in prepared.candidates:
        if not candidate.accepted or candidate.identity is None or candidate.product is None:continue
        unavailable=candidate.unavailable_sentinel if snapshot.provider=='QLD' else candidate.availability.value is False
        if not unavailable:continue
        product=candidate.product.canonical
        canonical=product.value if product else 'u91' if snapshot.provider=='QLD' and candidate.product.native_code=='2' and candidate.product.native_name=='Unleaded' else None
        if canonical:result.add((snapshot.provider,str(candidate.identity.namespace),candidate.identity.raw_id,canonical))
    return frozenset(result)
