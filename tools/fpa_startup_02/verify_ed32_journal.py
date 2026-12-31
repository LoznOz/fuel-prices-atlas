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

    def test_fresh_all_providers_checkpoint_before_first_reservation_and_restart(self):
        for provider in ('NSW','QLD','VIC','WA','NT'):
            with self.subTest(provider=provider):
                store=self.open(provider,create=True,auto_fresh=True)
                self.assertTrue((store._journal_path()/journal.ACTIVE).exists())
                self.assertTrue((store._journal_path()/journal.BODY_RETIREMENT).exists())
                self.assertFalse((store._journal_path()/journal.RETIREMENT).exists())
                self.assertEqual(store.state()['legacy_body_roots'],[])
                request=store.reserve('prices',NOW,timedelta(0))
                self.assertEqual(request,1)
                store.close();store=self.open(provider,auto_fresh=True)
                self.assertEqual(len(store.charges()),1)
                self.assertIn(request,store.state()['pending'])
                store.close()

    def test_fresh_initialization_recovers_interrupted_durable_writes(self):
        original=Disk.write_once
        for index,name in enumerate((storage.FRESH_INTENT,'origin.json',journal.BODY_RETIREMENT,
                                     journal.FENCE,journal.ACTIVE)):
            with self.subTest(name=name):
                provider=('NSW','QLD','VIC','WA','NT')[index]
                failed=[]
                def injected(directory,leaf,raw):
                    original(directory,leaf,raw)
                    if leaf==name and not failed:
                        failed.append(True);raise OSError('interrupted after durable write')
                Disk.write_once=injected
                try:
                    with self.assertRaises(OSError):self.open(provider,create=True,auto_fresh=True)
                finally:Disk.write_once=original
                store=self.open(provider,auto_fresh=True)
                self.assertTrue((store._journal_path()/journal.ACTIVE).exists())
                self.assertTrue((store._journal_path()/journal.BODY_RETIREMENT).exists())
                self.assertEqual(store.state()['legacy_body_roots'],[])
                store.close()

    def test_existing_seeded_and_ambiguous_stores_are_not_automatically_migrated(self):
        store=self.open('NSW',create=True)
        store.close();store=self.open('NSW',auto_fresh=True)
        self.assertFalse((store.path/storage.FRESH_INTENT).exists())
        self.assertFalse(store._journal_path().exists());store.close()
        store=self.open('QLD',create=True,seed=(('prices',NOW),),auto_fresh=True)
        self.assertFalse((store.path/storage.FRESH_INTENT).exists())
        self.assertFalse(store._journal_path().exists());store.close()
        (self.root/'VIC-journal-v2').mkdir()
        with self.assertRaisesRegex(ValueError,'routine_fresh_journal_ambiguous'):
            self.open('VIC',create=True,auto_fresh=True)

    def test_interrupted_fresh_head_switch_retries_and_unknown_data_holds(self):
        Disk.fail_head=True
        with self.assertRaises(OSError):self.open('NSW',create=True,auto_fresh=True)
        Disk.fail_head=False
        store=self.open('NSW',auto_fresh=True)
        self.assertEqual(store.state()['legacy_body_roots'],[])
        request=store.reserve('prices',NOW,timedelta(0))
        marker=store._journal_path()/journal.BODY_RETIREMENT
        marker.unlink();store.close()
        with self.assertRaisesRegex(ValueError,'routine_fresh_incomplete_with_data'):
            self.open('NSW',auto_fresh=True)
        self.assertFalse(marker.exists())
        self.assertEqual(request,1)

    def synthetic_legacy_verifier(self,store,*,enable=False):
        # The temporary development guard is enabled only for disposable test
        # files; no production caller or authority is created by this seam.
        if enable:
            previous=storage._LEGACY_EVENT_PROOF_IMPLEMENTED
            storage._LEGACY_EVENT_PROOF_IMPLEMENTED=True
            self.addCleanup(setattr,storage,'_LEGACY_EVENT_PROOF_IMPLEMENTED',previous)
        def check(io,name,expected,*,remove,missing_ok):
            path=io.path/name
            if not path.exists():
                if missing_ok:return False
                raise ValueError('routine_legacy_once_event_missing')
            raw=path.read_bytes()
            if len(raw)>storage.MAX_LEGACY_EVENT_BYTES:raise ValueError('routine_legacy_once_event_too_large')
            if hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('routine_legacy_once_event_changed')
            if remove:path.unlink()
            return True
        store._checked_legacy_event=check

    def test_one_time_legacy_event_pass_is_bounded_retryable_and_never_creates_marker(self):
        store=self.open('NSW',create=True)
        for i in range(9):
            at=NOW+timedelta(minutes=i)
            request=store.reserve('full',at,timedelta(0));store.handoff(request,at);store.response(request,200,at)
            store.complete([request],'full','success',at,at)
        store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        paths=sorted(str(path.relative_to(self.root)) for path in self.root.rglob('*'))
        before=store.legacy_event_retirement_preview()
        self.assertEqual(paths,sorted(str(path.relative_to(self.root)) for path in self.root.rglob('*')))
        self.assertEqual((before['remaining_slots'],before['batch_slots']),(36,32))
        self.assertFalse(before['legacy_retirement_marker'])
        original=journal.Journal._save_head;calls=[]
        def fail_second(handle,record):
            calls.append(True)
            if len(calls)==2:raise OSError('injected head switch failure')
            return original(handle,record)
        journal.Journal._save_head=fail_second
        try:
            with self.assertRaises(OSError):store.retire_legacy_events_once(review_token=before['review_token'])
        finally:journal.Journal._save_head=original
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),9)
        retry=store.legacy_event_retirement_preview();self.assertTrue(retry['retry_intent'])
        self.assertNotEqual(retry['review_token'],before['review_token'])
        self.assertEqual(store.retire_legacy_events_once(review_token=retry['review_token'])['processed_slots'],32)
        self.assertEqual(len(store.charges()),9)
        self.assertFalse((store._journal_path()/journal.RETIREMENT).exists())
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_review_changed'):
            store.retire_legacy_events_once(review_token=before['review_token'])
        store.close();store=self.open('NSW')
        self.synthetic_legacy_verifier(store)
        review=store.legacy_event_retirement_preview()
        self.assertEqual((review['remaining_slots'],review['batch_slots']),(4,4))
        self.assertEqual(store.retire_legacy_events_once(review_token=review['review_token'])['processed_slots'],4)
        self.assertFalse(list(store.path.rglob('e-*.json')))
        self.assertEqual(len(store.charges()),9)
        self.assertIsNone(store.legacy_event_retirement_preview()['review_token'])
        self.assertFalse((store._journal_path()/journal.RETIREMENT).exists())
        store.authorise_retirement()
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_broad_marker_present'):
            store.legacy_event_retirement_preview()

    def test_one_time_legacy_event_pass_refuses_pending_and_changed_head(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        token=store.legacy_event_retirement_preview()['review_token']
        store.reserve('full',NOW+timedelta(minutes=1),timedelta(0))
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_held'):
            store.retire_legacy_events_once(review_token=token)
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),2)

    def test_one_time_legacy_event_review_rejects_stale_head_and_invalid_token(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        review=store.legacy_event_retirement_preview()
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_review_invalid'):
            store.retire_legacy_events_once(review_token='invalid')
        store._append('resume',NOW+timedelta(minutes=1))
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_review_changed'):
            store.retire_legacy_events_once(review_token=review['review_token'])
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),1)
        self.assertFalse((store._journal_path()/journal.RETIREMENT).exists())

    def test_one_time_legacy_event_execution_is_disabled_pending_verification(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store)
        review=store.legacy_event_retirement_preview()
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_proof_required'):
            store.retire_legacy_events_once(review_token=review['review_token'])
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),1)

    def test_one_time_legacy_review_refuses_changed_or_missing_events(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        paths=sorted(store.path.rglob('e-*.json')); original=paths[0].read_bytes()
        paths[0].write_bytes(original+b'changed')
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_event_changed'):
            store.legacy_event_retirement_preview()
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        paths[0].unlink()
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_event_missing'):
            store.legacy_event_retirement_preview()
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),3)
        self.assertEqual(len(store.charges()),1)

    def test_one_time_legacy_review_refuses_oversized_event(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        path=sorted(store.path.rglob('e-*.json'))[0]
        path.write_bytes(b'x'*(storage.MAX_LEGACY_EVENT_BYTES+1))
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_event_too_large'):
            store.legacy_event_retirement_preview()
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),1)

    def test_one_time_intent_blocks_broad_authority_until_retry(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        review=store.legacy_event_retirement_preview()
        original=store._checked_legacy_event
        def interrupt(io,name,expected,*,remove,missing_ok):
            if remove:raise OSError('injected interruption before unlink')
            return original(io,name,expected,remove=remove,missing_ok=missing_ok)
        store._checked_legacy_event=interrupt
        with self.assertRaises(OSError):store.retire_legacy_events_once(review_token=review['review_token'])
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_intent_pending'):
            store.authorise_retirement()
        self.assertFalse((store._journal_path()/journal.RETIREMENT).exists())
        store._checked_legacy_event=original
        retry=store.legacy_event_retirement_preview();self.assertTrue(retry['retry_intent'])
        self.assertEqual(store.retire_legacy_events_once(review_token=retry['review_token'])['removed_files_this_call'],4)
        self.assertEqual(len(store.charges()),1)

    def test_one_time_intent_commit_failure_never_unlinks(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        review=store.legacy_event_retirement_preview();original=journal.Journal._save_head
        def fail(*args):raise OSError('injected intent commit failure')
        journal.Journal._save_head=fail
        try:
            with self.assertRaises(OSError):store.retire_legacy_events_once(review_token=review['review_token'])
        finally:journal.Journal._save_head=original
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),1)
        retry=store.legacy_event_retirement_preview()
        self.assertFalse(retry['retry_intent'])
        self.assertEqual(retry['review_token'],review['review_token'])
        self.assertEqual(store.retire_legacy_events_once(review_token=retry['review_token'])['removed_files_this_call'],4)

    def test_one_time_intent_rechecks_remaining_files_before_retry(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        review=store.legacy_event_retirement_preview(); original=store._checked_legacy_event; removed=[]
        def interrupt(io,name,expected,*,remove,missing_ok):
            if remove and len(removed)==2:raise OSError('injected partial unlink')
            result=original(io,name,expected,remove=remove,missing_ok=missing_ok)
            if remove and result:removed.append(name)
            return result
        store._checked_legacy_event=interrupt
        with self.assertRaises(OSError):store.retire_legacy_events_once(review_token=review['review_token'])
        store._checked_legacy_event=original
        remaining=sorted(store.path.rglob('e-*.json'));self.assertEqual(len(remaining),2)
        raw=remaining[0].read_bytes();remaining[0].write_bytes(raw+b'changed')
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_event_changed'):
            store.legacy_event_retirement_preview()
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),2)
        remaining[0].write_bytes(raw)
        retry=store.legacy_event_retirement_preview();self.assertTrue(retry['retry_intent'])
        result=store.retire_legacy_events_once(review_token=retry['review_token'])
        self.assertEqual((result['processed_slots'],result['removed_files_this_call']),(4,2))
        self.assertEqual(len(store.charges()),1)

    def test_cutover_records_exact_bounded_legacy_event_proofs(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW)
        paths=sorted(store.path.rglob('e-*.json'))
        expected=[hashlib.sha256(path.read_bytes()).hexdigest() for path in paths]
        store.activate_checkpoint()
        self.assertEqual(store.state()['legacy_event_proofs'],expected)
        store.close();store=self.open('NSW')
        self.assertEqual(store.state()['legacy_event_proofs'],expected)
        self.assertEqual(len(store.charges()),1)

    def test_cutover_proof_limit_fails_closed_without_blocking_migration(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW)
        original=storage.MAX_LEGACY_EVENT_PROOFS;storage.MAX_LEGACY_EVENT_PROOFS=3
        try:store.activate_checkpoint()
        finally:storage.MAX_LEGACY_EVENT_PROOFS=original
        self.assertNotIn('legacy_event_proofs',store.state())
        self.assertEqual(len(store.charges()),1)
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_event_proof_required'):
            store.legacy_event_retirement_preview()
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)

    def test_one_time_legacy_events_require_committed_activation(self):
        store=self.open('NSW',create=True)
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_inactive'):
            store.legacy_event_retirement_preview()
        store.activate_checkpoint()
        active=store._journal_path()/journal.ACTIVE;raw=active.read_bytes();active.unlink()
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_inactive'):
            store.legacy_event_retirement_preview()
        active.write_bytes(raw)

    def test_one_time_legacy_events_preserve_unclassified_body_evidence(self):
        store=self.open('NSW',create=True)
        body='body-'+'d'*64+'.bin';store.io.write_once(body,b'protected-synthetic')
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        with self.assertRaisesRegex(ValueError,'routine_legacy_once_body_classification_required'):
            store.legacy_event_retirement_preview()
        self.assertEqual(store.io.read(body),b'protected-synthetic')
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)

    def test_one_time_legacy_event_batch_stops_at_day_boundary(self):
        store=self.open('NSW',create=True)
        for at in (NOW,NOW+timedelta(days=1)):
            request=store.reserve('full',at,timedelta(0));store.handoff(request,at);store.response(request,200,at)
            store.complete([request],'full','success',at,at)
        store.activate_checkpoint();self.synthetic_legacy_verifier(store,enable=True)
        review=store.legacy_event_retirement_preview()
        self.assertEqual((review['remaining_slots'],review['batch_slots']),(8,4))
        self.assertEqual(store.retire_legacy_events_once(review_token=review['review_token'])['processed_slots'],4)
        self.assertEqual(store.legacy_event_retirement_preview()['remaining_slots'],4)

    def test_one_time_legacy_event_review_rejects_invalid_or_overlapping_ranges(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        invalid=[{'not-a-day':[1,4]},{'2026-12-12':[4,1]},
                 {'2026-12-12':[1,5]},{'2026-12-12':[True,4]},
                 {'2026-12-12':[1,3],'2026-12-13':[3,4]}]
        for ranges in invalid:
            with self.subTest(ranges=ranges):
                handle=store._open_journal()
                try:
                    anchor,projection,tail,_,head=handle.load();self.assertFalse(tail)
                    projection['legacy_retirement']=ranges
                    handle.checkpoint(anchor,projection,previous=head)
                finally:handle.close()
                with self.assertRaisesRegex(ValueError,'routine_legacy_once_classification_invalid'):
                    store.legacy_event_retirement_preview()
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)

    def test_one_time_legacy_review_rejects_invalid_durable_intents(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW);store.activate_checkpoint()
        self.synthetic_legacy_verifier(store,enable=True)
        base={'schema':'fpa.routine.legacy-event-intent.v1','day':NOW.date().isoformat(),'first':1,'last':4}
        for intent in ({**base,'schema':'unknown'},{**base,'day':'2026-12-13'},
                       {**base,'first':2},{**base,'last':5},{**base,'first':True},
                       {**base,'extra':1}):
            with self.subTest(intent=intent):
                handle=store._open_journal()
                try:
                    anchor,projection,tail,_,head=handle.load();self.assertFalse(tail)
                    projection['legacy_event_intent']=intent
                    handle.checkpoint(anchor,projection,previous=head)
                finally:handle.close()
                with self.assertRaisesRegex(ValueError,'routine_legacy_once_intent_invalid'):
                    store.legacy_event_retirement_preview()
                with self.assertRaisesRegex(ValueError,'routine_legacy_once_intent_pending'):
                    store.authorise_retirement()
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),4)
        self.assertEqual(len(store.charges()),1)
        self.assertFalse((store._journal_path()/journal.RETIREMENT).exists())

    def test_legacy_root_validation_preserves_strict_sorted_unique_hex(self):
        store=self.open('NSW',create=True)
        try:
            store.activate_checkpoint();handle=store._open_journal()
            try:anchor,projection,_,_,_=handle.load()
            finally:handle.close()
            a,b='a'*64,'b'*64
            self.assertEqual(store._restore_projection(anchor,dict(projection,legacy_body_roots=[a,b]))['legacy_body_roots'],[a,b])
            for roots in ([a,a],[b,a],['A'*64],['g'*64],['a'*63],['a'*64+'\n'],[None],'not-a-list'):
                with self.subTest(roots=roots),self.assertRaises(ValueError):
                    store._restore_projection(anchor,dict(projection,legacy_body_roots=roots))
        finally:store.close()

    def test_nt_recurring_retirement_keeps_legacy_and_current_cohorts_after_restart(self):
        roots=[f'{number:064x}' for number in range(4)]
        def cache(accepted,pending=()):
            return {'type':'NT.Current.v1','accepted':[{'body_sha256':roots[i]} for i in accepted],
                    'pending':[{'body_sha256':roots[i]} for i in pending]}
        store=self.open('NT',create=True)
        store.io.write_once('body-'+roots[0]+'.bin',b'legacy-synthetic')
        def publish(value,at):
            request=store.reserve('prices',at,timedelta(0))
            store.handoff(request,at);store.response(request,200,at)
            store._append('finish',at,requests=[request],operation='prices',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=value)
        publish(cache([0]),NOW)
        store.activate_checkpoint()
        # Simulate an earlier classified NT checkpoint which lacked a queue.
        handle=store._open_journal()
        try:
            anchor,projection,tail,_,head=handle.load()
            self.assertFalse(tail);projection.pop('retirement')
            handle.checkpoint(anchor,projection,previous=head)
        finally:handle.close()
        self.assertEqual(store.state()['retirement']['queue'],[])
        store.authorise_body_retirement()
        publish(cache([0],[1]),NOW+timedelta(minutes=1))
        publish(cache([1],[2]),NOW+timedelta(minutes=2))
        publish(cache([2],[3]),NOW+timedelta(minutes=3))
        removed=[];store._remove_superseded_body=removed.append
        Disk.fail_head=True
        try:
            with self.assertRaisesRegex(OSError,'injected head switch failure'):
                store.maintain_checkpoint(NOW+timedelta(minutes=4),return_state=True)
        finally:Disk.fail_head=False
        self.assertEqual(removed,[roots[1]])
        self.assertEqual(store.state()['retirement']['queue'],[roots[0],roots[1]])
        self.assertEqual(len(store.charges()),4)
        state=store.maintain_checkpoint(NOW+timedelta(minutes=4),return_state=True)
        self.assertEqual(removed,[roots[1],roots[1]])
        self.assertEqual(state['legacy_body_roots'],[roots[0]])
        self.assertEqual(state['retirement']['queue'],[roots[0]])
        self.assertEqual(len(store.charges()),4)
        store.close();store=self.open('NT')
        restored=store.state()
        self.assertEqual(restored['retirement']['queue'],[roots[0]])
        self.assertEqual(restored['cache'],cache([2],[3]))
        self.assertEqual(len(store.charges()),4)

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

    def test_broad_marker_allows_compaction_without_legacy_deletion(self):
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
        store.authorise_retirement()
        legacy_files={p.relative_to(store.path):p.read_bytes() for p in store.path.rglob("e-*.json")}
        store._unlink_private_artifact=lambda *args: self.fail("legacy artifact must not be deleted")
        for i in range(11):
            cycle(NOW-timedelta(hours=12-i))
        before,charges=store.read_accounting()
        expected=api.routine_projection(before,charges,now=NOW,zone='Australia/Sydney',operations=('full',))
        expected_rolling=[row for row in charges if row[1]>NOW-timedelta(days=31)]
        Disk.fail_head=True
        try:
            with self.assertRaises(OSError):store.maintain_checkpoint(NOW)
        finally:Disk.fail_head=False
        store.close();store=self.open('NSW')
        self.assertEqual(store.charges(),charges)
        self.assertEqual({p.relative_to(store.path):p.read_bytes() for p in store.path.rglob("e-*.json")},legacy_files)
        store._unlink_private_artifact=lambda *args: self.fail("legacy artifact must not be deleted")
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
        self.assertEqual({p.relative_to(store.path):p.read_bytes() for p in store.path.rglob("e-*.json")},legacy_files)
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

    def test_checkpoint_preview_is_read_only_and_detects_pending(self):
        store=self.open('NSW',create=True)
        before=sorted(store.path.rglob('*'))
        preview=store.checkpoint_activation_preview()
        self.assertEqual(preview['state'],'legacy')
        self.assertTrue(preview['eligible_to_review'])
        self.assertEqual(sorted(store.path.rglob('*')),before)
        request=store.reserve('full',NOW,timedelta(0))
        self.assertFalse(store.checkpoint_activation_preview()['eligible_to_review'])
        self.assertEqual(store.checkpoint_activation_preview()['pending'],1)
        self.assertEqual(len(store.charges()),1)
        store.handoff(request,NOW);store.response(request,200,NOW)
        store._append('finish',NOW,requests=[request],operation='full',outcome='success',
                      next_due=NOW.isoformat(),hold=None,cache=None)
        store.activate_checkpoint(review_token=store.checkpoint_activation_preview()['review_token'])
        after=store.checkpoint_activation_preview()
        self.assertEqual(after['state'],'active')
        self.assertEqual(after['pending'],0)
        self.assertEqual(len(store.charges()),1)
        marker=store._journal_path()/journal.ACTIVE
        raw=marker.read_bytes();marker.unlink()
        self.assertEqual(store.checkpoint_activation_preview()['state'],'activation_incomplete')
        self.assertFalse(marker.exists())
        marker.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'routine_v2_active_unverified'):
            store.checkpoint_activation_preview()
        marker.write_bytes(raw)

    def test_checkpoint_review_token_rejects_changed_or_pending_evidence(self):
        store=self.open('NSW',create=True)
        token=store.checkpoint_activation_preview()['review_token']
        (store.path/('body-'+'a'*64+'.bin')).write_bytes(b'synthetic')
        with self.assertRaisesRegex(ValueError,'routine_migration_preview_changed'):
            store.activate_checkpoint(review_token=token)
        self.assertFalse(store._has_fence())
        token=store.checkpoint_activation_preview()['review_token']
        store.reserve('full',NOW,timedelta(0))
        with self.assertRaisesRegex(ValueError,'routine_migration_preview_changed'):
            store.activate_checkpoint(review_token=token)
        pending=store.checkpoint_activation_preview()
        self.assertFalse(pending['eligible_to_review'])
        with self.assertRaisesRegex(ValueError,'routine_migration_review_required'):
            store.activate_checkpoint(review_token=pending['review_token'])
        self.assertFalse(store._has_fence())
        self.assertEqual(len(store.charges()),1)

    def test_incomplete_activation_requires_fresh_resume_review(self):
        store=self.open('NSW',create=True)
        token=store.checkpoint_activation_preview()['review_token']
        store.activate_checkpoint(review_token=token)
        marker=store._journal_path()/journal.ACTIVE
        marker.unlink()
        resume=store.checkpoint_activation_preview()
        self.assertEqual(resume['state'],'activation_incomplete')
        self.assertTrue(resume['eligible_to_review'])
        with self.assertRaisesRegex(ValueError,'routine_migration_preview_changed'):
            store.activate_checkpoint(review_token=token)
        self.assertFalse(marker.exists())
        store.activate_checkpoint(review_token=resume['review_token'])
        self.assertEqual(store.checkpoint_activation_preview()['state'],'active')
        with self.assertRaisesRegex(ValueError,'routine_migration_preview_changed'):
            store.activate_checkpoint(review_token=resume['review_token'])

    def test_retirement_scan_rotates_past_protected_backlog(self):
        store=self.open('NSW',create=True)
        roots=[f'{i:064x}' for i in range(129)]
        state={'cache':None,'retirement':{'queue':roots.copy(),'protected':[],'identity':[]}}
        removed=[]
        store._remove_superseded_body=removed.append
        for _ in range(2):
            state,retired=store._retire_bodies(state,extra_protected=roots[:128])
            self.assertFalse(retired)
            self.assertEqual(removed,[])
        state,retired=store._retire_bodies(state,extra_protected=roots[:128])
        self.assertTrue(retired)
        self.assertEqual(removed,[roots[-1]])
        self.assertEqual(state['retirement']['queue'],roots[:128])

    def test_whole_maintenance_pass_retains_large_protected_queue(self):
        # Exercise checkpoint load, queue selection, state reconstruction and
        # checkpoint write together; no performance claim is inferred here.
        store=self.open('NSW',create=True)
        store.activate_checkpoint()
        store.authorise_body_retirement()
        roots=[f'{i:064x}' for i in range(14001)]
        handle=store._open_journal()
        try:
            anchor,projection,tail,_,head=handle.load()
            state=store._state(tail,base=store._restore_projection(anchor,projection))
            state['legacy_body_roots']=roots[1:]
            state['retirement']={'queue':roots.copy(),'protected':[],'identity':[]}
            handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
        finally:handle.close()
        removed=[];store._remove_superseded_body=removed.append
        reads=[];writes=[];read=Disk.read;replace=Disk.replace_record
        def count_read(io,name):
            value=read(io,name);reads.append((name,len(value)));return value
        def count_replace(io,name,raw):
            writes.append((name,len(raw)));return replace(io,name,raw)
        Disk.read=count_read;Disk.replace_record=count_replace
        try:result=store.maintain_checkpoint(NOW,return_state=True);self.assertIsInstance(result,dict)
        finally:Disk.read=read;Disk.replace_record=replace
        self.assertEqual(removed,[roots[0]])
        self.assertLessEqual(len(reads),20)
        self.assertLessEqual(len(writes),2)
        self.assertLessEqual(max(size for _,size in reads+writes),journal.MAX_BYTES)
        self.assertTrue(any(name.startswith('checkpoint-') for name,_ in reads))
        self.assertTrue(any(name.startswith('checkpoint-') for name,_ in writes))
        restored=store.state()
        self.assertEqual(store._checkpoint_projection(result),store._checkpoint_projection(restored))
        self.assertEqual(restored['retirement']['queue'],roots[1:])
        self.assertEqual(restored['legacy_body_roots'],roots[1:])

    def test_retirement_cursor_does_not_skip_work_after_queue_shrinks(self):
        store=self.open('NSW',create=True)
        roots=[f'{i:064x}' for i in range(192)]
        state={'cache':None,'retirement':{'queue':roots.copy(),'protected':[],'identity':[]}}
        removed=[];store._remove_superseded_body=removed.append
        for _ in range((64+storage.RETIRE_BATCH_LIMIT-1)//storage.RETIRE_BATCH_LIMIT):
            state,retired=store._retire_bodies(state,extra_protected=roots[64:])
            self.assertTrue(retired)
        self.assertEqual(removed,roots[:64])
        self.assertEqual(state['retirement']['queue'],roots[64:])

    def test_sorted_legacy_lookup_matches_set_protection(self):
        roots=[f'{i:064x}' for i in range(256)]
        legacy=roots[::2]
        states=[{'cache':None,'retirement':{'queue':roots.copy(),'protected':[],'identity':[]}} for _ in range(2)]
        removed=[[],[]]
        stores=[SimpleNamespace(provider='NSW',_retirement_scan_cursor=0,
                  _remove_superseded_body=removed[i].append) for i in range(2)]
        for _ in range(5):
            outcomes=[]
            for i in range(2):
                states[i],changed=storage.Store._retire_bodies(stores[i],states[i],
                    extra_protected=legacy,legacy_sorted=bool(i))
                outcomes.append(changed)
            self.assertEqual(outcomes[0],outcomes[1])
            self.assertEqual(states[0],states[1])
            self.assertEqual(removed[0],removed[1])

    def test_returned_maintenance_state_matches_committed_restart_state(self):
        store=self.open('NSW',create=True)
        store.activate_checkpoint()
        for i in range(32):store._append('resume',NOW+timedelta(seconds=i))
        result=store.maintain_checkpoint(NOW+timedelta(minutes=1),return_state=True)
        self.assertIsInstance(result,dict)
        self.assertEqual(store._checkpoint_projection(result),store._checkpoint_projection(store.state()))
        store.close();store=self.open('NSW')
        self.assertEqual(store._checkpoint_projection(result),store._checkpoint_projection(store.state()))

    def test_one_minute_request_cycles_reach_tail_guard_before_150_minute_turn(self):
        store=self.open('QLD',create=True)
        store.activate_checkpoint()
        for minute in range(60):
            at=NOW+timedelta(minutes=minute)
            request=store.reserve('prices',at,timedelta(0))
            store.handoff(request,at);store.response(request,200,at)
            store._append('finish',at,requests=[request],operation='prices',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=None)
        with self.assertRaisesRegex(storage.BudgetHold,'routine_v2_maintenance_required'):
            store.reserve('prices',NOW+timedelta(minutes=60),timedelta(0))
        self.assertTrue(store.maintain_checkpoint(NOW+timedelta(minutes=60)))
        store.reserve('prices',NOW+timedelta(minutes=61),timedelta(0))
        self.assertEqual(len(store.charges()),61)

    def test_five_minute_turns_keep_up_with_one_minute_synthetic_cycles(self):
        for provider in ('QLD','NT'):
            with self.subTest(provider=provider):
                store=self.open(provider,create=True)
                store.activate_checkpoint();store.authorise_body_retirement()
                max_tail=0
                for minute in range(60):
                    at=NOW+timedelta(minutes=minute)
                    request=store.reserve('prices',at,timedelta(0))
                    store.handoff(request,at);store.response(request,200,at)
                    store._append('finish',at,requests=[request],operation='prices',outcome='success',
                                  next_due=at.isoformat(),hold=None,cache=None)
                    handle=store._open_journal()
                    try:max_tail=max(max_tail,len(handle.load()[2]))
                    finally:handle.close()
                    if (minute+1)%5==0:store.maintain_checkpoint(at)
                self.assertLess(max_tail,journal.TAIL_LIMIT-16)
                self.assertEqual(len(store.charges()),60)

    def test_batched_publication_matches_each_existing_transition(self):
        from ed32_isolated.routine_retirement import PublicationBatch,publication
        roots=[f'{i:064x}' for i in range(9)]
        def cache(provider,index):
            document={'body_sha256':roots[index],'operation':'stations' if index%3==0 else 'prices'}
            if provider=='NSW':return {'type':'NSW','reference':document}
            if provider=='VIC':return {'type':'VIC.Coherent.v1','accepted':[document],'pending':[]}
            if provider=='NT':return {'type':'NT.Current.v1','accepted':[document],'pending':[]}
            return {'type':'QLD','documents':[document]}
        for provider in ('NSW','QLD','VIC','NT'):
            for initial in (None,cache(provider,0)):
                with self.subTest(provider=provider,initial=initial is not None):
                    plan={'queue':roots[:5],'protected':[roots[1]],'identity':[roots[2]],'released_identity':[roots[8]]}
                    batch=PublicationBatch(provider,plan);expected=plan;previous=initial
                    for index in range(1,9):
                        current=cache(provider,index)
                        event={'cache':current,'hold':index==4,'outcome':'validation_failed' if index==6 else 'success'}
                        expected=publication(provider,expected,previous,event)
                        batch.apply(previous,event);previous=current
                        self.assertEqual(batch.result(),expected)
                    event={'cache':None,'hold':False,'outcome':'success'}
                    self.assertEqual(publication(provider,expected,previous,event),batch.result())

    def test_housekeeping_requires_current_review_and_does_not_authorise_legacy(self):
        store=self.open('NSW',create=True)
        store.activate_checkpoint(review_token=store.checkpoint_activation_preview()['review_token'])
        before=store.checkpoint_activation_preview()
        self.assertTrue(before['eligible_to_review'])
        self.assertFalse(before['routine_housekeeping_authorised'])
        self.assertFalse(before['legacy_retirement_marker'])
        self.assertFalse(before['recurring_body_marker'])
        with self.assertRaisesRegex(ValueError,'routine_migration_preview_changed'):
            store.authorise_body_retirement(review_token='0'*64)
        store.authorise_body_retirement(review_token=before['review_token'])
        after=store.checkpoint_activation_preview()
        self.assertTrue(after['routine_housekeeping_authorised'])
        self.assertFalse(after['legacy_retirement_marker'])
        self.assertTrue(after['recurring_body_marker'])
        journal_handle=store._open_journal()
        try:self.assertFalse(journal_handle.retirement_enabled())
        finally:journal_handle.close()
        store.authorise_retirement()
        combined=store.checkpoint_activation_preview()
        self.assertTrue(combined['legacy_retirement_marker'])
        self.assertTrue(combined['recurring_body_marker'])
        self.assertTrue(combined['routine_housekeeping_authorised'])

    def test_legacy_marker_alone_holds_automatic_housekeeping(self):
        store=self.open('NSW',create=True)
        store.activate_checkpoint()
        store.authorise_retirement()
        preview=store.checkpoint_activation_preview()
        self.assertTrue(preview['legacy_retirement_marker'])
        self.assertFalse(preview['recurring_body_marker'])
        self.assertFalse(preview['routine_housekeeping_authorised'])

    def test_existing_broad_marker_cannot_retire_legacy_on_restart(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW)
        store.activate_checkpoint();store.authorise_retirement()
        charges=store.charges();events=sorted(str(p.relative_to(store.path)) for p in store.path.rglob('e-*.json'))
        store.close();store=self.open('NSW')
        deleted=[];store._unlink_private_artifact=lambda io,name:deleted.append(name)
        self.assertFalse(store.maintain_checkpoint(NOW+timedelta(minutes=1)))
        self.assertEqual(deleted,[])
        self.assertEqual(sorted(str(p.relative_to(store.path)) for p in store.path.rglob('e-*.json')),events)
        self.assertEqual(store.charges(),charges)
        self.assertTrue(store.checkpoint_activation_preview()['legacy_retirement_marker'])

    def test_broad_marker_does_not_cancel_separate_recurring_authority(self):
        store=self.open('NSW',create=True)
        request=store.reserve('full',NOW,timedelta(0));store.handoff(request,NOW);store.response(request,200,NOW)
        store.complete([request],'full','success',NOW,NOW)
        store.activate_checkpoint()
        store.authorise_body_retirement(review_token=store.checkpoint_activation_preview()['review_token'])
        store.authorise_retirement()
        deleted=[];store._unlink_private_artifact=lambda io,name:deleted.append(name)
        self.assertFalse(store.maintain_checkpoint(NOW+timedelta(minutes=1)))
        self.assertEqual(deleted,[])
        preview=store.checkpoint_activation_preview()
        self.assertTrue(preview['legacy_retirement_marker'])
        self.assertTrue(preview['recurring_body_marker'])
        self.assertTrue(preview['routine_housekeeping_authorised'])

    def test_prepared_legacy_marker_blocks_activation_and_changes_review_token(self):
        store=self.open('NSW',create=True)
        before=store.checkpoint_activation_preview()
        prepared=journal.Journal(store._journal_path(),store.origin,create=True)
        try:prepared.io.write_once(journal.RETIREMENT,encode(prepared.retirement_authority()))
        finally:prepared.close()
        after=store.checkpoint_activation_preview()
        self.assertTrue(after['legacy_retirement_marker'])
        self.assertFalse(after['eligible_to_review'])
        self.assertNotEqual(after['review_token'],before['review_token'])
        with self.assertRaisesRegex(ValueError,'routine_migration_preview_changed'):
            store.activate_checkpoint(review_token=before['review_token'])
        with self.assertRaisesRegex(ValueError,'routine_migration_review_required'):
            store.activate_checkpoint(review_token=after['review_token'])
        self.assertFalse(store._has_fence())

    def test_pre_cutover_body_classification_survives_each_provider_restart(self):
        for provider in ('NSW','QLD','VIC','NT','WA'):
            with self.subTest(provider=provider):
                store=self.open(provider,create=True)
                root=hashlib.sha256(b'synthetic legacy body').hexdigest()
                original=store.path/('body-'+root+'.bin')
                original.write_bytes(b'synthetic legacy body')
                store.activate_checkpoint(review_token=store.checkpoint_activation_preview()['review_token'])
                store.authorise_body_retirement(review_token=store.checkpoint_activation_preview()['review_token'])
                store.close()
                store=self.open(provider)
                self.assertIn(root,store.state()['legacy_body_roots'])
                self.assertEqual(original.read_bytes(),b'synthetic legacy body')
                journal_handle=store._open_journal()
                try:self.assertTrue(journal_handle.body_retirement_enabled());self.assertFalse(journal_handle.retirement_enabled())
                finally:journal_handle.close()
                store.close()

    def test_recurring_body_retirement_keeps_pre_cutover_bodies_and_events(self):
        store=self.open('NSW',create=True)
        roots=['a'*64,'b'*64,'c'*64,'d'*64]
        def publish(root,i):
            at=NOW+timedelta(minutes=i)
            request=store.reserve('full',at,timedelta(0))
            store.handoff(request,at);store.response(request,200,at)
            cache=dict(type='OneGovCombined.v1',references=[],catalogues={},
                       evidence={'full':{'body_sha256':root}})
            store._append('finish',at,requests=[request],operation='full',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)
            (store.path/('body-'+root+'.bin')).write_bytes(b'synthetic')
        publish(roots[0],0);publish(roots[1],1)
        store.activate_checkpoint()
        legacy=sorted(store.path.rglob('e-*.json'))
        store.authorise_body_retirement();store.authorise_body_retirement()
        publish(roots[2],2);publish(roots[3],3)
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        self.assertTrue(store.maintain_checkpoint(NOW+timedelta(minutes=4)))
        self.assertTrue(all((store.path/('body-'+root+'.bin')).exists() for root in (roots[0],roots[1],roots[3])))
        self.assertFalse((store.path/('body-'+roots[2]+'.bin')).exists())
        self.assertEqual(sorted(store.path.rglob('e-*.json')),legacy)
        self.assertEqual(len(store.charges()),4)
        # A failed checkpoint head switch must not release pre-cutover bodies.
        publish(roots[2],4);publish(roots[3],5)
        Disk.fail_head=True
        with self.assertRaises(OSError):
            store.maintain_checkpoint(NOW+timedelta(minutes=6))
        Disk.fail_head=False
        self.assertTrue(all((store.path/('body-'+root+'.bin')).exists() for root in roots[:2]))
        store.close();store=self.open('NSW')
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        store.maintain_checkpoint(NOW+timedelta(minutes=6))
        self.assertEqual(len(store.charges()),6)
        self.assertTrue(all((store.path/('body-'+root+'.bin')).exists() for root in roots[:2]))
        (store._journal_path()/journal.BODY_RETIREMENT).write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'routine_v2_body_retirement_authority_invalid'):
            store.maintain_checkpoint(NOW+timedelta(minutes=5))
        self.assertEqual(sorted(store.path.rglob('e-*.json')),legacy)

    def test_broad_marker_with_recurring_authority_keeps_pre_cutover_data(self):
        store=self.open('NSW',create=True)
        roots=['a'*64,'b'*64,'c'*64,'d'*64]
        def publish(root,i):
            at=NOW+timedelta(minutes=i)
            request=store.reserve('full',at,timedelta(0))
            store.handoff(request,at);store.response(request,200,at)
            cache=dict(type='OneGovCombined.v1',references=[],catalogues={},
                       evidence={'full':{'body_sha256':root}})
            store._append('finish',at,requests=[request],operation='full',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)
            (store.path/('body-'+root+'.bin')).write_bytes(b'synthetic')
        publish(roots[0],0);publish(roots[1],1)
        store.activate_checkpoint()
        legacy=sorted(store.path.rglob('e-*.json'))
        store.authorise_body_retirement();store.authorise_retirement()
        publish(roots[2],2);publish(roots[3],3)
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        self.assertTrue(store.maintain_checkpoint(NOW+timedelta(minutes=4)))
        self.assertTrue(all((store.path/('body-'+root+'.bin')).exists() for root in (roots[0],roots[1],roots[3])))
        self.assertFalse((store.path/('body-'+roots[2]+'.bin')).exists())
        self.assertEqual(sorted(store.path.rglob('e-*.json')),legacy)
        self.assertEqual(len(store.charges()),4)
        # A failed checkpoint head switch must not release pre-cutover bodies.
        publish(roots[2],4);publish(roots[3],5)
        Disk.fail_head=True
        with self.assertRaises(OSError):
            store.maintain_checkpoint(NOW+timedelta(minutes=6))
        Disk.fail_head=False
        self.assertTrue(all((store.path/('body-'+root+'.bin')).exists() for root in roots[:2]))
        store.close();store=self.open('NSW')
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        store.maintain_checkpoint(NOW+timedelta(minutes=6))
        self.assertEqual(len(store.charges()),6)
        self.assertTrue(all((store.path/('body-'+root+'.bin')).exists() for root in roots[:2]))
        (store._journal_path()/journal.BODY_RETIREMENT).write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'routine_v2_body_retirement_authority_invalid'):
            store.maintain_checkpoint(NOW+timedelta(minutes=5))
        self.assertEqual(sorted(store.path.rglob('e-*.json')),legacy)

    def test_body_authority_rejects_existing_v2_without_legacy_classification(self):
        store=self.open('NSW',create=True)
        store.activate_checkpoint()
        current=store._open_journal()
        try:
            anchor,projection,tail,_,head=current.load()
            self.assertFalse(tail)
            projection.pop('legacy_body_roots')
            current.checkpoint(anchor,projection,previous=head)
        finally:
            current.close()
        with self.assertRaisesRegex(ValueError,'routine_legacy_body_classification_missing'):
            store.authorise_body_retirement()
        self.assertFalse((store._journal_path()/journal.BODY_RETIREMENT).exists())
        current=store._open_journal()
        try:
            current.io.write_once(journal.BODY_RETIREMENT,encode(current.body_retirement_authority()))
        finally:
            current.close()
        self.assertFalse(store.maintain_checkpoint(NOW))
        self.assertFalse(store.checkpoint_activation_preview()['routine_housekeeping_authorised'])
        self.assertEqual(len(store.charges()),0)

    def test_body_authority_is_not_created_for_pending_work(self):
        store=self.open('NSW',create=True)
        store.activate_checkpoint()
        store.reserve('full',NOW,timedelta(0))
        with self.assertRaisesRegex(ValueError,'routine_migration_review_required'):
            store.authorise_body_retirement()
        self.assertFalse((store._journal_path()/journal.BODY_RETIREMENT).exists())
        self.assertEqual(len(store.charges()),1)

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
        self.assertFalse(store.maintain_checkpoint(NOW))
        self.assertTrue(all((store.path/('body-'+value+'.bin')).exists() for value in names[:2]))
        self.assertTrue((store.path/('body-'+names[-1]+'.bin')).exists())
        self.assertFalse(store.maintain_checkpoint(NOW))
        self.assertTrue(list(store.path.rglob('e-*.json')))
        self.assertEqual(store.retirement_preview()['candidate'],2)
        self.assertEqual(len(store.charges()),3)

    def test_broad_marker_hold_survives_head_failure_and_restart_without_losing_charges(self):
        store=self.open('NSW',create=True)
        digest='d'*64
        cache=dict(type='OneGovCombined.v1',references=[],catalogues={},
                   evidence={'full':{'body_sha256':digest}})
        # Keep a remainder after the current 32-event batch so the failed head
        # switch and idempotent retry exercise more than one retirement pass.
        for i in range(9):
            at=NOW+timedelta(minutes=i)
            request=store.reserve('full',at,timedelta(0))
            store.handoff(request,at)
            store.response(request,200,at)
            store._append('finish',at,requests=[request],operation='full',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache)
        store.activate_checkpoint()
        store.authorise_retirement()
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        prior_events=len(list(store.path.rglob('e-*.json')))
        Disk.fail_head=True
        try:self.assertFalse(store.maintain_checkpoint(NOW+timedelta(minutes=10)))
        finally:Disk.fail_head=False
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),prior_events)
        self.assertEqual(len(store.charges()),9)
        store.close()
        store=self.open('NSW')
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        self.assertFalse(store.maintain_checkpoint(NOW+timedelta(minutes=10)))
        self.assertEqual(len(list(store.path.rglob('e-*.json'))),prior_events)
        self.assertFalse(store.maintain_checkpoint(NOW+timedelta(minutes=10)))
        self.assertEqual(len(store.charges()),9)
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
        store.activate_checkpoint()
        store.authorise_body_retirement(review_token=store.checkpoint_activation_preview()['review_token'])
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
        store._unlink_private_artifact=lambda io,name:(io.path/name).unlink(missing_ok=True)
        store.maintain_checkpoint(NOW,identity_sources=frozenset([previous]))
        self.assertTrue((store.path/('body-'+previous+'.bin')).exists())
        store.maintain_checkpoint(NOW,identity_sources=None)
        self.assertTrue((store.path/('body-'+previous+'.bin')).exists())
        store.maintain_checkpoint(NOW,identity_sources=frozenset())
        self.assertFalse((store.path/('body-'+previous+'.bin')).exists())
        self.assertTrue((store.path/('body-'+current+'.bin')).exists())

    def test_sustained_recurring_retirement_preserves_legacy_and_bounds_new_files(self):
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
        legacy_bodies=set(store.path.glob('body-*.bin'))
        legacy_events=set(store.path.rglob('e-*.json'))
        store.activate_checkpoint()
        store.authorise_body_retirement(review_token=store.checkpoint_activation_preview()['review_token'])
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
            self.assertEqual(set(store.path.glob('body-*.bin')),legacy_bodies|{body})
            self.assertEqual(set(store.path.rglob('e-*.json')),legacy_events)
        self.assertEqual(opens,[48,48,48])
        self.assertEqual(store.state()['events'].tip,192)

    def test_corrupt_v2_head_never_falls_back_to_legacy(self):
        store = self.open('QLD',create=True)
        store.activate_checkpoint()
        (store._journal_path() / journal.HEAD).write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'routine_v2_head_invalid'):
            self.open('QLD')


