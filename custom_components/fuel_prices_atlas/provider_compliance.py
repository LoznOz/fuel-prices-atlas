"""Provider-neutral private-use gates. Declarations own source-specific rules.

Human review evidence is an attestation, never machine-established legal truth.
No network, credentials, account discovery, quota changes or automatic deletion.
"""
from datetime import UTC,datetime,timedelta
from uuid import uuid4
from decimal import Decimal
from pathlib import Path
import hashlib,json,re

REGISTRY=json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf-8'))
if REGISTRY['schema']!='fpa.compliance.declarations.v1':raise ValueError('compliance_declaration_schema')
for policy in REGISTRY['policies'].values():
    for notice in policy['notices']:
        if hashlib.sha256(notice['text'].encode()).hexdigest()!=notice['sha256']:
            raise ValueError('compliance_notice_integrity')

FIELDS=frozenset(('policy_revision','licence_sha256','authorisation','personal_use_confirmed',
    'owner_user_id','private_surfaces_reviewed','usage_audit_acknowledged','retention_acknowledged',
    'notice_year','notice_year_basis','notice_year_evidence','review_reference','reviewed_at','valid_until'))

class ComplianceError(ValueError):pass


class InvalidComplianceReview(ComplianceError):
    """A malformed review with diagnostics limited to the declared schema."""

    def __init__(self, value):
        super().__init__('invalid_compliance_review')
        if type(value) is not dict:
            self.shape = {'mapping_required': True}
        else:
            self.shape = {
                'missing_fields': sorted(FIELDS.difference(value)),
                'unexpected_fields': bool(value.keys() - FIELDS),
            }

REVIEW_OPTION='provider_use_review'

def review_for_entry(entry,policy_id):
    """Restore only the review associated with this existing connection.

    This never interprets saved credentials as permission or creates a grant.
    Invalid/missing reviews remain held by the existing engine.
    """
    review=entry.options.get(REVIEW_OPTION)
    if (type(review) is not dict or set(review)!={'policy_id','account_id','connection_id','controls'}
        or review['policy_id']!=policy_id or review['account_id']!=entry.data.get('account_id')
        or review['connection_id']!=entry.data.get('connection_id')):return {}
    try:return parse_controls(review['controls'])
    except ComplianceError:return {}

def acknowledged_review(policy_id,entry,owner_id,*,now=None):
    """Called only after explicit UI acknowledgement; internal fields are derived.

    The review duration is an FPA engineering safeguard, not a provider duty or
    retention period. Existing revision, expiry and stop-use gates are unchanged.
    """
    p=REGISTRY['policies'][policy_id]
    if p.get('intended_use_verified') is not True:
        raise ComplianceError(p.get('activation_blocker') or 'compliance_assessment_unverified')
    preliminary=reason(policy_id,{},action='metadata',now=now)
    if preliminary!='compliance_review_missing':raise ComplianceError(preliminary)
    a=p['acknowledgement'];now=now or datetime.now(UTC)
    if p.get('notice_year_required') is False:
        c=dict(policy_revision=p['revision'],licence_sha256=p['licence_sha256'],authorisation='authorised',
            personal_use_confirmed=True,owner_user_id=owner_id,private_surfaces_reviewed=True,
            usage_audit_acknowledged=True,retention_acknowledged=True,notice_year=None,
            notice_year_basis='not_required_by_notice',notice_year_evidence=p['assessment_reference'],
            review_reference='HA options acknowledgement '+uuid4().hex,reviewed_at=now.isoformat(),
            valid_until=(now+timedelta(seconds=a['review_validity_seconds'])).isoformat())
        require(policy_id,c,action='metadata',now=now)
        return dict(policy_id=policy_id,account_id=entry.data['account_id'],connection_id=entry.data['connection_id'],controls=c)
    c=dict(policy_revision=p['revision'],licence_sha256=p['licence_sha256'],
        authorisation='authorised',personal_use_confirmed=True,owner_user_id=owner_id,
        private_surfaces_reviewed=True,usage_audit_acknowledged=True,retention_acknowledged=True,
        notice_year=None,notice_year_basis='operator_reviewed_verbatim',
        notice_year_evidence=p['operator_verbatim_review']['decision_reference'],
        review_reference='HA options acknowledgement '+uuid4().hex,
        reviewed_at=now.isoformat(),valid_until=(now+timedelta(seconds=a['review_validity_seconds'])).isoformat())
    require(policy_id,c,action='metadata',now=now)
    return dict(policy_id=policy_id,account_id=entry.data['account_id'],
        connection_id=entry.data['connection_id'],controls=c)

