"""Pure source-family recovery decisions. No I/O, provider calls or persistence.

Connectors supply verified price-health/coverage evidence; journals supply
attempts/budgets/deadlines. Nothing here admits prices or creates authorisation.
"""
from dataclasses import dataclass
from datetime import UTC,datetime,timedelta
from enum import StrEnum

class Health(StrEnum):
    NEVER='never_acquired'
    CURRENT='valid_current'
    STALE='stale_eligible'
    EXPIRED='expired'
    INVALID='failed_validation'
    INELIGIBLE='otherwise_ineligible'

class Coverage(StrEnum):
    EXPECTED='expected'
    UNKNOWN='unknown'
    EMPTY='authoritatively_empty'
    ABSENT='no_matching_coverage'
    UNSUPPORTED='unsupported'

class Outcome(StrEnum):
    PUBLISHED='published'
    REFERENCE='reference_staged'
    VALIDATION='failed_validation'
    PUBLICATION='failed_publication'
    TRANSPORT='transport_failure'
    HTTP='http_failure'
    RATE='rate_limited'
    AUTH='authentication_failure'
    INTERNAL='internal_processing_failure'

class Purpose(StrEnum):
    INITIAL='initial'
    NORMAL='normal'
    RECOVERY='recovery'

WHY={
    'normal_refresh_cadence':'the normal refresh schedule',
    'bounded_recovery_delay':'the finite recovery cooldown',
    'source_failure_cooldown':'the source-wide failure cooldown',
    'operation_minimum':'the declared minimum interval for this operation',
    'global_request_spacing':'the required spacing between source requests',
    'provider_not_before':'a provider restriction',
    'publication_window':'the next verified publication window',
    'consent_starts_at':'the acquisition authorisation start time',
    'legacy_deadline_unattributed':'a saved deadline whose origin the older journal did not record',
    'retry_after':"the server's Retry-After instruction",
    'local_refresh_backoff':'the recorded local refresh backoff',
    'manual_retry_cooldown':'the minimum interval between user-authorised attempts',
    'budget_reopening':'the recorded accounting window',
}

def utc(value):
    if type(value) is not datetime or value.utcoffset() is None:raise ValueError('aware_clock_required')
    return value.astimezone(UTC)

@dataclass(frozen=True)
class Operation:
    name:str
    kind:str
    provider_floor_seconds:int|None
    local_floor_seconds:int
    evidence:str
    def __post_init__(self):
        if self.kind not in ('prices','reference','auth'):raise ValueError('invalid_operation_kind')
        for n in (self.local_floor_seconds,self.provider_floor_seconds):
            if n is not None and (type(n) is not int or n<0):raise ValueError('invalid_floor')
        if not self.evidence:raise ValueError('constraint_provenance_required')
    @property
    def floor(self):return timedelta(seconds=max(self.provider_floor_seconds or 0,self.local_floor_seconds))

@dataclass(frozen=True)
class Policy:
    source:str
    members:tuple[str,...]
    aliases:tuple[tuple[str,str],...]
    operations:tuple[Operation,...]
    price_operation:str
    references:tuple[str,...]
    normal_seconds:int|None
    global_spacing_seconds:int
    global_spacing_evidence:str
    retry_seconds:tuple[int,...]=(60,900,3600)
    max_recovery_attempts:int=3
    worst_case_price_cost:int=1
    operational:bool=True
    constraints_confirmed:bool=True
    def __post_init__(self):
        names={op.name for op in self.operations}
        if len(names)!=len(self.operations) or self.price_operation not in names:raise ValueError('operation_declaration_required')
        if not set(self.references)<=names:raise ValueError('undeclared_reference')
        if (self.normal_seconds is None and self.operational or self.normal_seconds is not None and self.normal_seconds<=0
            or self.global_spacing_seconds<0 or not self.global_spacing_evidence):raise ValueError('interval_provenance_required')
        if self.max_recovery_attempts!=len(self.retry_seconds) or any(type(n) is not int or n<0 for n in self.retry_seconds):raise ValueError('finite_retry_policy_required')
        if self.worst_case_price_cost<1:raise ValueError('explicit_request_cost_required')