def test_incomplete_vic_replay_scan_preserves_retryable_receipt(tmp_path,monkeypatch):
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,create=True)
    store.activate_checkpoint();store.authorise_body_retirement()
    replay=tmp_path/'VIC-replay';replay.mkdir()
    (replay/'expired-validation.json').write_text('{}',encoding='utf8')
    for i in range(32):store._append('resume',NOW+timedelta(seconds=i))
    receipt={'retained_price_sha256':'a'*64}
    monkeypatch.setitem(sys.modules,PACKAGE+'.vic_replay',SimpleNamespace(close_expired_validation=lambda *args:receipt))
    monkeypatch.setattr(storage,'replay_may_have_caches',lambda path:None)
    assert store.maintain_checkpoint(NOW+timedelta(minutes=1))
    assert 'closed_vic_validation' not in store.state()
    monkeypatch.setattr(storage,'replay_may_have_caches',lambda path:False)
    for i in range(32,64):store._append('resume',NOW+timedelta(seconds=i))
    assert store.maintain_checkpoint(NOW+timedelta(minutes=2))
    assert store.state()['closed_vic_validation']==receipt


def test_vic_held_body_survives_checkpoint_failure_and_restart(tmp_path):
    """An unproven replay candidate remains intact through a failed head switch."""
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,create=True,auto_fresh=True)
    raw=b'synthetic retained VIC original';root=hashlib.sha256(raw).hexdigest()
    body=store.path/('body-'+root+'.bin');body.write_bytes(raw)
    handle=store._open_journal()
    try:
        anchor,projection,tail,_,head=handle.load()
        state=store._state(tail,base=store._restore_projection(anchor,projection))
        state['retirement']={'queue':[root],'protected':[]}
        handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
    finally:handle.close()
    for i in range(32):store._append('resume',NOW+timedelta(seconds=i))
    Disk.fail_head=True
    try:
        with unittest.TestCase().assertRaises(OSError):store.maintain_checkpoint(NOW+timedelta(minutes=1))
    finally:Disk.fail_head=False
    assert body.read_bytes()==raw
    store.close()
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,auto_fresh=True)
    try:
        assert store.state()['retirement']['queue']==[root]
        assert store.maintain_checkpoint(NOW+timedelta(minutes=2))
        assert store.state()['retirement']['queue']==[root]
        assert body.read_bytes()==raw
    finally:store.close()