def binding(provider):
    # Missing connector metadata must fail closed. Explicit null values identify
    # pre-existing connectors whose runtime integration is outside this slice;
    # they confer no compliance clearance.
    if provider not in REGISTRY['bindings']:raise ComplianceError('connector_compliance_metadata_missing')
    return REGISTRY['bindings'][provider]


def require_legacy_transport_guard(provider, guard):
    """Enforce a declared existing-review adapter at the shared transport edge.

    This adapter reuses an existing authority; it is not a complete declaration
    or a new grant. Separate legacy use paths still require integration.
    """
    guards=REGISTRY.get('legacy_transport_guards')
    if type(guards) is not dict:raise ComplianceError('legacy_transport_guard_missing')
    declaration=guards.get(provider)
    if type(declaration) is not dict:raise ComplianceError('legacy_transport_guard_missing')
    if (declaration.get('kind') not in ('bound_personal_use_review','bound_existing_authority')
            or any(type(declaration.get(key)) is not str or not declaration[key].strip()
                   for key in ('assessment_reference','scope'))):
        raise ComplianceError('legacy_transport_guard_invalid')
    if not callable(guard):
        raise ComplianceError('legacy_transport_review_required')
    try:allowed=guard()
    except Exception as error:raise ComplianceError('legacy_transport_review_unavailable') from error
    if allowed is not True:raise ComplianceError('legacy_transport_review_required')


def legacy_use_reason(provider, action, context=None):
    """Validate the recorded legacy operational-use scope without inventing a receipt."""
    policies=REGISTRY.get('legacy_use_policies')
    if type(policies) is not dict:return 'legacy_use_metadata_missing'
    policy=policies.get(provider)
    if type(policy) is not dict:return 'legacy_use_metadata_missing'
    if (policy.get('kind') not in ('recorded_personal_use','bound_existing_review')
            or any(type(policy.get(key)) is not str or not policy[key].strip()
                   for key in ('assessment_reference','scope'))):
        return 'legacy_use_metadata_invalid'
    actions=policy.get('actions')
    if (type(actions) is not list or not actions
            or any(type(item) is not str or item not in ('store','display','lookup') for item in actions)
            or len(set(actions))!=len(actions)):
        return 'legacy_use_metadata_invalid'
    if action not in actions:return 'legacy_use_not_approved'
    if policy['kind']=='bound_existing_review':
        key,status=policy.get('review_key'),policy.get('approved_status')
        if any(type(value) is not str or not value.strip() for value in (key,status)):
            return 'legacy_use_metadata_invalid'
        reviews=context.get(key) if type(context) is dict else None
        if type(reviews) is not dict:return 'legacy_use_review_required'
        reviews=reviews.copy()
        if len(reviews)!=1:return 'legacy_use_review_required'
        review=next(iter(reviews.values()))
        if type(review) is not dict or review.get('status')!=status:return 'legacy_use_review_required'
    return None