@dataclass(frozen=True)
class Domain:
    member:str
    health:Health
    coverage:Coverage=Coverage.EXPECTED
    def __post_init__(self):
        if type(self.health) is not Health or type(self.coverage) is not Coverage:raise ValueError('typed_health_and_coverage_required')

@dataclass(frozen=True)
class Attempt:
    operation:str
    at:datetime
    outcome:Outcome
    purpose:Purpose=Purpose.INITIAL
    http_status:int|None=None
    published_members:tuple[str,...]=()
    body_fingerprint:str|None=None
    validation_code:str|None=None
    server_not_before:datetime|None=None
    def __post_init__(self):
        utc(self.at)
        if type(self.outcome) is not Outcome or type(self.purpose) is not Purpose:raise ValueError('typed_attempt_evidence_required')
        if self.server_not_before is not None:utc(self.server_not_before)
        if self.http_status is not None and (type(self.http_status) is not int or not 100<=self.http_status<=599):raise ValueError('invalid_http_evidence')
        if self.published_members and self.outcome is not Outcome.PUBLISHED:raise ValueError('publication_evidence_required')

@dataclass(frozen=True)
class Budget:
    remaining:int|None
    reopens_at:datetime|None=None
    immutable_exhausted:bool=False
    def __post_init__(self):
        if self.remaining is not None and (type(self.remaining) is not int or self.remaining<0):raise ValueError('invalid_budget_evidence')
        if self.reopens_at is not None:utc(self.reopens_at)

@dataclass(frozen=True)
class LocalPublication:
    acquired_at:datetime
    resolved_through:datetime

    def __post_init__(self):
        if utc(self.acquired_at)>utc(self.resolved_through):raise ValueError('invalid_local_publication_times')

@dataclass(frozen=True)
class Facts:
    domains:tuple[Domain,...]
    attempts:tuple[Attempt,...]=()
    valid_references:tuple[str,...]=()
    enabled:bool=True
    consent:bool=True
    pending:bool=False
    authentication_hold:bool=False
    clock_trusted:bool=True
    budget:Budget=Budget(None)
    verified_price_cost:int|None=None
    consent_starts_at:datetime|None=None
    consent_ends_at:datetime|None=None
    provider_not_before:datetime|None=None
    publication_not_before:datetime|None=None
    legacy_unattributed_not_before:datetime|None=None
    local_failed_next_due:datetime|None=None
    local_publication:LocalPublication|None=None
    expired_validation_through:datetime|None=None
    preserve_recovery_budget:bool=False
    manual_authorized:bool=False
    manual_not_before:datetime|None=None
    manual_validation_reviewed:bool=False
    manual_authentication_reviewed:bool=False
    manual_processing_reviewed:bool=False

@dataclass(frozen=True)
class Constraint:
    code:str
    authority:str
    until:datetime|None

@dataclass(frozen=True)
class Decision:
    source:str
    state:str
    price_state:str
    mode:str|None
    operation:str|None
    permitted_at:datetime|None
    action:str
    recovery_enabled:bool
    attempts_used:int
    attempts_remaining:int
    affected_members:tuple[str,...]
    constraints:tuple[Constraint,...]
    acquisition_outcome:str|None
    publication_outcome:str
    explanation:str
    last_operation:str|None
    http_status:int|None
    def public(self):
        return dict(source=self.source,state=self.state,price_state=self.price_state,mode=self.mode,
            next_operation=self.operation,next_permitted_attempt=self.permitted_at.isoformat() if self.permitted_at and self.action in ('ready','wait') else None,
            next_evaluation_at=self.permitted_at.isoformat() if self.permitted_at else None,
            action=self.action,recovery_enabled=self.recovery_enabled,attempts_used=self.attempts_used,
            attempts_remaining=self.attempts_remaining,affected_members=list(self.affected_members),
            constraints=[dict(code=c.code,reason=WHY[c.code],authority=c.authority,until=c.until.isoformat() if c.until else None) for c in self.constraints],
            acquisition_outcome=self.acquisition_outcome,publication_outcome=self.publication_outcome,
            last_operation=self.last_operation,http_status=self.http_status,
            http_success=None if self.http_status is None else 200<=self.http_status<300,
            explanation=self.explanation,provider_requests=0)