def test_vic_fresh_successful_generations_compact_and_retire_after_restart(tmp_path,monkeypatch):
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,create=True,auto_fresh=True)
    old=NOW-timedelta(days=100)
    roots=[f'{n:064x}' for n in range(1,81)]
    def phases(_store,request):
        root=roots[(request-1)//4]
        return {'download_completed':{'envelope':{'body_sha256':root}},'body_persisted':{},
                'validation_completed':{},'publication_completed':{}}
    monkeypatch.setitem(sys.modules,PACKAGE+'.vic_lifecycle',SimpleNamespace(read=phases))
    def retire_receipt(state):
        plan=state['retirement'];queue=plan.get('receipts',[])
        if not queue:return state,False
        return dict(state,retirement=dict(plan,receipts=queue[1:])),True
    for i,root in enumerate(roots):
        at=old+timedelta(minutes=i)
        request=store.reserve('prices',at,timedelta(0))
        store.handoff(request,at);store.response(request,200,at)
        cache={'type':'VIC.Coherent.v1','accepted':[{'body_sha256':root}],'pending':[]}
        diagnostic={'original_retained':True,'retention_verification':'persistent_readback_sha256',
                    'response_envelope':{'body_sha256':root}}
        store._append('finish',at,requests=[request],operation='prices',outcome='success',
                      next_due=at.isoformat(),hold=None,cache=cache,processing_diagnostic=diagnostic)
        if i%7==6:store.maintain_checkpoint(at,identity_sources=frozenset())
    for i in range(32):store._append('resume',old+timedelta(minutes=81,seconds=i))
    assert store.maintain_checkpoint(NOW,identity_sources=frozenset())
    state=store.state();assert state['retirement']['scope']=='vic_fresh_v1'
    assert len(state['cycles'])==72
    store._retire_vic_receipt=retire_receipt
    for _ in range(100):
        state=store.state()
        if len(state['cycles'])==32 and len(state['retirement']['receipts'])==1:break
        assert store.maintain_checkpoint(NOW,identity_sources=frozenset())
    else:raise AssertionError('receipt backlog did not drain')
    store.close()
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,auto_fresh=True)
    removed=[];store._remove_superseded_body=removed.append;store._retire_vic_receipt=retire_receipt
    try:
        Disk.fail_head=True
        try:
            with unittest.TestCase().assertRaises(OSError):
                store.maintain_checkpoint(NOW+timedelta(minutes=1),identity_sources=frozenset())
        finally:Disk.fail_head=False
        assert len(removed)==1 and removed[0] in store.state()['retirement']['queue']
        store.close()
        store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,auto_fresh=True)
        store._remove_superseded_body=removed.append;store._retire_vic_receipt=retire_receipt
        assert store.maintain_checkpoint(NOW+timedelta(minutes=1),identity_sources=frozenset())
        assert len(removed)==2 and removed[0]==removed[1] and removed[0] in roots[:48]
        assert removed[0] not in {d['body_sha256'] for d in store.state()['cache']['accepted']}
        archived=store.state()['archived_usage']['per_operation']['prices']['charged']
        assert archived+len(store.charges())==80
        for i in range(80):
            if not store.maintain_checkpoint(NOW+timedelta(minutes=2+i),identity_sources=frozenset()):break
        assert set(removed)==set(roots[:48])
        assert not set(removed)&set(roots[48:])
        assert len(store.state()['cycles'])==32
    finally:store.close()