def require_legacy_store(selectors):
    """Check every declared scope before committing an existing family cache."""
    selectors=tuple(selectors)
    if not selectors:return  # Status-only persistence contains no source data.
    dependencies=REGISTRY.get('legacy_store_dependencies')
    if type(dependencies) is not dict:raise ComplianceError('legacy_store_metadata_missing')
    for selector in selectors:
        if type(selector) is not str:raise ComplianceError('legacy_store_metadata_invalid')
        scopes=dependencies.get(selector)
        if (type(scopes) is not list or not scopes
                or any(type(scope) is not str or not scope for scope in scopes)
                or len(set(scopes))!=len(scopes)):
            raise ComplianceError('legacy_store_metadata_invalid')
        for scope in scopes:
            policies=REGISTRY.get('legacy_use_policies')
            if type(policies) is not dict or type(policies.get(scope)) is not dict or policies[scope].get('kind')!='recorded_personal_use':
                raise ComplianceError('legacy_store_metadata_invalid')
            reason=legacy_use_reason(scope,'store')
            if reason:raise ComplianceError(reason)


def legacy_geographic_scopes(provider):
    """Return additional geographic scopes declared by a shared source."""
    mapping=REGISTRY.get('legacy_geographic_scopes')
    if type(mapping) is not dict:raise ComplianceError('legacy_geography_metadata_missing')
    scopes=mapping.get(provider,[])
    if (type(scopes) is not list
            or any(type(scope) is not str or not scope for scope in scopes)
            or len(set(scopes))!=len(scopes)):
        raise ComplianceError('legacy_geography_metadata_invalid')
    return tuple(scopes)

def parse_controls(value):
    if value is None:return {}
    if type(value) is not dict or set(value)!=FIELDS:raise InvalidComplianceReview(value)
    # Copy, so later callers cannot mutate the caller-owned YAML object in place.
    return dict(value)

def operator_verbatim(p,c):
    """Explicit declaration opt-in, never a default or provider approval.

    Preserve historical review/grant equivalence with the original pinned
    templates. Display-year substitution is a separate confirmed Dev59 rule.
    """
    review=p.get('operator_verbatim_review')
    if type(review) is not dict:return False
    return (c.get('notice_year') is None
        and c.get('notice_year_basis')=='operator_reviewed_verbatim'
        and c.get('notice_year_evidence')==review['decision_reference']
        and p['licence_sha256']==review['licence_sha256']
        and [n['sha256'] for n in p['notices']]==review['notice_sha256']
        and all(hashlib.sha256(n['text'].encode()).hexdigest()==n['sha256'] for n in p['notices']))

def reason(policy_id,controls,*,action='display',viewer_id=None,status=None,now=None):
    p=REGISTRY['policies'].get(policy_id)
    if p is None:return 'compliance_declaration_missing'
    if action not in ('acquire','store','display','lookup','metadata'):return 'personal_use_output_prohibited'
    if p.get('intended_use_verified') is not True:return p.get('activation_blocker') or 'compliance_assessment_unverified'
    required=('source','licence_title','licence_url','assessment_reference','product_scope','retention','freshness')
    if (any(type(p.get(key)) is not str or not p[key].strip() for key in required)
            or not p['licence_url'].startswith('https://')
            or type(p.get('licence_sha256')) is not str
            or re.fullmatch('[0-9a-f]{64}',p['licence_sha256']) is None):
        return 'compliance_declaration_incomplete'
    assessed=p.get('assessed_actions')
    if (type(assessed) is not list or any(type(item) is not str for item in assessed)
            or len(assessed)!=len(set(assessed))
            or set(assessed)-{'acquire','store','display','lookup','metadata'}
            or action not in assessed):return 'compliance_use_unverified'
    c=controls or {};now=now or datetime.now(UTC)
    if type(c) is not dict or set(c)!=FIELDS:return 'compliance_review_missing'
    if c['authorisation'] in ('terminated','revoked'):return 'provider_stop_use'
    if status=='invalid_auth':return 'authorisation_loss_review_required'
    if c['authorisation']!='authorised':return 'provider_authorisation_unverified'
    if type(c['policy_revision']) is not int or c['policy_revision']!=p['revision'] or c['licence_sha256']!=p['licence_sha256']:
        return 'compliance_terms_changed'
    if any(c[k] is not True for k in ('personal_use_confirmed','private_surfaces_reviewed','usage_audit_acknowledged','retention_acknowledged')):
        return 'personal_use_review_incomplete'
    if type(c['owner_user_id']) is not str or not re.fullmatch('[0-9a-f]{32}',c['owner_user_id']):return 'private_owner_unverified'
    if action in ('display','lookup') and viewer_id!=c['owner_user_id']:return 'private_owner_required'
    if p.get('notice_year_required') is not False and not operator_verbatim(p,c):
        if type(c['notice_year']) is not int or not 1900<=c['notice_year']<=2100:return 'notice_year_unverified'
        if c['notice_year_basis'] not in ('source_copyright_notice','provider_written_confirmation'):return 'notice_year_unverified'
    if any(type(c[k]) is not str or not 12<=len(c[k])<=256 or not c[k].isprintable()
           for k in ('notice_year_evidence','review_reference')):return 'notice_year_evidence_missing'
    try:
        start,end=(datetime.fromisoformat(c[k]) for k in ('reviewed_at','valid_until'))
        if start.utcoffset() is None or end.utcoffset() is None or not start<=now<end:raise ValueError()
    except (ValueError,TypeError):return 'compliance_review_expired_or_invalid'
    return None