def evaluate(policy,facts,now):
    """One decision per source/account family; never derive demand from search."""
    now=utc(now);aliases=dict(policy.aliases);ops={o.name:o for o in policy.operations}
    if any(a.operation not in ops for a in facts.attempts):raise ValueError('unscoped_attempt')
    canonical=lambda member:aliases.get(member,member)
    if any(canonical(d.member) not in policy.members for d in facts.domains):raise ValueError('unscoped_domain')
    if not set(facts.valid_references)<=set(policy.references):raise ValueError('unscoped_reference')
    if facts.verified_price_cost is not None and (type(facts.verified_price_cost) is not int or
        not 1<=facts.verified_price_cost<=policy.worst_case_price_cost):raise ValueError('invalid_verified_dispatch_cost')
    attempts=tuple(sorted(facts.attempts,key=lambda a:utc(a.at)))
    if len({d.member for d in facts.domains})!=len(facts.domains):raise ValueError('duplicate_domain')
    watched={canonical(d.member):d for d in facts.domains if d.member not in aliases}
    # Aliases do not create another request requirement or another budget.
    missing=tuple(m for m in policy.members if m not in watched or
        watched[m].coverage in (Coverage.EXPECTED,Coverage.UNKNOWN) and
        watched[m].health not in (Health.CURRENT,Health.STALE))
    relevant=[watched[m] for m in missing if m in watched]
    health=(next((h.value for h in (Health.INVALID,Health.EXPIRED,Health.INELIGIBLE,Health.NEVER)
        if any(d.health is h for d in relevant)),Health.NEVER.value) if missing else
        'valid_empty_or_no_coverage' if watched and all(d.coverage in (Coverage.EMPTY,Coverage.ABSENT,Coverage.UNSUPPORTED) for d in watched.values()) else
        Health.STALE.value if any(d.health is Health.STALE for d in watched.values()) else Health.CURRENT.value)
    price_attempts=[a for a in attempts if a.operation==policy.price_operation]
    recorded_last=attempts[-1] if attempts else None
    local=facts.local_publication
    if local and utc(local.resolved_through)>now:local=None
    resolved=max((utc(at) for at in (local.resolved_through if local else None,facts.expired_validation_through)
                  if at is not None and utc(at)<=now),default=None)
    subsequent=tuple(a for a in attempts if utc(a.at)>resolved) if resolved else attempts
    last=subsequent[-1] if subsequent else None
    latest_price=next((a for a in reversed(price_attempts) if not local or utc(a.at)>utc(local.resolved_through)),None)
    publication='published' if latest_price and latest_price.outcome is Outcome.PUBLISHED else 'failed' if latest_price and latest_price.outcome in (Outcome.VALIDATION,Outcome.PUBLICATION,Outcome.INTERNAL) else 'published' if local else 'not_established'
    anchor=max((utc(a.at) for a in price_attempts if a.outcome is Outcome.PUBLISHED and
        set(missing or policy.members)<=set(a.published_members)),default=datetime.min.replace(tzinfo=UTC))
    budget_anchor=anchor
    if resolved:anchor=max(anchor,resolved)
    episode=[a for a in attempts if utc(a.at)>anchor]
    budget_episode=([a for a in attempts if utc(a.at)>budget_anchor]
                    if facts.preserve_recovery_budget else episode)
    used=sum(a.purpose is Purpose.RECOVERY and ops[a.operation].kind!='auth' and
        a.outcome not in (Outcome.PUBLISHED,Outcome.REFERENCE) for a in budget_episode)
    constraints=[];active=facts.enabled and facts.consent and policy.operational and policy.constraints_confirmed
    def result(state,*,mode=None,operation=None,at=None,action='hold',message=''):
        return Decision(policy.source,state,health,mode,operation,at,action,active,used,
            max(0,policy.max_recovery_attempts-used),missing,tuple(constraints),
            recorded_last.outcome.value if recorded_last else None,publication,message,
            recorded_last.operation if recorded_last else None,recorded_last.http_status if recorded_last else None)
    if not facts.enabled:return result('operator_disabled',message='Updates are off. No recovery request will be made.')
    if not policy.operational:return result('unsupported',message='This source has no active background connector. No recovery is scheduled.')
    if not facts.consent:return result('consent_required',message='Acquisition consent is missing or withdrawn.')
    if facts.authentication_hold or last and last.outcome is Outcome.AUTH and not facts.manual_authentication_reviewed:
        return result('authentication_failure',message='Access requires review; automatic authentication retries are stopped.')
    if facts.pending:return result('uncertain_request',message='A prior reserved request is unresolved and remains charged. Review is required.')
    if not facts.clock_trusted or any(utc(a.at)>now for a in attempts):
        return result('clock_untrusted',message='Recorded acquisition time conflicts with the clock; no retry is safe.')
    if facts.consent_ends_at is not None and now>=utc(facts.consent_ends_at):return result('consent_expired',message='Acquisition authorisation expired; history is retained.')
    if missing and not policy.constraints_confirmed:return result('policy_unverified',message='Required source-specific recovery constraints are not confirmed; do not infer a faster retry interval.')
    if not missing:
        if health=='valid_empty_or_no_coverage':return result('no_matching_coverage',action='none',message='The connector confirms valid empty or unsupported coverage. Do not retry prices to create search matches; normal coverage refresh remains separate.')
        published=next((a for a in reversed(price_attempts) if a.outcome is Outcome.PUBLISHED),None)
        acquired=max((utc(v) for v in (published.at if published else None,local.acquired_at if local else None)
                      if v is not None),default=None)
        at=acquired+timedelta(seconds=policy.normal_seconds) if acquired else now
        constraints.append(Constraint('normal_refresh_cadence','fpa_local_policy',at))
        # A failure/429 while good data remains does not remove server restrictions.
        mode='normal'
        operation=policy.price_operation
        state=health
    else:
        if used>=policy.max_recovery_attempts and not facts.manual_authorized:return result('retry_limit_reached',message='The finite recovery allowance for this missing-price episode is exhausted; no rollover or restart replenishes it.')
        if last and last.outcome is Outcome.INTERNAL and not facts.manual_processing_reviewed:return result('processing_review_required',message='An internal processing error needs correction; repeating provider requests is unlikely to help.')
        failed=[a for a in episode if a.outcome in (Outcome.VALIDATION,Outcome.PUBLICATION)]
        if len(failed)>=2 and not facts.manual_validation_reviewed:
            a,b=failed[-2:]
            if a.operation==b.operation and a.body_fingerprint and a.body_fingerprint==b.body_fingerprint and a.validation_code and a.validation_code==b.validation_code:
                return result('repeated_validation_failure',message='The same retained response failed the same validation twice. Diagnose it before another download.')
        operation=next((op for op in policy.references if op not in facts.valid_references),policy.price_operation)
        prior=[a for a in subsequent if a.operation==operation]
        failed_last=last if last and last.outcome not in (Outcome.PUBLISHED,Outcome.REFERENCE) else None
        mode='recovery' if prior or failed_last or resolved else 'initial'
        basis=failed_last or (prior[-1] if prior else None)
        delay=policy.retry_seconds[min(used,len(policy.retry_seconds)-1)] if basis else 0
        at=utc(basis.at)+timedelta(seconds=delay) if basis else now
        if basis:constraints.append(Constraint('bounded_recovery_delay','fpa_local_policy',at))
        state=('rate_limited' if last and last.outcome is Outcome.RATE else
            'transport_failure' if last and last.outcome in (Outcome.TRANSPORT,Outcome.HTTP) else
            'failed_validation' if last and last.outcome in (Outcome.VALIDATION,Outcome.PUBLICATION) else health)
    op=ops[operation];required=(facts.verified_price_cost or policy.worst_case_price_cost) if operation==policy.price_operation else 1
    if last and last.outcome in (Outcome.RATE,Outcome.TRANSPORT,Outcome.HTTP):
        constraints.append(Constraint('source_failure_cooldown','fpa_local_policy',
            utc(last.at)+timedelta(seconds=policy.retry_seconds[min(used,len(policy.retry_seconds)-1)])))
    if facts.budget.remaining is None:return result('budget_constrained',message='Remaining authorised budget is not established; do not invent an entitlement.')
    if facts.budget.remaining<required:
        if facts.budget.immutable_exhausted or facts.budget.reopens_at is None:
            return result('budget_constrained',message='The authorised budget cannot fund the next operation and its dependencies. No reset is inferred.')
        constraints.append(Constraint('budget_reopening','verified_accounting_window',utc(facts.budget.reopens_at)))
        # Reevaluate at rollover: an expiry forecast is not a new reservation grant.
        return result('budget_constrained',at=utc(facts.budget.reopens_at),action='reevaluate',message='Wait for the recorded budget window, then recheck sufficient authority; no request is pre-authorised.')
    prior=[a for a in attempts if a.operation==operation]
    if prior:
        minimum=utc(prior[-1].at)+op.floor
        authority='verified_provider_and_local_policy' if op.provider_floor_seconds is not None else 'fpa_local_policy'
        constraints.append(Constraint('operation_minimum',authority,minimum))
    if attempts:constraints.append(Constraint('global_request_spacing',policy.global_spacing_evidence,utc(attempts[-1].at)+timedelta(seconds=policy.global_spacing_seconds)))
    for code,authority,value in (
        ('provider_not_before','provider_restriction',facts.provider_not_before),
        ('publication_window','provider_publication_window',facts.publication_not_before),
        ('consent_starts_at','operator_authorisation',facts.consent_starts_at),
        ('legacy_deadline_unattributed','saved_deadline_provenance_unresolved',facts.legacy_unattributed_not_before)):
        if value is not None:constraints.append(Constraint(code,authority,utc(value)))
    if facts.manual_authorized and facts.manual_not_before is not None:
        constraints.append(Constraint('manual_retry_cooldown','fpa_local_policy',utc(facts.manual_not_before)))
    for a in attempts:
        if a.server_not_before is not None:constraints.append(Constraint('retry_after','recorded_server_instruction',utc(a.server_not_before)))
    # Only a known FPA failed-refresh deadline is replaced by recovery, never a
    # server or unattributed legacy deadline. This does not rewrite that event.
    if mode=='normal' and facts.local_failed_next_due is not None:
        constraints.append(Constraint('local_refresh_backoff','fpa_local_policy',utc(facts.local_failed_next_due)))
    at=max([now,at,*[c.until for c in constraints if c.until is not None]])
    earlier=[c.code for c in constraints if c.until is not None and c.until>now]
    message=('Eligible source prices are missing. ' if missing else 'Eligible saved prices remain available. ')
    message+=('Next operation can be evaluated now.' if at<=now else 'An earlier attempt is prevented by '+', '.join(WHY[code] for code in sorted(set(earlier)))+'.')
    return result(state,mode=mode,operation=operation,at=at,action='ready' if at<=now else 'wait',message=message)