def test_vic_late_lifecycle_failure_holds_fresh_retirement(tmp_path,monkeypatch):
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,create=True,auto_fresh=True)
    old=NOW-timedelta(days=100)
    def phases(_store,request):
        root=f'{(request-1)//4+1:064x}'
        result={'download_completed':{'envelope':{'body_sha256':root}},'body_persisted':{},
                'validation_completed':{},'publication_completed':{}}
        if request==1:result['publication_interrupted']={}
        return result
    monkeypatch.setitem(sys.modules,PACKAGE+'.vic_lifecycle',SimpleNamespace(read=phases))
    try:
        for i in range(40):
            at=old+timedelta(minutes=i);root=f'{i+1:064x}'
            request=store.reserve('prices',at,timedelta(0))
            store.handoff(request,at);store.response(request,200,at)
            cache={'type':'VIC.Coherent.v1','accepted':[{'body_sha256':root}],'pending':[]}
            diagnostic={'original_retained':True,'retention_verification':'persistent_readback_sha256',
                        'response_envelope':{'body_sha256':root}}
            store._append('finish',at,requests=[request],operation='prices',outcome='success',
                          next_due=at.isoformat(),hold=None,cache=cache,processing_diagnostic=diagnostic)
            if i%7==6:store.maintain_checkpoint(at,identity_sources=frozenset())
        for i in range(32):store._append('resume',old+timedelta(minutes=41,seconds=i))
        assert store.maintain_checkpoint(NOW,identity_sources=frozenset())
        assert store.state()['retirement']['uncertain'] is True
        removed=[];store._remove_superseded_body=removed.append
        assert not store.maintain_checkpoint(NOW+timedelta(minutes=1),identity_sources=frozenset())
        assert removed==[]
    finally:store.close()


