"""Executable DESIGN specifications only: no runtime resolver or user-data migration.

Aliases below are hand-reviewed synthetic decisions, not an automatic matching
algorithm. The transaction model is a fault-boundary specification, not proof
of Home Assistant Store atomicity or a deployable migration implementation.
"""
from copy import deepcopy
from hashlib import sha256
import json
import pytest
from custom_components.fuel_prices_atlas import monitor_model as model
from tools.provider_validation.test_identity_continuity import rows, projected, NOW
from datetime import timedelta


def key(row):
    return model.favourite_key(model.identity(row))


def resolved(reviewed_plan, scope, source_key):
    candidates={decision['uid'] for decision in reviewed_plan
                if decision['scope']==scope and decision['key']==source_key
                and decision['evidence']=='reviewed-synthetic'}
    return next(iter(candidates)) if len(candidates)==1 else None


@pytest.mark.parametrize('provider',['QLD','WA'])
@pytest.mark.parametrize('mutation',['name','coordinate','precision'])
def test_reviewed_alias_contract_preserves_saved_ids_and_future_history(provider,mutation):
    old,=rows(provider);new,=rows(provider,mutation)
    before=projected(old,provider,NOW,'1.599')
    after=projected(new,provider,NOW+timedelta(minutes=1),'1.699')
    assert key(before)!=key(after) # Existing implementation defect remains unchanged.
    scope='authored-installation/provider-binding'
    plan=[dict(scope=scope,key=k,uid='station-A',evidence='reviewed-synthetic')
          for k in (key(before),key(after))]
    assert resolved(plan,scope,key(before))==resolved(plan,scope,key(after))=='station-A'
    config=model.empty();config['favourites']=[dict(id='preserved-favourite-id',identity=model.identity(before),retention_days=28)]
    favourite=config['favourites'][0];saved=deepcopy(favourite)
    model.observe(config,favourite,before,NOW)
    # Proposed consumer matching may forward the new row only after unique resolution.
    assert resolved(plan,scope,key(before)) is not None
    model.observe(config,favourite,after,NOW+timedelta(minutes=1))
    assert config['favourites'][0]==saved
    assert [point['price'] for point in config['history'][saved['id']]]==['1.599','1.699']
    # Existing duplicate check misses this alias; future check must compare resolved refs.
    assert not model.duplicate_favourite(config,dict(identity=model.identity(after)))
    assert resolved(plan,scope,key(before))==resolved(plan,scope,key(after))


@pytest.mark.parametrize('provider',['NSW','ACT','TAS','NT'])
def test_resilient_consumer_profiles_require_no_rekey(provider):
    old,=rows(provider);new,=rows(provider,'name')
    assert key(projected(old,provider,NOW,'1.599'))==key(projected(new,provider,NOW,'1.699'))


@pytest.mark.parametrize('reason',['co-located-distinct-outlets','reused-native-id','unknown-old-generation'])
def test_ambiguity_and_missing_evidence_cannot_authorise_history_merge(reason):
    scope='authored-scope';alias=('QLD','old-generation','1','p95')
    plan=[dict(scope=scope,key=alias,uid='old-incarnation',evidence='reviewed-synthetic')]
    if reason=='unknown-old-generation':plan[0]['evidence']='unverified'
    else:plan.append(dict(scope=scope,key=alias,uid='other-incarnation',evidence='reviewed-synthetic'))
    assert resolved(plan,scope,alias) is None
    config=model.empty();favourite=dict(id='F',retention_days=28)
    config['history']['F']=[dict(at=NOW.isoformat(),price='1.599')]
    preserved=deepcopy(config['history'])
    assert not model.observe(config,favourite,None,NOW+timedelta(minutes=1))
    assert config['history']==preserved # No unverified current row reaches history.


def test_alias_resolution_does_not_cross_scope_or_depend_on_decision_order():
    alias=('WA','legacy','old','diesel')
    decision=dict(scope='installation-A/provider-WA',key=alias,uid='A',evidence='reviewed-synthetic')
    assert resolved([decision],'installation-B/provider-WA',alias) is None
    plan=[decision,dict(decision)]
    assert resolved(plan[::-1],decision['scope'],alias)==resolved(plan,decision['scope'],alias)=='A'


def seal(value):
    raw=json.dumps(value,sort_keys=True).encode()
    return dict(value=value,digest=sha256(raw).hexdigest())


def committed(generations,pointer):
    artifact=generations[pointer]
    if seal(artifact['value'])['digest']!=artifact['digest']:return None
    return deepcopy(artifact['value'])


@pytest.mark.parametrize('stop_after',['prepare','write-generation','verify-generation','commit-pointer','restart-repeat'])
def test_single_generation_commit_contract_cannot_expose_partial_aliases(stop_after):
    old=dict(revision=0,aliases=['old-alias'],favourite_ids=['F'],history_ids=['F'])
    new=dict(revision=1,aliases=['old-alias','new-alias'],favourite_ids=['F'],history_ids=['F'])
    generations={'generation-0':seal(old)};pointer='generation-0'
    if stop_after!='prepare':generations['generation-1']=seal(new)
    if stop_after in ('commit-pointer','restart-repeat'):pointer='generation-1'
    visible=committed(generations,pointer)
    assert visible in (old,new)
    assert visible['favourite_ids']==visible['history_ids']==['F']
    if stop_after=='restart-repeat':
        previous=deepcopy(generations)
        generations.setdefault('generation-1',seal(new))
        assert generations==previous and committed(generations,pointer)==new
    # The compatibility design leaves real version-1 configuration/history untouched.
    assert committed(generations,'generation-0')==old


def test_corrupt_or_unknown_generation_is_held_without_falling_back_to_wrong_alias():
    generations={'new':seal(dict(revision=1,aliases=['only-safe-alias']))}
    generations['new']['value']['aliases'].append('unverified-alias')
    assert committed(generations,'new') is None


@pytest.mark.parametrize('provider',['QLD','WA'])
def test_backup_import_current_key_guard_and_alias_gap(provider):
    from tools.fpa_dev63.test_settings_backup import document
    from custom_components.fuel_prices_atlas import settings_backup
    old,=rows(provider);new,=rows(provider,'name')
    before=projected(old,provider,NOW,'1.599');after=projected(new,provider,NOW,'1.599')
    current=document();incoming=document()
    current['favourites'][0]['identity']=model.identity(before)
    incoming['favourites'][0]['identity']=model.identity(after)
    desired,report=settings_backup.plan(current,incoming)
    assert any(c['category']=='favourites' and c['action']=='conflict' for c in report['changes'])
    incoming['favourites'][0]['id']='new-alias-id'
    desired,report=settings_backup.plan(current,incoming)
    assert any(c['category']=='favourites' and c['action']=='add' for c in report['changes'])
    assert len(desired['favourites'])==2
