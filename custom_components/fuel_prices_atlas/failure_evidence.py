"""Small, allowlisted failure descriptions; never retain provider content."""

from .provider_transport import AcquisitionError
from .provider_snapshots import SourceDocumentRejected

_OPERATIONS=frozenset(('brands','types','stations','prices','full','reference','oauth','token',
    *(f'{product}-{day}' for product in (1,2,4,5,6,10,11) for day in ('today','tomorrow'))))
_STAGES=frozenset(('preflight','acquisition','document_validation','cache_load',
    'bundle_validation','publication_authorization'))
_RULES={
    'invalid_body':('A valid provider response body','The decoder rejected the body; the precise structural cause was not recorded.'),
    'unsupported_response_shape':('A supported provider response structure','The decoder rejected the response structure.'),
    'source_provenance_conflict':('Matching source provenance and acquisition context','The source provenance did not match.'),
    'provider_error_response':('A provider data response','The decoder identified a provider error response.'),
    'authentication_failure':('An authorised provider response','The provider response indicated an authentication failure.'),
    'access_rejected':('A response permitted by the provider','The provider refused access; the reason is not established by HTTP 403 alone.'),
    'rate_limited':('A response within provider limits','The provider response indicated rate limiting.'),
    'timeout':('The network request and response body to finish within the cumulative network budget',
        'The network budget expired; local accounting and processing are measured separately.'),
    'local_operation_timeout':('The local accounting or processing operation to complete within its bounded wait',
        'The local wait expired; any durable worker must finish draining before ownership is released.'),
    'body_read_error':('A complete response body','The body read failed before completion.'),
    'body_size_limit':('A response body within the 32 MiB limit','The received body exceeded that limit.'),
    'content_type_rejected':('The documented response content type','The response content type was not accepted.'),
    'http_status_rejected':('A successful HTTP response','The HTTP response status was not accepted.'),
    'connection_error':('A completed connection and response','The connection operation failed.'),
    'qld_reviewed_product_conflict':('The reviewed fuel identifier and name to agree','The supplied product reference conflicted with the reviewed mapping.'),
    'wa_response_period_conflict':('The response period to match the requested day','The response period conflicted with the requested day.'),
    'wa_no_independent_price_rows':('At least one independently usable price row when items are present','No independent price rows passed the selection checks.'),
    'invalid_wa_rss_xml':('Valid FuelWatch RSS XML','The RSS document could not be parsed.'),
    'unsupported_rss':('A supported FuelWatch RSS structure','The RSS structure was not supported.'),
    'invalid_wa_xml_encoding':('Supported XML encoding','The response encoding was not accepted.'),
    'xml_declarations_forbidden':('XML without disallowed declarations','A disallowed XML declaration was present.'),
    'invalid_wa_copyright':('The expected source notice','The source notice was invalid.'),
    'unreviewed_wa_scope':('The reviewed FuelWatch scope','The source scope did not match the reviewed scope.'),
    'cause_unconfirmed':('A completed and accepted operation','The available evidence does not establish the specific cause.'),
}


def describe(provider,operation,stage,error):
    """Describe known facts only; arbitrary error text and source data never leave."""
    provider=provider if provider in ('NSW','TAS','ACT','QLD','VIC','WA','NT') else 'other'
    operation=operation if operation in _OPERATIONS else 'other'
    stage=stage if stage in _STAGES else 'unknown'
    reason='cause_unconfirmed';outcome='unknown_outcome';transport_stage=None;status=None;content=None
    if isinstance(error,AcquisitionError):
        transport_stage=error.stage;status=error.http_status;content=error.content_type
        if error.reason in _RULES:
            reason=error.reason
            if reason=='http_status_rejected' and status==401:
                reason='authentication_failure'
            elif reason=='http_status_rejected' and status==403:
                reason='access_rejected'
            elif reason=='http_status_rejected' and status==429:
                reason='rate_limited'
            if reason in ('timeout','body_read_error','connection_error','body_size_limit'):
                outcome='transport_failure'
            elif reason in ('http_status_rejected','content_type_rejected','authentication_failure','access_rejected','rate_limited'):
                outcome='response_rejected'
            elif reason.startswith('wa_') or reason in ('invalid_wa_rss_xml','unsupported_rss',
                    'invalid_wa_xml_encoding','xml_declarations_forbidden','invalid_wa_copyright','unreviewed_wa_scope'):
                outcome='validation_rejected'
    elif isinstance(error,SourceDocumentRejected) and error.reason_code in _RULES:
        reason=error.reason_code;outcome='validation_rejected'
    elif type(error) is ValueError and error.args==('qld_reviewed_product_conflict',):
        reason='qld_reviewed_product_conflict';outcome='validation_rejected'
    expected,observed=_RULES[reason]
    return {'schema':'fpa.failure.evidence.v1','provider':provider,'operation':operation,
        'processing_stage':stage,'transport_stage':transport_stage,'reason_code':reason,
        'lifecycle_outcome':outcome,'http_status':status,'content_type_category':content,
        'expected_condition':expected,'observed_condition':observed,
        'impact':'This attempt did not publish new prices; any earlier saved prices remain subject to expiry.',
        'next_action':'Use the recorded recovery status and share sanitised diagnostics if assistance is needed.'}


def public(value):
    """Rebuild a safe projection; never trust arbitrary values read from storage."""
    if type(value) is not dict or value.get('schema')!='fpa.failure.evidence.v1':return None
    reason=value.get('reason_code')
    if type(reason) is not str or reason not in _RULES:return None
    expected,observed=_RULES[reason]
    provider=value.get('provider');operation=value.get('operation');stage=value.get('processing_stage')
    transport=value.get('transport_stage');status=value.get('http_status');content=value.get('content_type_category')
    outcome=value.get('lifecycle_outcome');request=value.get('request_id')
    return {'provider':provider if provider in ('NSW','TAS','ACT','QLD','VIC','WA','NT') else 'other',
        'operation':operation if type(operation) is str and operation in _OPERATIONS else 'other',
        'processing_stage':stage if type(stage) is str and stage in _STAGES else 'unknown',
        'transport_stage':transport if transport in ('preflight','connection_or_headers','response_metadata','body_stream','body_finalisation') else None,
        'reason_code':reason,'lifecycle_outcome':outcome if outcome in ('transport_failure','response_rejected','validation_rejected','unknown_outcome') else 'unknown_outcome',
        'http_status':status if type(status) is int and 100<=status<=599 else None,
        'request_id':request if type(request) is int and 0<request<1000000000 else None,
        'content_type_category':content if content in ('json','xml','other','missing') else None,
        'expected_condition':expected,'observed_condition':observed,
        'impact':'This attempt did not publish new prices; earlier saved prices remain subject to expiry.',
        'next_action':'Use the recovery status and share sanitised diagnostics if assistance is needed.'}