def test_vic_invalid_receipt_holds_retirement_without_blocking_checkpoint(tmp_path,monkeypatch):
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,create=True,auto_fresh=True)
    handle=store._open_journal()
    try:
        anchor,projection,tail,_,head=handle.load()
        state=store._state(tail,base=store._restore_projection(anchor,projection))
        state['retirement']=dict(state['retirement'],receipts=[1],queue=['a'*64])
        handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
    finally:handle.close()
    for i in range(32):store._append('resume',NOW+timedelta(seconds=i))
    monkeypatch.setattr(store,'_retire_vic_receipt',lambda state:(_ for _ in ()).throw(ValueError('corrupt phase')))
    removed=[];store._remove_superseded_body=removed.append
    assert store.maintain_checkpoint(NOW+timedelta(minutes=1),identity_sources=frozenset())
    assert store.state()['retirement']['uncertain'] is True
    assert store.state()['retirement']['receipts']==[1] and removed==[]
    store.close()
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,auto_fresh=True)
    try:
        assert store.state()['retirement']['uncertain'] is True
        assert store.state()['retirement']['queue']==['a'*64]
    finally:store.close()


def test_vic_missing_receipt_directory_is_classified_for_safe_hold(tmp_path,monkeypatch):
    store=object.__new__(storage.Store)
    store.path=tmp_path/'VIC';store._vic_flat_lifecycle=True
    state={'retirement':{'scope':'vic_fresh_v1','queue':[],'protected':[],
                         'uncertain':False,'receipts':[1]}}
    monkeypatch.setattr(storage,'os',SimpleNamespace(name='posix'))
    monkeypatch.setitem(sys.modules,PACKAGE+'.vic_lifecycle',SimpleNamespace())
    with unittest.TestCase().assertRaisesRegex(ValueError,'vic_receipt_directory_unavailable'):
        store._retire_vic_receipt(state)
    assert state['retirement']['receipts']==[1]