def require(policy_id,controls,**context):
    code=reason(policy_id,controls,**context)
    if code:raise ComplianceError(code)

def receipt_notices(policy_id,controls):
    """Immutable evidence rendering; preserve Dev58 receipt bytes and controls."""
    p=REGISTRY['policies'][policy_id]
    year=(controls or {}).get('notice_year')
    c=controls or {}
    resolved=(type(year) is int and 1900<=year<=2100
        and c.get('notice_year_basis') in ('source_copyright_notice','provider_written_confirmation')
        and type(c.get('notice_year_evidence')) is str and len(c['notice_year_evidence'])>=12)
    return [{'id':n['notice_id'],'clause':n['clause'],
             'text':n['text'].replace('[year]',str(year)) if resolved else n['text'],
             'year_resolved':resolved,'template_sha256':n['sha256']} for n in p['notices']]


def notices(policy_id,controls,*,now=None):
    """Current display only; never rewrite the acquisition's saved receipt."""
    result=receipt_notices(policy_id,controls)
    if policy_id=='qld.private.consumer.v1':
        from zoneinfo import ZoneInfo
        year=(now or datetime.now(UTC)).astimezone(ZoneInfo('Australia/Brisbane')).year
        result=[{**notice,'text':template['text'].replace('[year]',str(year)),'year_resolved':True}
                for notice,template in zip(result,REGISTRY['policies'][policy_id]['notices'],strict=True)]
    return result


def information(provider,controls=None,status=None):
    pid=binding(provider)
    if pid is None:return {'source':REGISTRY.get('source_names',{}).get(provider,provider),'status':'compliance_assessment_not_implemented_in_this_slice',
        'notices':[],'freshness':'See existing source-specific classification; no new clearance.'}
    p=REGISTRY['policies'][pid]
    return {'source':p['source'],'policy_id':pid,'licence':p['licence_title'],'licence_url':p['licence_url'],
        'status':reason(pid,controls,action='metadata',status=status) or 'reviewed_private_use_conditions',
        'notices':notices(pid,controls),'freshness':p['freshness'],'product_scope':p['product_scope'],
        **({'source_links':p['source_links']} if provider=='NT' else {}),
        'retention':p['retention'],'endorsement':'Independently developed; no government/provider endorsement is implied.'}

def receipt(provider,controls,documents):
    pid=binding(provider)
    require(pid,controls,action='store')
    return {'schema':'fpa.compliance.receipt.v1','policy_id':pid,'revision':REGISTRY['policies'][pid]['revision'],
        'licence_sha256':REGISTRY['policies'][pid]['licence_sha256'],
        'review_reference':controls['review_reference'],'notice_year_basis':controls['notice_year_basis'],
        'notice_year_evidence':controls['notice_year_evidence'],'notices':receipt_notices(pid,controls),
        'documents':[{'body_sha256':d.envelope.body_sha256,'operation':d.envelope.operation} for d in documents],
        'source_metadata':'All supplied metadata remains in unchanged body bytes; derived rows carry typed source fields and source-document links.',
        'retention':REGISTRY['policies'][pid]['retention']}

