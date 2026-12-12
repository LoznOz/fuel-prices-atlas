"""Disposable file-backed verification of the ED-32 authority switch."""
import ast
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType, SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2] / 'custom_components/fuel_prices_atlas'
PACKAGE = 'ed32_isolated'


def module(name, **values):
    instance = ModuleType(PACKAGE + '.' + name)
    instance.__dict__.update(values)
    sys.modules[instance.__name__] = instance
    return instance


def load(name):
    spec = importlib.util.spec_from_file_location(PACKAGE + '.' + name, ROOT / (name + '.py'))
    instance = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = instance
    spec.loader.exec_module(instance)
    return instance


class Disk:
    replacements = Counter()
    fail_head = False

    def __init__(self, path, *, create=False):
        self.path = Path(path)
        if create:
            self.path.mkdir(exist_ok=True)
        if not self.path.is_dir():
            raise FileNotFoundError
    def read(self, name):
        return (self.path / name).read_bytes()
    def names(self):
        return [path.name for path in self.path.iterdir()]
    def write_once(self, name, raw):
        with (self.path / name).open('xb') as stream:
            stream.write(raw)
    @contextmanager
    def locked(self):
        yield
    def close(self):
        pass
    def replace_record(self, name, raw):
        if name == 'head.json' and Disk.fail_head:
            raise OSError('injected head switch failure')
        stage = self.path / 'test-stage'
        stage.write_bytes(raw)
        stage.replace(self.path / name)
        self.replacements[name] += 1


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


package = ModuleType(PACKAGE)
package.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = package
module('fuelcheck_storage', PrivateDirectory=Disk, StorageError=ValueError, encode=encode,
       decode=json.loads, digest=lambda raw:hashlib.sha256(raw).hexdigest())
module('provider_snapshots', validation=SimpleNamespace(generation=lambda function:function))
module('provider_compliance')
module('routine_policy', utc=lambda value:value.astimezone(timezone.utc), WINDOW=timedelta(days=31),
       POLICIES={p:{'maximum_ceiling':10000,'operations':('full','prices')} for p in ('NSW','QLD','VIC','NT','WA')})
journal = load('routine_journal')
journal.Directory = Disk
storage = load('routine_storage')
NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


class RuntimeJournalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        Disk.fail_head = False

    def open(self, provider, **kwargs):
        return storage.Store(self.root / provider, provider, 'account', 'connection', 1000, **kwargs)

    def test_v2_preserves_request_and_charge_on_restart_for_every_provider(self):
        for provider in ('NSW','QLD','VIC','NT','WA'):
            with self.subTest(provider=provider):
                store = self.open(provider, create=True)
                op = 'full' if provider == 'NSW' else 'prices'
                request = store.reserve(op,NOW,timedelta(0))
                legacy = {p.relative_to(store.path):p.read_bytes() for p in store.path.rglob('*.json')}
                store.activate_checkpoint()
                store.close()
                store = self.open(provider)
                store.handoff(request,NOW)
                store.response(request,200,NOW)
                store._append('finish',NOW, requests=[request],operation=op,outcome='success',
                              next_due=NOW.isoformat(),hold=None,cache=None)
                next_request = store.reserve(op,NOW+timedelta(minutes=1),timedelta(0))
                store.close()
                store = self.open(provider)
                state, charges = store.read_accounting()
                self.assertEqual(next_request,5)
                self.assertEqual(state['responses'],{request:200})
                self.assertEqual(set(state['pending']),{next_request})
                self.assertEqual(len(charges),2)
                for name, raw in legacy.items():
                    self.assertEqual((store.path / name).read_bytes(),raw)
                self.assertTrue((store.path / journal.FENCE).is_file())
                with self.assertRaisesRegex(ValueError,'unknown_routine_artifact'):
                    store.scan()

    def test_failed_head_commit_cannot_advance_sequence_or_charges(self):
        store = self.open('QLD',create=True)
        store.activate_checkpoint()
        Disk.fail_head=True
        with self.assertRaises(OSError):
            store.reserve('prices',NOW,timedelta(0))
        Disk.fail_head=False
        self.assertEqual(store.charges(),[])
        self.assertEqual(store.reserve('prices',NOW,timedelta(0)),1)

    def test_nsw_compaction_preserves_civil_reporting_and_rolling_charges(self):
        api=load('api_usage')
        store=self.open('NSW',create=True)
        raw='a'*64
        cache=dict(type='OneGovCombined.v1',references=[],catalogues={},
                   evidence={'full':{'body_sha256':raw}},
                   outcomes={member+':full':{'status':'accepted'} for member in ('NSW','TAS')})

        def cycle(at):
            request=store.reserve('full',at,timedelta(0))
            store.handoff(request,at)
            store.response(request,200,at)
            store._append('finish',at,requests=[request],operation='full',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)

        for i in range(12):
            cycle(NOW-timedelta(days=130-i))
        store.activate_checkpoint()
        for i in range(11):
            cycle(NOW-timedelta(hours=12-i))
        before,charges=store.read_accounting()
        expected=api.routine_projection(before,charges,now=NOW,zone='Australia/Sydney',operations=('full',))
        expected_rolling=[row for row in charges if row[1]>NOW-timedelta(days=31)]
        self.assertTrue(store.maintain_checkpoint(NOW))
        store.close()
        store=self.open('NSW')
        after,new_charges=store.read_accounting()
        self.assertEqual(len(after['events']),44)
        self.assertEqual(after['events'].tip,92)
        self.assertEqual(new_charges,expected_rolling)
        self.assertEqual(after['cache'],cache)
        self.assertEqual(api.routine_projection(after,new_charges,now=NOW,zone='Australia/Sydney',
                                                operations=('full',)),expected)
        self.assertEqual(store.reserve('full',NOW,timedelta(0)),93)

    def test_other_provider_checkpoint_preserves_its_cache_and_lifetime_usage(self):
        api=load('api_usage')
        doc={'body_sha256':'a'*64,'operation':'prices'}
        cases={
            'QLD':dict(type='QLD',documents=[doc]),
            'NT':dict(type='NT.Current.v1',accepted=[doc],pending=[]),
            'WA':dict(type='WA.Operational.v1',slot=0,documents=[doc]),
            'VIC':dict(type='VIC.Coherent.v1',accepted=[doc],pending=[]),
        }
        for provider,cache in cases.items():
            with self.subTest(provider=provider):
                store=self.open(provider,create=True)
                def cycle(at):
                    request=store.reserve('prices',at,timedelta(0))
                    store.handoff(request,at)
                    store.response(request,200,at)
                    store._append('finish',at,requests=[request],operation='prices',outcome='success',
                                  next_due=at.isoformat(),hold=None,cache=cache)
                for i in range(5):
                    cycle(NOW-timedelta(days=140-i))
                store.activate_checkpoint()
                for i in range(32 if provider=='VIC' else 10):
                    cycle(NOW-timedelta(minutes=64-2*i))
                before,charges=store.read_accounting()
                project=lambda state,rows:api.routine_projection(
                    state,rows,now=NOW,zone='Australia/Perth',operations=('prices',))
                expected=project(before,charges)
                self.assertTrue(store.maintain_checkpoint(NOW))
                store.close()
                store=self.open(provider)
                after,retained=store.read_accounting()
                self.assertEqual(after['cache'],cache)
                self.assertEqual(after['events'].tip,before['events'].tip)
                self.assertEqual(len(after['events']),len(before['events'])-20)
                self.assertEqual(project(after,retained),expected)

    def test_retirement_requires_separate_authority_and_holds_live_bodies(self):
        store=self.open('NSW',create=True)
        names=['a'*64,'b'*64,'c'*64]
        def cache(hash):
            return dict(type='OneGovCombined.v1',references=[],catalogues={},
                        evidence={'full':{'body_sha256':hash}})
        for i,digest in enumerate(names):
            at=NOW+timedelta(minutes=i)
            request=store.reserve('full',at,timedelta(0))
            store.handoff(request,at)
            store.response(request,200,at)
            store._append('finish',at,requests=[request],operation='full',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache(digest))
            (store.path/('body-'+digest+'.bin')).write_bytes(b'synthetic')
        store.activate_checkpoint()
        self.assertFalse(store.maintain_checkpoint(NOW))
        self.assertTrue(all((store.path/('body-'+value+'.bin')).exists() for value in names))
        self.assertEqual(store.retirement_preview()['candidate'],2)
        store.authorise_retirement()
        # Only the file primitive is a seam here. Queue and activation remain
        # durable and reload through the real v2 store.
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        self.assertTrue(store.maintain_checkpoint(NOW))
        self.assertFalse(any((store.path/('body-'+value+'.bin')).exists() for value in names[:2]))
        self.assertTrue((store.path/('body-'+names[-1]+'.bin')).exists())
        self.assertTrue(store.maintain_checkpoint(NOW))
        self.assertFalse(store.maintain_checkpoint(NOW))
        self.assertFalse(list(store.path.rglob('e-*.json')))
        self.assertEqual(store.retirement_preview()['candidate'],0)
        self.assertEqual(len(store.charges()),3)

    def test_retirement_retries_after_interrupted_head_commit_without_losing_charges(self):
        store=self.open('NSW',create=True)
        digest='d'*64
        cache=dict(type='OneGovCombined.v1',references=[],catalogues={},
                   evidence={'full':{'body_sha256':digest}})
        for i in range(3):
            at=NOW+timedelta(minutes=i)
            request=store.reserve('full',at,timedelta(0))
            store.handoff(request,at)
            store.response(request,200,at)
            store._append('finish',at,requests=[request],operation='full',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)
        store.activate_checkpoint()
        store.authorise_retirement()
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        Disk.fail_head=True
        with self.assertRaises(OSError):
            store.maintain_checkpoint(NOW+timedelta(minutes=4))
        Disk.fail_head=False
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),3)
        store.close()
        store=self.open('NSW')
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        self.assertTrue(store.maintain_checkpoint(NOW+timedelta(minutes=4)))
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertTrue(store.maintain_checkpoint(NOW+timedelta(minutes=4)))
        self.assertEqual(len(store.charges()),3)
        self.assertEqual(store.state()['cache'],cache)

    def test_interrupted_cutover_stays_legacy_and_retry_captures_later_charge(self):
        store=self.open('QLD',create=True)
        original=store.io.write_once
        def fail_fence(name,raw):
            if name==journal.FENCE:
                raise OSError('injected cutover interruption')
            return original(name,raw)
        store.io.write_once=fail_fence
        with self.assertRaises(OSError):
            store.activate_checkpoint()
        request=store.reserve('prices',NOW,timedelta(0))
        self.assertEqual(request,1)
        store.io.write_once=original
        self.assertEqual(store.activate_checkpoint().tip,1)
        self.assertEqual(len(store.charges()),1)

    def test_missing_legacy_fence_does_not_select_stale_accounting(self):
        store=self.open('QLD',create=True)
        store.activate_checkpoint()
        store.reserve('prices',NOW,timedelta(0))
        (store.path/journal.FENCE).unlink()
        with self.assertRaisesRegex(ValueError,'routine_v2_legacy_fence_missing'):
            self.open('QLD')

    def test_missing_tail_record_fails_closed_even_with_valid_head_checksum(self):
        store=self.open('QLD',create=True)
        store.activate_checkpoint()
        store.reserve('prices',NOW,timedelta(0))
        path=store._journal_path()/journal.HEAD
        packet=json.loads(path.read_bytes())
        packet['record']['tail']=[]
        packet['sha256']=hashlib.sha256(encode(packet['record'])).hexdigest()
        path.write_bytes(encode(packet))
        with self.assertRaisesRegex(ValueError,'routine_checkpoint_tail_incomplete'):
            self.open('QLD')

    def test_closed_vic_receipt_requires_a_later_successful_publication(self):
        path=ROOT/'vic_replay.py'
        parsed=ast.parse(path.read_text(encoding='utf8'))
        selected=[node for node in parsed.body if isinstance(node,ast.FunctionDef)
                  and node.name in ('close_expired_validation','read_expired_validation')]
        prior=dict(request_id=4,resolved_through=(NOW-timedelta(days=3)).isoformat(),
                   verified_at=(NOW-timedelta(days=2)).isoformat())
        symbols=dict(datetime=datetime,utc=lambda at:at.astimezone(timezone.utc),
                     read_expired_validation=lambda *_:prior)
        exec(compile(ast.Module(body=selected[:1],type_ignores=[]),str(path),'exec'),symbols)
        active=dict(type='VIC.Coherent.v1',accepted=[{'operation':'prices'}],pending=[])
        accepted=dict(cache=active,operation='prices',outcome='success',at=NOW.isoformat())
        failed=dict(requests=[4],processing_diagnostic={'response_envelope':{'body_sha256':'a'*64}})
        state=dict(cache=active,pending={},hold=None,cycles=[failed,accepted])
        close=symbols['close_expired_validation']
        receipt=close(None,state)
        self.assertEqual(receipt['retained_price_sha256'],'a'*64)
        self.assertEqual(receipt['superseded_at'],NOW.isoformat())
        accepted['at']=prior['verified_at']
        self.assertIsNone(close(None,state))
        self.assertIsNone(close(None,dict(state,hold='unresolved')))
        exec(compile(ast.Module(body=selected[1:],type_ignores=[]),str(path),'exec'),symbols)
        self.assertEqual(symbols['read_expired_validation'](None,{'closed_vic_validation':receipt}),receipt)

    def test_qld_identity_retirement_uses_latest_committed_claims(self):
        store=self.open('QLD',create=True)
        current,previous='b'*64,'a'*64
        for i,root in enumerate((previous,current)):
            at=NOW+timedelta(minutes=i)
            request=store.reserve('prices',at,timedelta(0))
            store.handoff(request,at)
            store.response(request,200,at)
            cache=dict(type='QLD',documents=[{'operation':'stations','body_sha256':root}])
            store._append('finish',at,requests=[request],operation='prices',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)
            (store.path/('body-'+root+'.bin')).write_bytes(b'synthetic')
        store.activate_checkpoint()
        store.authorise_retirement()
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        store.maintain_checkpoint(NOW,identity_sources=frozenset([previous]))
        self.assertTrue((store.path/('body-'+previous+'.bin')).exists())
        store.maintain_checkpoint(NOW,identity_sources=None)
        self.assertTrue((store.path/('body-'+previous+'.bin')).exists())
        store.maintain_checkpoint(NOW,identity_sources=frozenset())
        self.assertFalse((store.path/('body-'+previous+'.bin')).exists())
        self.assertTrue((store.path/('body-'+current+'.bin')).exists())

    def test_sustained_retirement_drains_legacy_and_bounds_replacement_files(self):
        store=self.open('QLD',create=True)
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)

        def cycle(index,at):
            root=hashlib.sha256(str(index).encode()).hexdigest()
            body=store.path/('body-'+root+'.bin')
            body.write_bytes(b'x'*65536)
            request=store.reserve('prices',at,timedelta(0))
            store.handoff(request,at)
            store.response(request,200,at)
            store._append('finish',at,requests=[request],operation='prices',outcome='success',
                          next_due=at.isoformat(),hold=None,
                          cache=dict(type='QLD',documents=[{'operation':'prices','body_sha256':root}]))
            return body

        for i in range(12):
            cycle(i,NOW-timedelta(days=150-i))
        legacy_bytes=sum(p.stat().st_size for p in store.path.rglob('*') if p.is_file())
        store.activate_checkpoint()
        store.authorise_retirement()
        opens=[]
        for round_number in range(3):
            current=NOW+timedelta(days=round_number*100)
            for offset in range(12):
                body=cycle(12+round_number*12+offset,current+timedelta(minutes=offset))
            at=current+timedelta(hours=1)
            for _ in range(16):
                if not store.maintain_checkpoint(at):
                    break
            state=store.state()
            opens.append(len(state['events']))
            self.assertEqual(len(list(store._journal_path().glob('checkpoint-*.json'))),2)
            self.assertEqual(list(store.path.glob('body-*.bin')),[body])
            self.assertFalse(list(store.path.rglob('e-*.json')))
        total_bytes=sum(p.stat().st_size for root in (store.path,store._journal_path())
                        for p in root.rglob('*') if p.is_file())
        self.assertEqual(opens,[48,48,48])
        self.assertLess(total_bytes,legacy_bytes//2)
        self.assertEqual(store.state()['events'].tip,192)

    def test_corrupt_v2_head_never_falls_back_to_legacy(self):
        store = self.open('QLD',create=True)
        store.activate_checkpoint()
        (store._journal_path() / journal.HEAD).write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'routine_v2_head_invalid'):
            self.open('QLD')


if __name__ == '__main__':
    unittest.main()