def test_vic_invalid_body_holds_retirement_without_blocking_checkpoint(tmp_path,monkeypatch):
    store=storage.Store(tmp_path/'VIC','VIC','account','connection',1000,create=True,auto_fresh=True)
    handle=store._open_journal()
    try:
        anchor,projection,tail,_,head=handle.load()
        state=store._state(tail,base=store._restore_projection(anchor,projection))
        state['retirement']=dict(state['retirement'],queue=['a'*64])
        handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
    finally:handle.close()
    for i in range(32):store._append('resume',NOW+timedelta(seconds=i))
    monkeypatch.setattr(store,'_retire_bodies',lambda *args,**kwargs:(_ for _ in ()).throw(RecursionError('corrupt body')))
    assert store.maintain_checkpoint(NOW+timedelta(minutes=1),identity_sources=frozenset())
    assert store.state()['retirement']['uncertain'] is True
    assert store.state()['retirement']['queue']==['a'*64]
    store.close()


def test_sustained_large_queue_allows_async_loop_progress(tmp_path):
    import asyncio,os,time,tracemalloc
    store=storage.Store(tmp_path/'NSW','NSW','account','connection',1000,create=True)
    store.activate_checkpoint();store.authorise_body_retirement()
    eligible=8*storage.RETIRE_BATCH_LIMIT
    roots=[f'{i:064x}' for i in range(14000+eligible)]
    handle=store._open_journal()
    try:
        anchor,projection,tail,_,head=handle.load()
        state=store._state(tail,base=store._restore_projection(anchor,projection))
        state['legacy_body_roots']=roots[eligible:]
        state['retirement']={'queue':roots.copy(),'protected':[],'identity':[]}
        handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
    finally:handle.close()
    removed=[];store._remove_superseded_body=removed.append
    durations=[];lags=[]
    def work():
        for _ in range(8):
            start=time.perf_counter();assert store.maintain_checkpoint(NOW)
            durations.append((time.perf_counter()-start)*1000)
    async def observe():
        task=asyncio.create_task(asyncio.to_thread(work))
        while not task.done():
            start=time.perf_counter();await asyncio.sleep(.01)
            lags.append(max(0,(time.perf_counter()-start-.01)*1000))
        await task
    tracing=os.environ.get('FPA_MEASURE_MEMORY')=='1'
    if tracing:tracemalloc.start()
    try:
        asyncio.run(observe())
        peak=tracemalloc.get_traced_memory()[1] if tracing else None
    finally:
        if tracing:tracemalloc.stop()
    assert removed==roots[:eligible] and store.state()['legacy_body_roots']==roots[eligible:]
    assert lags
    print(f'synthetic 8 passes: removed={len(removed)}, protected=14000, '
          f'max_pass_ms={max(durations):.1f}, max_loop_delay_ms={max(lags):.1f}, ticks={len(lags)}, '
          f'peak_traced_python_bytes={peak}')