def verifies_receipt(provider,controls,documents,saved):
    """Check current store rights and the original receipt after a native renewal."""
    expected=receipt(provider,controls,documents)
    if saved==expected:return True
    if type(saved) is not dict:return False
    historical=saved.get('review_reference')
    # Only the audit ID of an FPA-native acknowledgement can differ. The
    # private store's existing identity checks bind the historical receipt.
    native=r'HA options acknowledgement [0-9a-f]{32}'
    if type(historical) is not str or not re.fullmatch(native,historical):return False
    if not re.fullmatch(native,expected['review_reference']):return False
    return saved=={**expected,'review_reference':historical}

def source_value(value):
    """JSON-safe typed evidence, with Decimal precision and absence kept separate."""
    if type(value) is Decimal:return {'source_type':'decimal','source_text':str(value)}
    if hasattr(value,'members'):return {k:source_value(v) for k,v in value.members}
    if hasattr(value,'values'):return [source_value(v) for v in value.values]
    if value is None or type(value) in (str,int,bool):return value
    raise ComplianceError('unsupported_source_metadata')

def row_metadata(row,controls,*,reference_metadata=None):
    if row.provider=='VIC':
        from .vic_beta import metadata
        return metadata(row,controls)
    pid=binding(row.provider)
    if row.provider=='NT':
        c=row.original.candidate
        p=REGISTRY['policies'][pid]
        return {'source':p['source'],'policy_id':pid,'notices':notices(pid,controls),
            'licence_url':p['licence_url'],'source_links':p['source_links'],
            'source_fields':{'price_record':source_value(c.raw_fuel),
                'station_record':source_value(row.original.outlet.raw),
                'source_unit':{'present':False,'value':None}},
            'source_documents':[{'sha256':c.receipt.source_sha256,'operation':'prices'},
                {'sha256':c.receipt.reference_sha256,'operation':'reference'}],
            'transformation':{'raw_price':row.raw_amount,'factor':'0.01',
                'derived_AUD_per_L':str(row.price),'basis_status':'cents/L corroborated by recorded observations',
                'native_fuel':row.native_product,'canonical_fuel':row.canonical}}
    c=row.original
    return {'source':REGISTRY['policies'][pid]['source'],'policy_id':pid,'notices':notices(pid,controls),
        'licence_url':REGISTRY['policies'][pid]['licence_url'],
        'source_fields':{'price_record':source_value(c.raw),'station_record':source_value(c.reference_station.raw),
            'source_unit':{'present':c.source_unit.present,'value':source_value(c.source_unit.value)},
            'source_currency':{'present':c.source_currency.present,'value':source_value(c.source_currency.value)}},
        'source_documents':[{'sha256':d.sha256,'operation':d.acquisition.operation.value} for d in c.receipt.sources],
        'source_reference_metadata':reference_metadata if reference_metadata is not None else [{'operation':d.acquisition.operation.value,'fields':source_value(r.raw)}
            for d in c.receipt.sources[2:] for r in d.rows
            if (d.acquisition.operation.value=='fuel_types' and r.raw.get('FuelId').value==c.raw.get('FuelId').value)
            or (d.acquisition.operation.value=='brands' and r.raw.get('BrandId').value==c.reference_station.raw.get('B').value)],
        'transformation':{'profile':'qld.private.augmentation.v1','normalisation_profile':'qld.direct-out.catalogue-provisional-decimilli-aud.v3',
            'raw_price':source_value(c.source_amount.value),'derived_AUD_per_L':str(row.price),
            'factor':'0.001','basis_status':'provisional; corroborated CSV evidence, not explicit API unit authority',
            'native_fuel':row.native_product,'canonical_fuel':row.canonical,
            'augmentation':'Original source fields plus FPA distance, filtering and exact ranking; original data is not overwritten.'}}
