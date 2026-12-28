"""Offline contract checks. No HA dependency or provider access."""
import ast
from datetime import datetime, timedelta, timezone
from contextlib import nullcontext
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

source = Path(__file__).resolve().parents[2] / 'custom_components/fuel_prices_atlas/routine_sequence.py'
spec = importlib.util.spec_from_file_location('ed32_sequence', source)
sequence = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sequence
spec.loader.exec_module(sequence)


def wire(previous, payload):
    payload = {'at':'2026-12-12T00:00:00+00:00', **payload}
    return json.dumps({'schema': 'fpa.routine.event.v1', 'previous': previous,
                       'payload': payload}, sort_keys=True).encode()


class SequenceTests(unittest.TestCase):
    def test_sparse_addresses_keep_legacy_request_ids(self):
        reserve = {'kind': 'reserve'}
        other = {'kind': 'finish', 'requests': [471]}
        state = {'events': sequence.EventView(900, ((471, reserve), (900, other)))}
        self.assertEqual(sequence.sequence_tip(state), 900)
        self.assertEqual(list(sequence.numbered_events(state)), [(471, reserve), (900, other)])
        self.assertEqual(list(sequence.reversed_events(state)), [(900, other), (471, reserve)])
        self.assertIs(sequence.event_at(state, 471), reserve)
        with self.assertRaisesRegex(ValueError, 'evidence_missing'):
            sequence.event_at(state, 1)

    def test_storage_reducer_carries_precheckpoint_reservation(self):
        store_file = source.with_name('routine_storage.py')
        tree = ast.parse(store_file.read_text(encoding='utf8'))
        store = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Store')
        method = next(node for node in store.body if isinstance(node, ast.FunctionDef) and node.name == '_state')
        symbols = dict(EventView=sequence.EventView, numbered_events=sequence.numbered_events,
                       sequence_tip=sequence.sequence_tip, StorageError=ValueError, datetime=datetime,
                       utc=lambda value:value.astimezone(timezone.utc), POLICIES={'NT':{'operations':['prices']}})
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(store_file), 'exec'), symbols)
        reduce = symbols['_state']
        provider = SimpleNamespace(provider='NT')
        at = '2026-12-12T00:00:00+00:00'
        events = [dict(kind='resume', at=at)] * 500
        events.append(dict(kind='reserve', at=at, operation='prices'))
        baseline = reduce(provider, events)
        reservation = events[-1]
        baseline['events'] = sequence.EventView(501, ((501,reservation),))
        tail = [dict(kind='handoff', at=at, request=501),
                dict(kind='response', at=at, request=501, status=200),
                dict(kind='finish', at=at, requests=[501], hold=None, outcome='success',
                     operation='prices', next_due=at, cache=None)]
        bounded = reduce(provider, sequence.EventView(504, tuple(enumerate(tail,502))), base=baseline)
        legacy = reduce(provider, events + tail)
        self.assertEqual({k:v for k,v in bounded.items() if k != 'events'},
                         {k:v for k,v in legacy.items() if k != 'events'})
        self.assertEqual(sequence.sequence_tip(bounded), 504)
        self.assertEqual(set(baseline['pending']), {501})
        self.assertIs(sequence.event_at(bounded, 501), reservation)
        usage_path = source.with_name('api_usage.py')
        usage_tree = ast.parse(usage_path.read_text(encoding='utf8'))
        imports = [node for node in usage_tree.body if isinstance(node, (ast.Import,ast.ImportFrom))
                   and not getattr(node,'level',0)]
        functions = [node for node in usage_tree.body if isinstance(node,ast.FunctionDef)
                     and node.name in ('utc','summarize','price_publication','routine_projection')]
        constants = [node for node in usage_tree.body if isinstance(node,ast.Assign)
                     and any(isinstance(target,ast.Name) and target.id=='RETENTION_DAYS' for target in node.targets)]
        usage = {'numbered_events':sequence.numbered_events}
        exec(compile(ast.Module(body=imports+constants+functions,type_ignores=[]),str(usage_path),'exec'),usage)
        now = datetime.fromisoformat(at)
        charges = [('prices',now)]
        project = usage['routine_projection']
        self.assertEqual(project(bounded,charges,now=now,zone='Australia/Sydney',operations=('prices',)),
                         project(legacy,charges,now=now,zone='Australia/Sydney',operations=('prices',)))

        aged = now + timedelta(days=150)
        previous = project(legacy,charges,now=now,zone='UTC',operations=('prices',))
        summary = {k:previous[k] for k in ('per_operation','transport_handoffs_recorded',
                                          'recorded_outcomes','processing_outcomes')}
        summary['through']=at
        compact = dict(events=sequence.EventView(504,()), cycles=[], handoffs=set(), archived_usage=summary)
        self.assertEqual(project(compact,[],now=aged,zone='Australia/Sydney',operations=('prices',)),
                         project(legacy,charges,now=aged,zone='Australia/Sydney',operations=('prices',)))
        with self.assertRaisesRegex(ValueError,'overlaps_reporting_window'):
            project(compact,[],now=now,zone='UTC',operations=('prices',))

    def test_preview_keeps_live_and_held_nsw_evidence(self):
        spec = importlib.util.spec_from_file_location('retirement', source.with_name('routine_retirement.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        first, last, held = 'a'*64, 'b'*64, 'c'*64
        def cache(raw):
            return dict(type='OneGovCombined.v1', references=[], catalogues={},
                        evidence={'full':{'body_sha256':raw}})
        state = dict(cache=cache(last), hold=None, pending={}, cycles=[
            dict(cache=cache(first), outcome='success', hold=None),
            dict(cache=cache(held), outcome='failed', hold='review'),
            dict(cache=cache(last), outcome='success', hold=None)])
        self.assertEqual(module.retirement_preview('NSW', state), {'current':1,'candidate':1,'held':1})
        state['pending'] = {45:{}}
        self.assertEqual(module.retirement_preview('NSW', state), {'current':1,'candidate':0,'held':2})

    def test_legacy_addresses(self):
        state = {'events': [{'kind': 'reserve'}, {'kind': 'finish'}]}
        self.assertEqual(sequence.sequence_tip(state), 2)
        self.assertEqual(list(sequence.reversed_events(state)), list(reversed(list(sequence.numbered_events(state)))))
        self.assertIs(sequence.event_at(state, 2), state['events'][1])

    def test_migration_shadow_accepts_exact_retry_only(self):
        store_file = source.with_name('routine_storage.py')
        tree = ast.parse(store_file.read_text(encoding='utf8'))
        store = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'Store')
        method = next(node for node in store.body if isinstance(node, ast.FunctionDef)
                      and node.name == 'prepare_migration_checkpoint')
        symbols = dict(vars(sequence), StorageError=ValueError,
                       encode=lambda value: json.dumps(value,sort_keys=True).encode(), decode=json.loads)
        exec(compile(ast.Module(body=[method],type_ignores=[]),str(store_file),'exec'),symbols)
        stage=symbols[method.name]
        with TemporaryDirectory() as directory:
            root=Path(directory)
            source_dir=root/'legacy'
            target_dir=root/'shadow'
            source_dir.mkdir()
            target_dir.mkdir()
            (source_dir/'origin.json').write_bytes(b'legacy fixture')
            new=SimpleNamespace(path=target_dir,locked=nullcontext,
                                names=lambda:[p.name for p in target_dir.iterdir()],
                                write_once=lambda name,raw:(target_dir/name).write_bytes(raw),
                                read=lambda name:(target_dir/name).read_bytes())
            legacy=SimpleNamespace(path=source_dir,io=SimpleNamespace(locked=nullcontext),
                                   origin={'connection':'test'}, scan=lambda:([],None), _state=lambda _:None)
            self.assertEqual(stage(legacy,new), sequence.CheckpointAnchor(0,None))
            saved=(target_dir/'routine-shadow-v2.json').read_bytes()
            self.assertEqual(stage(legacy,new), sequence.CheckpointAnchor(0,None))
            legacy.scan=lambda:([{'kind':'resume'}],'a'*64)
            with self.assertRaisesRegex(ValueError,'shadow_conflict'):
                stage(legacy,new)
            self.assertEqual((target_dir/'routine-shadow-v2.json').read_bytes(),saved)
            self.assertEqual((source_dir/'origin.json').read_bytes(),b'legacy fixture')
            with self.assertRaisesRegex(ValueError,'destination_conflict'):
                stage(legacy,SimpleNamespace(path=source_dir))

    def test_checkpoint_rejects_other_origin_and_tampering(self):
        def encode(value):
            return json.dumps(value,sort_keys=True,separators=(',', ':')).encode()

        origin = {'connection':'synthetic', 'ceiling':10}
        anchor = sequence.CheckpointAnchor(79,'a'*64)
        projection = {'pending':{'78':{'operation':'prices'}}}
        raw = sequence.checkpoint_bytes(origin,anchor,projection,encode=encode)
        self.assertEqual(sequence.checkpoint_bytes(origin,anchor,projection,encode=encode,canonical=True),raw)
        self.assertEqual(sequence.read_checkpoint(raw,origin,encode=encode,decode=json.loads),
                         (anchor,projection))
        with self.assertRaisesRegex(ValueError,'checkpoint_integrity'):
            sequence.read_checkpoint(raw,{**origin,'ceiling':11},encode=encode,decode=json.loads)
        with self.assertRaisesRegex(ValueError,'checkpoint_integrity'):
            sequence.read_checkpoint(raw.replace(b'prices',b'reference'),origin,
                                     encode=encode,decode=json.loads)

    def test_canonical_checkpoint_encoding_matches_existing_bytes(self):
        def encode(value):
            return json.dumps(value,sort_keys=True,separators=(',', ':'),allow_nan=False).encode()
        origin={'name':'Synthetic café','nested':{'b':2,'a':1}}
        anchor=sequence.CheckpointAnchor(4,'b'*64)
        for projection in ({},{'unicode':'é 🚗','flags':[True,None,False]},
                           {'items':[{'n':n,'price':n/10} for n in range(100)]}):
            expected=sequence.checkpoint_bytes(origin,anchor,projection,encode=encode)
            actual=sequence.checkpoint_bytes(origin,anchor,projection,encode=encode,canonical=True)
            self.assertEqual(actual,expected)
            self.assertEqual(sequence.read_checkpoint(actual,origin,encode=encode,decode=json.loads),(anchor,projection))

    def test_tail_continuity_and_terminal_anchor(self):
        base = SimpleNamespace(tip=471, digest='a'*64)
        first = wire(base.digest, {'kind': 'handoff', 'request': 471})
        first_hash = hashlib.sha256(first).hexdigest()
        second = wire(first_hash, {'kind': 'response', 'request': 471})
        second_hash = hashlib.sha256(second).hexdigest()
        entries = [(472, first), (473, second)]
        def replay(rows, limit=2):
            return sequence.replay_tail(base, rows, decode=json.loads, limit=limit,
                                        expected_tip=473, expected_digest=second_hash)
        events, digest = replay(entries)
        self.assertEqual(events.tip, 473)
        self.assertEqual(events.at(473)['request'], 471)
        self.assertEqual(digest, second_hash)
        for rows, limit, error in (
            (entries[:1], 2, 'tail_incomplete'),
            (entries[::-1], 2, 'chain_gap'),
            (entries, 1, 'tail_limit'),
            ([(472, wire(base.digest, {'at':'2026-12-12T00:00:00'}))], 2, 'clock_conflict'),
            ([(472, wire('b'*64, {})), entries[1]], 2, 'chain_integrity'),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                replay(rows, limit)


if __name__ == '__main__':
    unittest.main()