def test_disposable_batch_comparison_includes_queue_io_and_file_unlinks(tmp_path,monkeypatch):
    import asyncio,statistics,time
    for batch in (8,16,32,64):
        parent=tmp_path/f'batch-{batch}';parent.mkdir()
        store=storage.Store(parent/'NSW','NSW','account','connection',1000,create=True)
        store.activate_checkpoint();store.authorise_body_retirement()
        roots=[f'{i:064x}' for i in range(14192)]
        for root in roots[:192]:(store.path/('body-'+root+'.bin')).write_bytes(b'x'*1024)
        handle=store._open_journal()
        try:
            anchor,projection,tail,_,head=handle.load()
            state=store._state(tail,base=store._restore_projection(anchor,projection))
            state['legacy_body_roots']=roots[192:]
            state['retirement']={'queue':roots.copy(),'protected':[],'identity':[]}
            handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
        finally:handle.close()
        removed=[]
        def unlink(root):
            (store.path/('body-'+root+'.bin')).unlink();removed.append(root)
        store._remove_superseded_body=unlink
        monkeypatch.setattr(storage,'RETIRE_BATCH_LIMIT',batch)
        durations=[];lags=[]
        def work():
            for _ in range(3):
                start=time.perf_counter();assert store.maintain_checkpoint(NOW)
                durations.append((time.perf_counter()-start)*1000)
        async def observe():
            task=asyncio.create_task(asyncio.to_thread(work))
            while not task.done():
                start=time.perf_counter();await asyncio.sleep(.01)
                lags.append(max(0,(time.perf_counter()-start-.01)*1000))
            await task
        asyncio.run(observe())
        assert len(removed)==3*batch and removed==roots[:3*batch]
        assert store.state()['legacy_body_roots']==roots[192:]
        assert all(not (store.path/('body-'+root+'.bin')).exists() for root in removed)
        print(f'batch={batch}, passes=3, unlinked={len(removed)}, '
              f'median_pass_ms={statistics.median(durations):.1f}, max_pass_ms={max(durations):.1f}, '
              f'max_loop_delay_ms={max(lags):.1f}')


