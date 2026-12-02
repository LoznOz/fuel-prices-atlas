"""Additive private provider/source preparation; original stores are immutable.

New evidence lives in a sibling namespace so dev16 component rollback retains
its original strict directory contents. No credentials are stored here.
"""
from pathlib import Path
from uuid import uuid4
from .fuelcheck_storage import PrivateDirectory,encode,decode,provider
from .provider_storage import Store,Grant
from .managed_profiles import OPERATIONS
from . import provider_compliance as compliance


def parse(options,stamp):
    result={}
    for code,cap in (('TAS',1),('VIC',4)):
        v=options.get(code,{'enabled':False})
        if type(v) is not dict or not set(v)<=({'enabled','grant','compliance'} if code=='VIC' else {'enabled','grant'}) or type(v.get('enabled')) is not bool:raise ValueError('explicit_acquisition_switch_required')
        g=v.get('grant')
        if g is not None:
            keys={'start','end','limit'}|({'confirmed_remaining'} if code=='VIC' else set())
            if type(g) is not dict or set(g)!=keys:raise ValueError('explicit_finite_grant_required')
            start,end=stamp(g['start']),stamp(g['end'])
            if start>=end or type(g['limit']) is not int or g['limit']!=cap:raise ValueError('first_acquisition_grant_invalid')
            if code=='VIC' and (type(g['confirmed_remaining']) is not int or g['confirmed_remaining']<cap):raise ValueError('confirmed_remaining_required')
            g={**g,'start':start,'end':end}
        result[code]={'enabled':v['enabled'],'grant':g}
        if code=='VIC':result[code]['compliance']=compliance.parse_controls(v.get('compliance'))
    return result


def public(g):return {k:v.isoformat() if hasattr(v,'isoformat') else v for k,v in g.items()}


def prepare(path,options,accounts,family_path,existing_provider=False):
    path=Path(path)
    if existing_provider and not path.exists():raise ValueError('original_provider_store_missing')
    io=PrivateDirectory(path,create=not path.exists())
    try:
        with io.locked():
            names=set(io.names())
            if names-{'identity.json','VIC','VIC-grant.json','TAS-source.json','preflight.json','.fpa-checkpoint.lock','.family.lock'}:raise ValueError('unknown_installation_artifacts')
            if 'identity.json' not in names:
                if names-{'.fpa-checkpoint.lock','.family.lock','preflight.json'}:raise ValueError('installation_identity_missing')
                io.write_once('identity.json',encode({'schema':'fpa.managed.extensions.v1','accounts':{'VIC':'local-'+uuid4().hex}}))
            identity=decode(io.read('identity.json'))
            if (type(identity) is not dict or set(identity)!={'schema','accounts'} or identity['schema']!='fpa.managed.extensions.v1'
                or type(identity['accounts']) is not dict or set(identity['accounts'])!={'VIC'}
                or type(identity['accounts']['VIC']) is not str or len(identity['accounts']['VIC'])!=38 or not identity['accounts']['VIC'].startswith('local-')):raise ValueError('installation_identity_invalid')
            account=identity['accounts']['VIC'];g=options['VIC']['grant'];leaf=path/'VIC'
            if g is not None:
                evidence=encode({'schema':'fpa.managed.grant.v1','account_reference':account,**public(g)})
                if 'VIC-grant.json' in names:
                    if not leaf.exists():raise ValueError('original_provider_store_missing')
                    if io.read('VIC-grant.json')!=evidence:raise ValueError('original_grant_cannot_change')
                else:
                    if leaf.exists():raise ValueError('original_grant_evidence_missing')
                    io.write_once('VIC-grant.json',evidence)
            elif leaf.exists():
                if 'VIC-grant.json' not in names:raise ValueError('original_grant_evidence_missing')
                original=decode(io.read('VIC-grant.json'))
                if original.get('schema')!='fpa.managed.grant.v1' or original.get('account_reference')!=account:raise ValueError('original_grant_evidence_invalid')
                from .local_installation import stamp
                restored=parse({'VIC':{'enabled':False,'grant':{k:original[k] for k in ('start','end','limit','confirmed_remaining')}}},stamp)
                g=restored['VIC']['grant']
            elif 'VIC-grant.json' in names:raise ValueError('incomplete_grant_initialization')
            available=g is not None
            if options['VIC']['enabled'] and not available:raise ValueError('explicit_original_grant_required')
            source=options['TAS']['grant']
            if source is not None or 'TAS-source.json' in names:
                from .fuelcheck_storage import Store as FamilyStore
                if not Path(family_path).exists():raise ValueError('shared_account_grant_required')
                store=FamilyStore(family_path)
                try:ledger=store.ledger()
                finally:store.close()
                if 'TAS-source.json' in names:
                    saved=decode(io.read('TAS-source.json'))
                    if (set(saved)!={'schema','account_reference','grant','initial_sequence'} or saved['schema']!='fpa.managed.source.v1'
                        or saved['account_reference']!=accounts['NSW'] or type(saved['initial_sequence']) is not int
                        or not 0<=saved['initial_sequence']<=len(ledger.events)):raise ValueError('original_grant_evidence_invalid')
                    if source is not None and saved['grant']!=public(source):raise ValueError('original_grant_cannot_change')
                    from .local_installation import stamp
                    checked=parse({'TAS':{'enabled':False,'grant':saved['grant']}},stamp)['TAS']['grant']
                    if not ledger.budget.period_start<=checked['start']<checked['end']<=ledger.budget.period_end:raise ValueError('source_grant_outside_account_period')
                else:
                    if not ledger.budget.period_start<=source['start']<source['end']<=ledger.budget.period_end:raise ValueError('source_grant_outside_account_period')
                    saved={'schema':'fpa.managed.source.v1','account_reference':accounts['NSW'],'grant':public(source),'initial_sequence':len(ledger.events)}
                    io.write_once('TAS-source.json',encode(saved))
            else:saved=None
            if options['TAS']['enabled'] and saved is None:raise ValueError('explicit_source_grant_required')
        if available:
            grant=Grant('VIC',account,g['start'],g['end'],dict.fromkeys(OPERATIONS,1),g['limit'])
            store=Store(leaf,'VIC',create=not leaf.exists(),grant=grant);store.close()
        return account,available,saved
    finally:io.close()


def constrain_family(host,options,source):
    """Compose the existing durable reserve callback; retain its one ledger."""
    original=host.ledger.persist
    def persist(events):
        last=events[-1];selector=last['selector'];kind=last['kind']
        if kind=='full' and not options[selector]['enabled']:raise ValueError('source_not_authorized')
        if selector=='NSW':
            # Managed initial test only: preserve the one durable journal and
            # enforce one of each operation for its entire lifetime, not/month.
            if not options['NSW']['enabled']:raise ValueError('source_not_authorized')
            if sum(e['selector']=='NSW' and e['kind']==kind for e in events)>1:
                raise ValueError('source_authorization_exhausted')
        if selector=='TAS':
            if not options['TAS']['enabled'] or source is None:raise ValueError('source_not_authorized')
            from .local_installation import stamp
            g=source['grant'];at=stamp(last['at'])
            if not stamp(g['start'])<=at<stamp(g['end']):raise ValueError('source_authorization_expired')
            count=sum(e['selector']=='TAS' and e['kind']=='full' for e in events[source['initial_sequence']:])
            if count>g['limit'] or kind=='oauth' and count>=g['limit']:raise ValueError('source_authorization_exhausted')
        original(events)  # Original durable accounting remains the sole owner.
    host.ledger.persist=persist
