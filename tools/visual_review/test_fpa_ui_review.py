from copy import deepcopy
from contextlib import contextmanager
from pathlib import Path
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener
from zipfile import ZipFile

import fpa_ui_review as review


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.path = Path(self.root.name)
        self.history = self.path / 'decisions.json'
        self.item = dict(id='phone.find', device='phone', title='Find fuel',
                         fingerprint='stable', requirements=['FPA-UX-03'],
                         captures={'before': {'issues': []}, 'after': {'issues': []}})
        self.manifest = dict(revision='V1', engine='webkit', items={self.item['id']: self.item},
                             before={'version': 'baseline'}, after={'version': 'candidate'})
        self.payload = dict(id=self.item['id'], fingerprint='stable', decision='Approved',
                            comment='', previous_event=None)

    def test_approval_carries_only_matching_capture(self):
        first = review.save_decision(self.manifest, self.history, self.payload)
        self.assertEqual(review.applicable(self.item, review.read_history(self.history), 'V2'), first)
        revised = {**self.item, 'fingerprint': 'new-capture'}
        self.assertIsNone(review.applicable(revised, review.read_history(self.history), 'V2'))
        self.assertEqual(len(review.read_history(self.history)), 1)

    def test_change_requires_comment_and_stale_writes_fail(self):
        with self.assertRaisesRegex(ValueError, 'correction'):
            review.save_decision(self.manifest, self.history, {**self.payload, 'decision': 'Changes required'})
        first = review.save_decision(self.manifest, self.history, self.payload)
        with self.assertRaisesRegex(ValueError, 'another tab'):
            review.save_decision(self.manifest, self.history, self.payload)
        review.save_decision(self.manifest, self.history, {**self.payload, 'decision': 'Changes required',
            'comment': 'Move Help beside the heading', 'previous_event': first['event']})
        report = review.feedback_report(self.manifest, review.read_history(self.history))
        self.assertIn('FPA-UX-03', report)
        self.assertIn('Move Help beside the heading', report)
        self.assertEqual(len(review.read_history(self.history)), 2)

    def test_technical_failure_blocks_approval_and_records_defer(self):
        self.item['captures']['after']['issues'].append('Overflow')
        with self.assertRaisesRegex(ValueError, 'verification failure'):
            review.save_decision(self.manifest, self.history, self.payload)
        review.save_decision(self.manifest, self.history, {**self.payload, 'decision': 'Deferred'})
        report = review.feedback_report(self.manifest, review.read_history(self.history))
        self.assertIn('Overflow', report)
        self.assertIn('## Deferred', report)

    def test_failed_replace_preserves_history(self):
        review.save_decision(self.manifest, self.history, self.payload)
        before = self.history.read_bytes()
        with patch.object(Path, 'replace', side_effect=OSError('injected')):
            with self.assertRaises(OSError):
                review.atomic_json(self.history, [])
        self.assertEqual(self.history.read_bytes(), before)
        self.assertFalse(list(self.path.glob('.pending-*')))

    def test_zip_checksum_and_component_only_boundary(self):
        package = self.path / 'fpa.zip'
        with ZipFile(package, 'w') as archive:
            archive.writestr('custom_components/fuel_prices_atlas/manifest.json', '{"version":"test"}')
        signature = package.with_suffix('.zip.sha256')
        signature.write_text('bad  fpa.zip')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            review.component(package, self.path / 'component')
        signature.write_text(review.digest(package.read_bytes()) + '  fpa.zip')
        root = review.component(package, self.path / 'component')
        self.assertEqual(review.load(root / 'manifest.json')['version'], 'test')
        signature.unlink()
        with ZipFile(package, 'a') as archive:
            archive.writestr('custom_components/fuel_prices_atlas/../../escape', 'bad')
        with self.assertRaisesRegex(ValueError, 'outside'):
            review.component(package, self.path / 'component')

    def test_capture_rejects_failed_timed_out_and_missing_renderer_output(self):
        assets = self.path / 'assets'
        assets.mkdir()
        (assets / 'manifest.json').write_text('{"version":"test"}')
        source = self.path / 'source.zip'
        source.write_bytes(b'synthetic')
        cases = [
            (subprocess.CompletedProcess([], 9), 'Renderer exited 9'),
            (subprocess.TimeoutExpired('synthetic', 600), 'Renderer timed out'),
            (subprocess.CompletedProcess([], 0), 'no capture summary'),
        ]
        with patch.object(review, 'component', return_value=assets):
            for index, (outcome, message) in enumerate(cases):
                with self.subTest(message=message):
                    with patch.object(review.subprocess, 'run', side_effect=outcome if isinstance(outcome, Exception) else None,
                                      return_value=None if isinstance(outcome, Exception) else outcome):
                        with self.assertRaisesRegex(ValueError, message):
                            review.capture('node', source, self.path / ('attempt-' + str(index)), 'webkit', None)
                    self.assertTrue((self.path / ('attempt-' + str(index)) / 'renderer.log').exists())

    def test_capture_rejects_renderer_summary_with_errors_or_missing_screens(self):
        assets = self.path / 'assets'
        assets.mkdir()
        (assets / 'manifest.json').write_text('{"version":"test"}')
        source = self.path / 'source.zip'
        source.write_bytes(b'synthetic')
        def renderer(command, **kwargs):
            destination = Path(command[2])
            (destination / 'captures.json').write_text(json.dumps({
                'version': 'test', 'engine': 'webkit', 'items': {}, 'errors': ['fixture failed']}))
            return subprocess.CompletedProcess(command, 0)
        with patch.object(review, 'component', return_value=assets), patch.object(review.subprocess, 'run', side_effect=renderer):
            with self.assertRaisesRegex(ValueError, 'incomplete or failing'):
                review.capture('node', source, self.path / 'attempt', 'webkit', None)

    def test_capture_uses_current_python_and_checks_each_output(self):
        assets = self.path / 'assets'
        assets.mkdir()
        (assets / 'manifest.json').write_text('{"version":"test"}')
        source = self.path / 'source.zip'
        source.write_bytes(b'synthetic')
        def renderer(command, **kwargs):
            self.assertEqual(kwargs['env']['FPA_PYTHON'], sys.executable)
            destination = Path(command[2])
            image = destination / 'synthetic.png'
            image.write_bytes(b'synthetic image')
            items = {f'{device}.{screen}': {'path': image.name, 'sha256': review.digest(image.read_bytes())}
                     for device in review.DEVICES for screen, *_ in review.SCREENS}
            (destination / 'captures.json').write_text(json.dumps({
                'version': 'test', 'engine': 'webkit', 'items': items, 'errors': []}))
            return subprocess.CompletedProcess(command, 0)
        with patch.dict(review.os.environ, {'FPA_PYTHON': ''}), patch.object(review, 'component', return_value=assets), patch.object(review.subprocess, 'run', side_effect=renderer):
            result = review.capture('node', source, self.path / 'attempt', 'webkit', None)
        self.assertEqual(len(result['items']), len(review.DEVICES) * len(review.SCREENS))

    def test_capture_does_not_accept_summary_after_renderer_failure(self):
        assets = self.path / 'assets'
        assets.mkdir()
        (assets / 'manifest.json').write_text('{"version":"test"}')
        source = self.path / 'source.zip'
        source.write_bytes(b'synthetic')
        def renderer(command, **kwargs):
            (Path(command[2]) / 'captures.json').write_text('{"errors": []}')
            return subprocess.CompletedProcess(command, 3)
        with patch.object(review, 'component', return_value=assets), patch.object(review.subprocess, 'run', side_effect=renderer):
            with self.assertRaisesRegex(ValueError, 'Renderer exited 3'):
                review.capture('node', source, self.path / 'attempt', 'webkit', None)

    def test_latest_uses_capture_timestamp_and_skips_incomplete_revisions(self):
        runs = self.path / 'runs'
        for revision, captured in [('New-name', '2027-02-01T00:00:00Z'),
                                   ('Z-old', '2027-01-01T00:00:00Z')]:
            run = runs / revision
            run.mkdir(parents=True)
            review.atomic_json(run / 'review-manifest.json',
                               {**self.manifest, 'revision': revision,
                                'after': {'captured_at': captured}})
        (runs / 'Z-incomplete').mkdir()
        malformed = runs / 'Z-malformed'
        malformed.mkdir()
        review.atomic_json(malformed / 'review-manifest.json', [])
        self.assertEqual(review.review_revisions(runs), ['New-name', 'Z-old'])

    def test_metadata_escapes_script_terminators(self):
        source = deepcopy(self.manifest)
        source['after']['version'] = '</script>'
        page = review.render(source, 'test-token').decode()
        self.assertEqual(page.count('</script>'), 1)
        self.assertIn(r'\u003c/script>', page)

    def make_run(self, revision='Dev69', version='0.2.0b3.dev69+ownerfinal1'):
        run = self.path / 'runs' / revision
        run.mkdir(parents=True)
        manifest = deepcopy(self.manifest)
        manifest.update(revision=revision, after={'version': version})
        capture = manifest['items']['phone.find']['captures']['after']
        capture.update(path='after.png', sha256=review.digest(b'fixture'))
        (run / capture['path']).write_bytes(b'fixture')
        review.atomic_json(run / review.MANIFEST, manifest)
        return run, manifest

    def test_wrong_build_and_missing_revision_are_rejected(self):
        self.make_run(version='0.2.0b3.dev68+owner1')
        with self.assertRaisesRegex(ValueError, 'captured build version'):
            review.review_run(self.path / 'runs', 'Dev69')
        with self.assertRaisesRegex(ValueError, 'unavailable'):
            review.review_run(self.path / 'runs', 'Dev70')

    def test_missing_worktree_and_wrong_git_commit_are_rejected(self):
        expected = {'source_path': str(self.path / 'accepted'), 'commit': 'expected'}
        with self.assertRaises(FileNotFoundError):
            review.verify_source(expected)
        accepted = Path(expected['source_path'])
        accepted.mkdir()
        with patch.object(review, 'git', side_effect=[str(accepted), 'another-commit']):
            with self.assertRaisesRegex(ValueError, 'commit mismatch'):
                review.verify_source(expected)

    def test_altered_component_bytes_or_package_are_rejected(self):
        manifest_path = f'{review.COMPONENT}/manifest.json'
        script_path = f'{review.COMPONENT}/atlas_ui.js'
        version = '0.2.0b3.dev69+ownerfinal1'
        manifest = json.dumps({'version': version})
        package = self.path / 'accepted.zip'
        with ZipFile(package, 'w') as archive:
            archive.writestr(manifest_path, manifest)
            archive.writestr(script_path, 'verified')
        component = self.path / review.COMPONENT
        component.mkdir(parents=True)
        (self.path / manifest_path).write_text(manifest)
        script = self.path / script_path
        script.write_text('verified')
        expected = dict(source_path=str(self.path), commit='commit', version=version,
                        package_path=str(package), package_sha256=review.digest(package.read_bytes()))
        responses = [str(self.path), 'commit', manifest_path+'\n'+script_path, '']
        with patch.object(review, 'git', side_effect=responses):
            self.assertEqual(review.verify_source(expected)[script_path], review.digest(b'verified'))
        script.write_text('changed')
        with patch.object(review, 'git', side_effect=responses):
            with self.assertRaisesRegex(ValueError, 'file differs'):
                review.verify_source(expected)
        with patch.object(review, 'git', side_effect=responses):
            with self.assertRaisesRegex(ValueError, 'package checksum'):
                review.verify_source({**expected, 'package_sha256': 'other'})

    def test_failed_activation_preserves_preceding_default(self):
        run, manifest = self.make_run()
        version = manifest['after']['version']
        manifest['after'].update(source_sha256='accepted', errors=[], assets={'atlas_ui.js': 'old'})
        review.atomic_json(run / review.MANIFEST, manifest)
        marker = self.path / review.DEFAULT_REVIEW
        marker.write_bytes(b'previous decision')
        with patch.object(review, 'verify_source', return_value={f'{review.COMPONENT}/atlas_ui.js': 'new'}):
            with self.assertRaisesRegex(ValueError, 'Captured asset differs'):
                review.activate(self.path, 'Dev69', {'version': version, 'package_sha256': 'accepted'})
        self.assertEqual(marker.read_bytes(), b'previous decision')

    @contextmanager
    def listener(self, *options):
        # A Windows venv launcher can spawn a second process. This reviewer
        # needs only the standard library, so launch the actual interpreter.
        args = [sys._base_executable, '-X', 'utf8', '-B', review.__file__, '--workspace', str(self.path), *options]
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8') as process:
            try:
                line = process.stdout.readline().strip()
                self.assertIn('http://127.0.0.1:', line)
                yield line.split('http://', 1)[1], process.pid
            finally:
                process.terminate()
                process.wait(timeout=5)

    def test_exports_name_selected_revision_and_never_replace_history(self):
        self.make_run('Dev73', '0.2.0b3.dev73+consolidated1')
        self.make_run('Dev74', '0.2.0b3.dev74')
        original = b'[]\n'
        self.history.write_bytes(original)
        help_history = self.path / 'help-decisions.json'
        help_history.write_bytes(original)
        opener = build_opener(ProxyHandler({}))
        with self.listener('--browse', '--port', '0') as (address, _):
            base = 'http://' + address
            names = []
            for revision in ('Dev73', 'Dev74', 'Dev73'):
                for endpoint, extension in (('/feedback.md', '.md'),
                                            ('/history.json', '.json'),
                                            ('/help-feedback.json', '.json')):
                    with opener.open(base + endpoint + '?revision=' + revision) as response:
                        disposition = response.headers.get('Content-Disposition', '')
                        self.assertIn('attachment; filename="FPA_UI_Review_' + revision + '_', disposition)
                        self.assertTrue(disposition.endswith(extension + '"'))
                        names.append(disposition)
            self.assertEqual(len(names), len(set(names)))
        self.assertEqual(self.history.read_bytes(), original)
        self.assertEqual(help_history.read_bytes(), original)

    def test_export_names_remain_unique_with_frozen_clock_and_reject_paths(self):
        with patch.object(review, 'now', return_value='2026-11-30T10:00:00+00:00'):
            names = [review.write_export(self.path, {'revision': 'Dev73'}, b'historical schema', '.md', offset=-660) for _ in range(20)]
        self.assertEqual(names[0], 'FPA_UI_Review_Dev73_2026-11-30_21-00-00.md')
        self.assertEqual(names[1], 'FPA_UI_Review_Dev73_2026-11-30_21-00-00_02.md')
        self.assertEqual((self.path / 'exports' / names[0]).read_bytes(), b'historical schema')
        self.assertEqual(len(names), len(set(names)))
        with self.assertRaises(ValueError):
            review.export_filename({'revision': '../Dev74\r\nInjected'}, '.md')

    def test_browse_default_follows_verified_delivery_not_unverified_newer_capture(self):
        import queue
        import threading
        for number in (73, 74, 75):
            self.make_run('Dev' + str(number), '0.2.0b3.dev' + str(number))
        opener = build_opener(ProxyHandler({}))
        original_server = review.ReviewServer
        for number in (73, 74):
            revision = 'Dev' + str(number)
            run = self.path / 'runs' / revision
            proof = dict(revision=revision, version='0.2.0b3.dev' + str(number),
                         manifest_sha256=review.digest((run / review.MANIFEST).read_bytes()),
                         commit='fixture', source_path='fixture', package_sha256='fixture',
                         verified_at='fixture', files=1)
            ready = queue.Queue()
            class Server(original_server):
                def serve_forever(self):
                    ready.put(self)
                    return super().serve_forever()
            with patch.object(review, 'ReviewServer', Server):
                thread = threading.Thread(target=review.serve,
                                          args=(run, self.history, 0, False, True, proof), daemon=True)
                thread.start()
                server = ready.get(timeout=5)
                base = 'http://127.0.0.1:' + str(server.server_port)
                try:
                    with opener.open(base + '/review-status.json') as response:
                        self.assertEqual(json.load(response)['revision'], revision)
                    with opener.open(base + '/review-status.json?revision=Dev73') as response:
                        self.assertEqual(json.load(response)['revision'], 'Dev73')
                finally:
                    server.shutdown()
                    thread.join(timeout=5)
                self.assertFalse(thread.is_alive())

    def test_http_rejects_stale_assets_and_wrong_revision(self):
        run, manifest = self.make_run()
        expected = manifest['items']['phone.find']['captures']['after']['sha256']
        opener = build_opener(ProxyHandler({}))
        with self.listener('--revision', 'Dev69') as (address, pid):
            base = f'http://{address}'
            with opener.open(base + '/review-status.json?revision=Dev69', timeout=5) as response:
                status = json.load(response)
                self.assertEqual((status['revision'], status['pid'], status['port']),
                                 ('Dev69', pid, int(address.split(':')[1])))
            for path, code in [('/?revision=Dev68', 404), ('/after.png?sha256=wrong', 409)]:
                with self.assertRaises(HTTPError) as caught:
                    opener.open(base + path, timeout=5)
                caught.exception.close()
                self.assertEqual(caught.exception.code, code)
            image_url = base + '/after.png?sha256=' + expected
            with opener.open(image_url, timeout=5) as response:
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                self.assertEqual(response.read(), b'fixture')
            (run / 'after.png').write_bytes(b'altered fixture')
            with self.assertRaises(HTTPError) as caught:
                opener.open(image_url, timeout=5)
            caught.exception.close()
            self.assertEqual(caught.exception.code, 409)

    def test_wrong_and_occupied_ports_fail_without_taking_over(self):
        self.make_run()
        args = [sys.executable, '-B', review.__file__, '--workspace', str(self.path),
                '--revision', 'Dev69', '--port']
        invalid = subprocess.run([*args, '65536'], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn('Loopback port', invalid.stderr)
        with socket.socket() as blocker:
            blocker.bind(('127.0.0.1', 0))
            blocker.listen()
            collision = subprocess.run([*args, str(blocker.getsockname()[1])], capture_output=True, text=True, timeout=10)
            self.assertNotEqual(collision.returncode, 0)
            self.assertIn('Cannot open the requested review or loopback port', collision.stderr)

    def test_shared_startup_records_a_missing_verified_capture(self):
        review.atomic_json(self.path / review.DEFAULT_REVIEW, {'revision': 'Dev69'})
        failed = subprocess.run([sys.executable, '-B', review.__file__, '--browse',
                                 '--workspace', str(self.path), '--port', '0'],
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn('Review revision unavailable', failed.stderr)
        self.assertIn('Review revision unavailable',
                      review.load(self.path / review.LAUNCH_ERROR)['reason'])


    def test_local_time_dst_revision_and_help_names(self):
        with patch.object(review, 'now', return_value='2026-12-01T09:07:35+00:00'):
            manifest = {'revision':'Dev74-fidelity', 'after':{'version':'0.2.0b3.dev74'}}
            self.assertEqual(review.export_filename(manifest,'.md',offset=-660),
                             'FPA_UI_Review_Dev74_2026-12-01_20-07-35.md')
            self.assertEqual(review.export_filename(manifest,'.json','Help',offset=-660),
                             'FPA_UI_Review_Dev74_Help_2026-12-01_20-07-35.json')
            self.assertEqual(review.export_filename(manifest,'.json','Decisions',offset=-600),
                             'FPA_UI_Review_Dev74_Decisions_2026-12-01_19-07-35.json')
            with self.assertRaises(ValueError):
                review.export_filename(manifest,'.md',offset=9999)

    def test_export_collision_concurrency_restart_and_historical_content(self):
        from concurrent.futures import ThreadPoolExecutor
        with patch.object(review, 'now', return_value='2026-12-01T09:07:35+00:00'):
            def write(_):
                return review.write_export(self.path, {'revision':'Dev72'}, b'old event schema', '.json', offset=0)
            with ThreadPoolExecutor(max_workers=4) as pool:
                names=list(pool.map(write, range(20)))
            self.assertEqual(len(set(names)),20)
            self.assertIn('FPA_UI_Review_Dev72_2026-12-01_09-07-35_20.json',names)
            self.assertEqual(write(None),'FPA_UI_Review_Dev72_2026-12-01_09-07-35_21.json')
            self.assertTrue(all((self.path/'exports'/n).read_bytes()==b'old event schema' for n in names))

    def test_export_write_failure_does_not_change_feedback(self):
        review.save_decision(self.manifest,self.history,self.payload)
        before=self.history.read_bytes()
        with patch.object(Path,'open',side_effect=OSError('injected')):
            with self.assertRaises(OSError):
                review.write_export(self.path,self.manifest,b'bytes','.md')
        self.assertEqual(self.history.read_bytes(),before)
        self.assertEqual(review.read_history(self.history)[0]['decision'],'Approved')

    def preview_run(self, revision='Dev74', version='0.2.0b3.dev74'):
        run, manifest=self.make_run(revision,version)
        root=run/'after'/'package'/review.COMPONENT
        root.mkdir(parents=True)
        assets={n:(version+n).encode() for n in review.FRONTEND}
        assets['manifest.json']=json.dumps({'version':version}).encode()
        assets['brand/icon@2x.png']=b'icon'
        for name,raw in assets.items():
            target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        fixture=run/'preview-fixture.js';fixture.write_bytes(b'fixture')
        manifest['after']['assets']={n:review.digest(raw) for n,raw in assets.items()}
        manifest['fidelity']={'fixture_path':fixture.name,'fixture_sha256':review.digest(b'fixture')}
        review.atomic_json(run/review.VERIFICATION,{'version':version})
        return run,manifest,root

    def test_preview_uses_selected_delivery_and_exact_module_composition(self):
        run,manifest,root=self.preview_run()
        content,media=review.preview_asset(run,manifest,'/preview-panel.js')
        self.assertEqual(content,b'\n'.join((root/n).read_bytes() for n in review.FRONTEND))
        self.assertEqual(media,'application/javascript')
        page,_=review.preview_asset(run,manifest,'/preview',theme='light')
        self.assertIn(b'revision=Dev74',page)
        self.assertIn(b'Physical parity unconfirmed',page)
        older,oldmanifest,_=self.preview_run('Dev73','0.2.0b3.dev73')
        self.assertNotEqual(content,review.preview_asset(older,oldmanifest,'/preview-panel.js')[0])
        for name in (*review.FRONTEND,'manifest.json','brand/icon@2x.png'):
            with self.subTest(name=name):
                original=(root/name).read_bytes();(root/name).write_bytes(b'stale')
                with self.assertRaisesRegex(ValueError,'asset mismatch'):
                    review.preview_asset(run,manifest,'/preview')
                (root/name).write_bytes(original)
        (run/'preview-fixture.js').write_bytes(b'stale fixture')
        with self.assertRaisesRegex(ValueError,'fixture mismatch'):
            review.preview_asset(run,manifest,'/preview')


    def test_refresh_preview_preserves_records_and_metadata_survives_restart(self):
        run, manifest, root=self.preview_run()
        proof=dict(source_path='synthetic',package_path='synthetic',commit='synthetic',
                   version=manifest['after']['version'],package_sha256='synthetic',revision='Dev74',
                   verified_at='synthetic',files=7)
        review.atomic_json(run/review.MANIFEST,manifest)
        proof['manifest_sha256']=review.digest((run/review.MANIFEST).read_bytes())
        review.atomic_json(run/review.VERIFICATION,proof)
        review.atomic_json(self.path/review.DEFAULT_REVIEW,proof)
        self.history.write_bytes(b'[]')
        help_history=self.path/'help-decisions.json';help_history.write_bytes(b'[]')
        original=(self.history.read_bytes(),help_history.read_bytes())
        hashes={review.COMPONENT+'/'+name:value for name,value in manifest['after']['assets'].items()}
        def generate(args,**kwargs):
            Path(args[2]).write_bytes(b'new fixture')
        with patch.object(review,'verify_source',return_value=hashes),patch.object(review,'verify_capture'),patch.object(review.subprocess,'run',side_effect=generate):
            backup=review.refresh_preview(self.path,'Dev74','node')
            checked=review.verified_default(self.path)
        self.assertEqual(checked['manifest_sha256'],review.digest((run/review.MANIFEST).read_bytes()))
        self.assertEqual((self.history.read_bytes(),help_history.read_bytes()),original)
        self.assertEqual((backup/'decisions.json').read_bytes(),original[0])
        self.assertEqual(review.load(backup/review.MANIFEST),manifest)
        self.assertEqual(review.review_run(self.path/'runs','Dev74')[1]['revision'],'Dev74')

    def test_preview_unverified_revision_and_unknown_theme_fail(self):
        run,manifest,root=self.preview_run()
        with self.assertRaisesRegex(ValueError,'Unknown preview theme'):
            review.preview_asset(run,manifest,'/preview','other')
        (run/review.VERIFICATION).unlink()
        with self.assertRaisesRegex(ValueError,'verified delivery provenance'):
            review.preview_asset(run,manifest,'/preview')


    def test_icon_revision_is_request_scoped_not_default_or_shared_cookie(self):
        origin='http://127.0.0.1:8768'
        for revision in ('Dev73','Dev74','Dev73'):
            self.assertEqual(review.icon_revision(origin+'/preview?revision='+revision,origin),[revision])
        for referer in ('',origin+'/',origin+'/preview',origin+'/preview?revision=Dev73&revision=Dev74',
                        'https://example.invalid/preview?revision=Dev74'):
            with self.subTest(referer=referer),self.assertRaises(ValueError):
                review.icon_revision(referer,origin)


    def test_http_preview_icon_isolation_and_asset_corruption_refuses_verified_page(self):
        from urllib.request import Request
        for number in (73,74):
            revision='Dev'+str(number)
            run,manifest,root=self.preview_run(revision,'0.2.0b3.dev'+str(number))
            raw=revision.encode();(root/'brand/icon@2x.png').write_bytes(raw)
            manifest['after']['assets']['brand/icon@2x.png']=review.digest(raw)
            review.atomic_json(run/review.MANIFEST,manifest)
            proof=dict(revision=revision,version=manifest['after']['version'],commit='fixture',
                       source_path='fixture',package_sha256='fixture',verified_at='fixture',files=7,
                       manifest_sha256=review.digest((run/review.MANIFEST).read_bytes()))
            review.atomic_json(run/review.VERIFICATION,proof)
        opener=build_opener(ProxyHandler({}))
        with self.listener('--browse','--port','0') as (address,_):
            base='http://'+address
            for revision in ('Dev73','Dev74','Dev73'):
                request=Request(base+'/fuel-prices-atlas-icon.png',headers={'Referer':base+'/preview?revision='+revision})
                with opener.open(request) as response:
                    self.assertEqual(response.read(),revision.encode())
            with self.assertRaises(HTTPError) as caught:
                opener.open(base+'/fuel-prices-atlas-icon.png')
            caught.exception.close();self.assertEqual(caught.exception.code,404)
            root=self.path/'runs/Dev73/after/package'/review.COMPONENT
            (root/'atlas_ui.js').write_bytes(b'changed')
            with self.assertRaises(HTTPError) as caught:
                opener.open(base+'/?revision=Dev73')
            caught.exception.close();self.assertEqual(caught.exception.code,404)


    def test_pythonw_git_discovery_without_path(self):
        program_files=self.path/'program-files';executable=program_files/'Git/cmd/git.exe'
        executable.parent.mkdir(parents=True);executable.write_bytes(b'synthetic executable placeholder')
        # Do not clear and repopulate the real process environment: on Windows
        # restoring an empty value removes it from the environment inherited by
        # later child processes, including Git's numbered configuration values.
        environment={**review.os.environ,'ProgramFiles':str(program_files),'FPA_REVIEW_GIT':''}
        with patch.object(review.os, 'environ', environment),patch.object(review.shutil,'which',return_value=None):
            self.assertEqual(review.git_executable(),str(executable))


    def capture_contract_manifest(self):
        value={'items':{}}
        for device in review.DEVICES:
            for screen,*_ in review.SCREENS:
                state={'contract':'fpa.capture.resting.v2','rootFontSize':'14px','animations':0,
                       'hoveredControls':[],'focusVisible':[],'viewport':[390,844],
                       'devicePixelRatio':1,'zoom':1,'section':'home' if screen=='overview' else 'find',
                       'groups':[{'left':'87px','before':{'transform':'matrix(1, 0, 0, 1, 87, 0)'},
                                  'buttons':[{'label':'Nearest','pressed':'true'}]}]}
                value['items'][device+'.'+screen]={'captures':{'after':{'viewport':[390,844],'capture_state':state}}}
        return value

    def test_displayed_capture_acceptance_rejects_the_previous_wrong_objective(self):
        manifest=self.capture_contract_manifest()
        review.verify_capture_conditions(manifest)
        state=manifest['items']['desktop.overview']['captures']['after']['capture_state']
        bad=[('rootFontSize','16px'),('focusVisible',[{'tag':'SECTION','insideDialog':False}]),
             ('hoveredControls',['Nearest']),('animations',1),('section','find'),('zoom',1.1)]
        for key,value in bad:
            with self.subTest(key=key):
                original=deepcopy(state[key]);state[key]=value
                with self.assertRaises(ValueError):review.verify_capture_conditions(manifest)
                state[key]=original
        state['groups'][0]['before']['transform']='matrix(1, 0, 0, 1, 0, 0)'
        with self.assertRaisesRegex(ValueError,'indicator is unsettled'):
            review.verify_capture_conditions(manifest)
        state.clear()  # Earlier preview comparisons / old PNG records lacked this contract.
        with self.assertRaisesRegex(ValueError,'lacks the HA resting-state contract'):
            review.verify_capture_conditions(manifest)

    def test_individual_selected_borders_preserve_historical_capture_checks(self):
        manifest=self.capture_contract_manifest()
        for item in manifest['items'].values():
            state=item['captures']['after']['capture_state']
            state['groups']=[{'className':'search-order overview-rank',
                'buttons':[{'label':'Nearest','pressed':'true','style':{
                    'borderWidth':'2px','borderColor':'rgb(180, 210, 220)'}}]}]
        review.verify_capture_conditions(manifest)
        group=manifest['items']['desktop.overview']['captures']['after']['capture_state']['groups'][0]
        style=group['buttons'][0]['style']
        for width,colour in [('0px','rgb(180, 210, 220)'),('2px 0px','rgb(180, 210, 220)'),
                             ('2px','transparent'),('2px','rgba(180, 210, 220, 0)')]:
            style.update(borderWidth=width,borderColor=colour)
            with self.assertRaisesRegex(ValueError,'border is incomplete'):
                review.verify_capture_conditions(manifest)
        style.update(borderWidth='2px',borderColor='rgb(180, 210, 220)')
        group['buttons'].append(deepcopy(group['buttons'][0]))
        with self.assertRaisesRegex(ValueError,'identify one mode'):
            review.verify_capture_conditions(manifest)

    def test_utf8_source_and_rendering_do_not_repeat_windows_codepage_transcode(self):
        # Construct code points independently of shell/locale encoding.
        text='Caf'+chr(233)+' '+chr(183)+' '+chr(215)+' '+chr(8217)+' '+chr(8212)+' '+chr(20013)
        event=review.save_decision(self.manifest,self.history,{**self.payload,'comment':text})
        self.assertEqual(review.read_history(self.history)[0]['comment'],text)
        self.assertIn(text.encode('utf-8'),self.history.read_bytes())
        self.assertIn(text,review.feedback_report(self.manifest,[event]))
        page=review.render(self.manifest,'synthetic').decode('utf-8',errors='strict')
        self.assertIn("join(' "+chr(215)+" ')",page)
        self.assertIn(" + ' "+chr(183)+" ' + ",page)
        self.assertIn('window'+chr(8217)+'s',page)
        for path in ('fpa_ui_review.py','capture.cjs','review-on-demand.html','help-review.html','review-template.html'):
            source=(review.HERE/path).read_text(encoding='utf-8')
            for char in (chr(183),chr(215),chr(8217),chr(8212)):
                corrupted=char.encode('utf-8').decode('cp1252')
                self.assertNotIn(corrupted,source,(path,ascii(corrupted)))
        bom=self.path/'historic-bom.json';bom.write_bytes(b'\xef\xbb\xbf'+json.dumps({'text':text},ensure_ascii=False).encode('utf-8'))
        self.assertEqual(review.load(bom)['text'],text)


    def test_http_utf8_feedback_roundtrip_and_export(self):
        from urllib.request import Request
        import re
        self.make_run()
        text='Caf'+chr(233)+' '+chr(183)+' '+chr(215)+' '+chr(8217)+' '+chr(20013)
        opener=build_opener(ProxyHandler({}))
        with self.listener('--revision','Dev69','--port','0') as (address,_):
            base='http://'+address
            with opener.open(base+'/') as response:
                self.assertIn('charset=utf-8',response.headers['Content-Type'])
                page=response.read().decode('utf-8',errors='strict')
            data=json.loads(re.search(r'const \{manifest, token, revisions[^\n]*?\} = (.*);',page)[1])
            payload={**self.payload,'comment':text}
            request=Request(base+'/decision?revision=Dev69',json.dumps(payload,ensure_ascii=False).encode('utf-8'),
                            headers={'Origin':base,'X-FPA-Review':data['token'],'Content-Type':'application/json; charset=utf-8'})
            with opener.open(request) as response:
                self.assertIn('charset=utf-8',response.headers['Content-Type'])
                self.assertEqual(json.loads(response.read())['comment'],text)
            with opener.open(base+'/feedback.md?revision=Dev69&offset=-660') as response:
                self.assertIn('charset=utf-8',response.headers['Content-Type'])
                self.assertIn(text,response.read().decode('utf-8',errors='strict'))
            with opener.open(base+'/history.json?revision=Dev69&offset=-660') as response:
                self.assertEqual(json.loads(response.read())[0]['comment'],text)


class ReleaseIdentityTest(unittest.TestCase):
    def test_release_and_candidate_names_and_legacy_classification(self):
        commit='a'*40
        info=review.review_identity('v0.2.0b5','v0.2.0b5',commit,'published_release','2026-12-06T01:00:00Z')
        self.assertEqual(info['source_commit'],commit)
        with self.assertRaisesRegex(ValueError,'public version'):
            review.review_identity('Dev77','v0.2.0b5',commit,'published_release','now')
        with self.assertRaisesRegex(ValueError,'intended version'):
            review.review_identity('v0.2.0b6','v0.2.0b5',commit,'development_candidate','now','v0.2.0b6')
        candidate=review.review_identity('v0.2.0b6-candidate-'+commit[:12],'v0.2.0b5',commit,'development_candidate','now','v0.2.0b6')
        self.assertEqual(candidate['intended_version'],'v0.2.0b6')
        legacy={'revision':'Dev76','after':{'version':'0.2.0b3.dev76','captured_at':'then'},'verification':{'commit':commit}}
        self.assertEqual(review.review_presentation(legacy)['status'],'historical')
        self.assertNotIn('review',legacy)

    def test_candidate_exports_use_public_target_and_exact_revision(self):
        commit='a'*40
        manifest={'revision':'v0.2.0b6-candidate-'+commit[:12],'after':{'version':'0.2.0b3.dev76'},'review':{'status':'development_candidate'}}
        name=review.export_filename(manifest,'.json','Help',offset=-660)
        self.assertTrue(name.startswith('FPA_UI_Review_v0.2.0b6-candidate-'+commit[:12]+'_Help_'))
        self.assertNotIn('Dev76',name)

    def test_published_archive_verifies_exact_source_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            commit='a'*40
            paths={f'{review.COMPONENT}/manifest.json':b'{"version":"v0.2.0b5"}',f'{review.COMPONENT}/atlas_ui.js':b'published bytes'}
            for p,b in paths.items():
                f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
            package=root/'published.zip'
            with ZipFile(package,'w') as archive:
                archive.writestr('repo-root/README.md','Not a component')
                for p,b in paths.items():archive.writestr('repo-root/'+p,b)
            record=root/'release.json'
            review.atomic_json(record,dict(schema='fpa.published-release-source.v1',repository_id=1481403530,version='v0.2.0b5',commit=commit,archive_sha256=review.digest(package.read_bytes()),draft=False,immutable=True))
            expected=dict(source_path=str(root),commit=commit,version='v0.2.0b5',package_path=str(package),package_sha256=review.digest(package.read_bytes()),source_kind='published_release',publication_record_path=str(record),publication_record_sha256=review.digest(record.read_bytes()))
            replies=[str(root),commit,'\n'.join(paths),'']
            with patch.object(review,'git',side_effect=replies):
                self.assertEqual(set(review.verify_source(expected)),set(paths))
            (root/f'{review.COMPONENT}/atlas_ui.js').write_bytes(b'wrong')
            with patch.object(review,'git',side_effect=replies),self.assertRaisesRegex(ValueError,'differs from source'):
                review.verify_source(expected)
            with ZipFile(package,'a') as archive:archive.writestr('repo-root/../escape','blocked')
            with self.assertRaisesRegex(ValueError,'Unsafe published'):
                review.component(package,root/'extracted',published=True)

    def test_published_metadata_cannot_label_a_different_archive(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/review.COMPONENT).mkdir(parents=True)
            (root/review.COMPONENT/'manifest.json').write_text('{"version":"v0.2.0b5"}')
            package=root/'source.zip'
            with ZipFile(package,'w') as archive:archive.writestr('repo-root/'+review.COMPONENT+'/manifest.json','{}')
            record=root/'release.json';review.atomic_json(record,dict(schema='fpa.published-release-source.v1',repository_id=1481403530,version='v0.2.0b4',commit='a'*40,archive_sha256=review.digest(package.read_bytes()),draft=False,immutable=True))
            expected=dict(source_path=str(root),commit='a'*40,version='v0.2.0b5',package_path=str(package),package_sha256=review.digest(package.read_bytes()),source_kind='published_release',publication_record_path=str(record),publication_record_sha256=review.digest(record.read_bytes()))
            with patch.object(review,'git',side_effect=[str(root),'a'*40,'','']),self.assertRaisesRegex(ValueError,'provenance mismatch'):
                review.verify_source(expected)


if __name__ == '__main__':
    unittest.main()