def test_large_queue_whole_pass_resource_observation(tmp_path):
    import asyncio,time,tracemalloc
    store=storage.Store(tmp_path/'NSW','NSW','account','connection',1000,create=True)
    store.activate_checkpoint();store.authorise_body_retirement()
    roots=[f'{i:064x}' for i in range(100032)]
    handle=store._open_journal()
    try:
        anchor,projection,tail,_,head=handle.load()
        state=store._state(tail,base=store._restore_projection(anchor,projection))
        state['legacy_body_roots']=roots[32:]
        state['retirement']={'queue':roots.copy(),'protected':[],'identity':[]}
        handle.checkpoint(anchor,store._checkpoint_projection(state),previous=head)
    finally:handle.close()
    removed=[];store._remove_superseded_body=removed.append
    lags=[]
    async def observe():
        started=time.perf_counter()
        task=asyncio.create_task(asyncio.to_thread(store.maintain_checkpoint,NOW))
        while not task.done():
            probe=time.perf_counter();await asyncio.sleep(.01)
            lags.append(max(0,(time.perf_counter()-probe-.01)*1000))
        assert await task
        return (time.perf_counter()-started)*1000
    tracemalloc.start()
    try:
        elapsed=asyncio.run(observe());peak=tracemalloc.get_traced_memory()[1]
    finally:tracemalloc.stop()
    assert removed==roots[:32]
    assert store.state()['legacy_body_roots']==roots[32:]
    print(f'synthetic 100000 protected roots: pass_ms={elapsed:.1f}, '
          f'max_loop_delay_ms={max(lags):.1f}, peak_traced_python_bytes={peak}')


if __name__ == '__main__':
    unittest.main()
