"""Exercise the actual proposed gate and dispatch preflight without a runner."""

from pathlib import Path
import os
import json
import subprocess
import sys

import pytest
import yaml

from tools.readiness.contribution_gate import SCOPES, JOBS, evaluate
from tools.readiness import ci_evidence


ROOT = Path(__file__).resolve().parents[2]


def workflow(name):
    return yaml.load((ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8"),
                     Loader=yaml.BaseLoader)


def shell_status(script, env):
    prefix = "python -I -B - <<'PY'\n"
    assert script.startswith(prefix) and script.endswith("PY\n")
    return subprocess.run([sys.executable, "-I", "-B", "-"],
                          input=script[len(prefix):-3], text=True,
                          env={**os.environ, **env}, check=False, capture_output=True).returncode


def test_workflow_jobs_are_independent_and_required_check_has_no_checkout():
    jobs = workflow("contribution.yml")["jobs"]
    assert set(jobs) == {*JOBS, "impact", "required"}
    gate = jobs["required"]
    assert gate["name"] == "Contribution verification"
    assert gate["if"] == "always()"
    assert set(gate["needs"]) == {*JOBS, "impact"}
    assert all("uses" not in step for step in gate["steps"])
    for name in JOBS:
        assert jobs[name]["needs"] == "impact"
    for name in ("chromium", "webkit"):
        steps = jobs[name]["steps"]
        browser = next(step for step in steps if "FPA_UI_TEMP" in step.get("env", {}))
        assert browser["env"]["FPA_UI_TEMP"] == "${{ runner.temp }}/ui-profile"


def test_full_suite_receipt_export_is_limited_to_guarded_internal_branches():
    job = workflow('contribution.yml')['jobs']['runtime']
    upload = next(s for s in job['steps'] if s.get('with', {}).get('name', '').startswith('atlas-suite-evidence-'))
    assert upload['if'] == "github.event.pull_request.head.repo.id == 1481403530 && startsWith(github.event.pull_request.head.ref, 'codex/')"
    assert upload['with']['path'] == '${{ runner.temp }}/atlas-reviewed'
    assert upload['with']['if-no-files-found'] == 'error'
    commands = '\n'.join(s.get('run', '') for s in job['steps'])
    assert 'FPA_GATE_OBSERVATIONS' in commands and '--junitxml "$RUNNER_TEMP/atlas.xml"' in commands
    assert 'portable_receipts export --contribution' in commands


def test_actual_gate_agrees_with_model_and_rejects_missing_impact():
    run = workflow("contribution.yml")["jobs"]["required"]["steps"][0]["run"]
    for scope, required in SCOPES.items():
        expected = {name: "success" if name in required else "skipped" for name in JOBS}
        failures = [(name, verdict) for name in JOBS
                    for verdict in ("failure", "cancelled", "skipped", "neutral", "")]
        for name, verdict in [(None, None), *failures]:
            values = expected if name is None else {**expected, name: verdict}
            env = {name.upper(): value for name, value in values.items()}
            assert (shell_status(run, dict(env, IMPACT="success", SCOPE=scope)) == 0) == evaluate(scope, values)
    good = dict(METADATA="success", RUNTIME="success", CHROMIUM="success", WEBKIT="success")
    assert shell_status(run, dict(good, IMPACT="", SCOPE="runtime")) != 0
    assert shell_status(run, dict(good, IMPACT="success", SCOPE="undefined")) != 0


def test_targeted_workflow_preflight_and_name():
    parsed = workflow("targeted-native.yml")
    assert parsed["permissions"] == {"contents": "read"}
    assert set(parsed["on"]) == {"workflow_dispatch"}
    job = parsed["jobs"]["targeted"]
    assert job["name"] != "Contribution verification"
    run = job["steps"][0]["run"]
    values = dict(GITHUB_REPOSITORY_ID="1481403530", GITHUB_REF="refs/heads/codex/test",
                  GITHUB_SHA="a" * 40, SOURCE="a" * 40, ENGINE="webkit", JOURNEY="backup")
    assert shell_status(run, values) == 0
    for invalid in (dict(SOURCE="x", GITHUB_SHA="x"), dict(SOURCE="b" * 40),
                    dict(ENGINE="firefox"), dict(JOURNEY="all"),
                    dict(JOURNEY="$(exit 0)"), dict(GITHUB_REF="refs/heads/main"),
                    dict(GITHUB_REPOSITORY_ID="1")):
        assert shell_status(run, {**values, **invalid}) != 0


def test_acceptance_dispatch_restricts_source_and_uploads_only_reviewed_evidence():
    parsed = workflow('targeted-native.yml')
    assert parsed['permissions'] == {'contents': 'read'}
    job = parsed['jobs']['acceptance']
    assert job['if'] == "inputs.scope == 'acceptance'"
    run = job['steps'][0]['run']
    good = dict(GITHUB_REPOSITORY_ID='1481403530', GITHUB_REF='refs/heads/codex/test',
                GITHUB_SHA='a' * 40, SOURCE='a' * 40)
    assert shell_status(run, good) == 0
    for bad in (dict(GITHUB_REPOSITORY_ID='1'), dict(GITHUB_REF='refs/pull/1/merge'),
                dict(GITHUB_REF='refs/heads/main'), dict(SOURCE='b' * 40), dict(SOURCE='x')):
        assert shell_status(run, {**good, **bad}) != 0
    checkout = next(s for s in job['steps'] if s.get('uses', '').startswith('actions/checkout@'))
    assert checkout['with']['persist-credentials'] == 'false'
    upload = next(s for s in job['steps'] if s.get('uses', '').startswith('actions/upload-artifact@'))
    assert upload['with']['path'] == '${{ runner.temp }}/startup04-reviewed'
    assert upload['with']['if-no-files-found'] == 'error'
    assert all('startup04-native' not in s.get('with', {}).get('path', '') for s in job['steps'])


def test_receipt_matches_source_and_does_not_export_fixture_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sha = "a" * 40
    for name in (*ci_evidence.INPUTS, ".github/workflows/targeted-native.yml"):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"committed")
    browser = Path("node_modules/playwright-core/browsers.json")
    browser.parent.mkdir(parents=True)
    browser.write_text('{"browsers":[{"name":"webkit","revision":"1"}]}', encoding="utf-8")
    output = tmp_path / "ui-results"
    output.mkdir()
    native = output / "native-webkit-results.json"
    result = dict(source_commit=sha, selected=["backup"], workspace="private fixture path",
                  results=[dict(device=d, outcome="PASS") for d in ("desktop", "phone")])
    native.write_text(json.dumps(result), encoding="utf-8")
    monkeypatch.setattr(ci_evidence, "git", lambda *args: sha.encode())
    monkeypatch.setattr(ci_evidence.platform, "system", lambda: "Linux")
    monkeypatch.setattr(ci_evidence.platform, "machine", lambda: "x86_64")
    monkeypatch.setattr(ci_evidence.importlib.metadata, "version",
                        {"homeassistant": "2026.12.0",
                         "home-assistant-frontend": "20261125.4"}.__getitem__)
    monkeypatch.setattr(ci_evidence.subprocess, "check_output",
                        lambda args, **kwargs: "v22\n" if args[0] == "node" else b"committed")
    env = dict(GITHUB_SHA=sha, GITHUB_EVENT_NAME="workflow_dispatch", FPA_ENGINE="webkit",
               FPA_JOURNEY="backup", GITHUB_RUN_ID="1", GITHUB_RUN_ATTEMPT="1",
               RUNNER_TEMP=str(tmp_path))
    receipt = ci_evidence.receipt("targeted", env)
    assert receipt["tested_commit"] == sha and receipt["native"]["selected"] == ["backup"]
    assert "private fixture path" not in json.dumps(receipt)
    result["selected"] = ["onboarding"]
    native.write_text(json.dumps(result), encoding="utf-8")
    with pytest.raises(ValueError, match="selected run"):
        ci_evidence.receipt("targeted", env)
    native.unlink()
    with pytest.raises(FileNotFoundError):
        ci_evidence.receipt("targeted", env)
    Path(ci_evidence.INPUTS[0]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="differ from commit"):
        ci_evidence.receipt("targeted", env)


def test_commit_headers_in_a_real_shallow_merge(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    def run(*args, cwd=source):
        return subprocess.check_output(["git", *args], cwd=cwd, stderr=subprocess.DEVNULL).decode().strip()
    run("init", "-q")
    run("config", "user.name", "Synthetic CI")
    run("config", "user.email", "synthetic@example.invalid")
    (source / "one").write_text("one")
    run("add", "one")
    run("commit", "-qm", "base")
    base = run("rev-parse", "HEAD")
    run("checkout", "-qb", "feature")
    (source / "two").write_text("two")
    run("add", "two")
    run("commit", "-qm", "head")
    head = run("rev-parse", "HEAD")
    run("checkout", "-q", "--detach", base)
    run("merge", "-q", "--no-ff", "-m", "merge", head)
    revision = run("rev-parse", "HEAD")
    shallow = tmp_path / "shallow"
    subprocess.run(["git", "clone", "-q", "--depth", "1", source.as_uri(), str(shallow)],
                   check=True, stderr=subprocess.DEVNULL)
    monkeypatch.chdir(shallow)
    assert run("rev-parse", "--is-shallow-repository", cwd=shallow) == "true"
    assert run("show", "-s", "--format=%P", revision, cwd=shallow) == ""
    assert ci_evidence.merge_parents(revision) == [base, head]
    assert ci_evidence.merge_parents(revision) != [head, base]
    assert ci_evidence.merge_parents(revision) != [base, "0" * 40]
    for wrong_base, wrong_head in ((head, base), (base, "0" * 40), (None, head)):
        env = dict(GITHUB_SHA=revision, GITHUB_EVENT_NAME="pull_request",
                   FPA_PR_HEAD=wrong_head, FPA_PR_BASE=wrong_base)
        with pytest.raises(ValueError, match="merge parents"):
            ci_evidence.receipt("runtime", env)


def test_receipt_rejects_wrong_source(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(ci_evidence, "git", lambda *args: b"b" * 40)
    env = dict(GITHUB_SHA="a" * 40)
    with pytest.raises(ValueError, match="checkout"):
        ci_evidence.receipt("runtime", env)

def test_independent_native_results_produce_receipt_input(tmp_path, monkeypatch):
    import subprocess

    root = Path(__file__).resolve().parents[2]
    revision = 'b' * 40
    output = tmp_path / 'ui-results'
    selected = sorted(ci_evidence.JOURNEYS)
    for folder, device in (('desktop', 'desktop'), ('phone', 'phone'), ('multi-desktop', 'desktop')):
        directory = output / folder
        directory.mkdir(parents=True)
        value = {'source_commit': revision, 'synthetic': True, 'selected': selected,
                 'results': [{'device': device, 'journey': 'setup', 'outcome': 'PASS'}],
                 'blocked_external_requests': []}
        (directory / 'native-chromium-results.json').write_text(json.dumps(value), encoding='utf-8')
    script = """const driver=require(process.argv[1]);
driver.collectNativeResults(process.argv[2],'chromium','all',process.argv[3]);"""
    result = subprocess.run(['node', '-e', script, str(root / 'tools/visual_review/test_native_ui.cjs'),
                             str(output), revision], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    combined = json.loads((output / 'native-chromium-results.json').read_text(encoding='utf-8'))
    assert combined['source_commit'] == revision
    assert set(combined['selected']) == ci_evidence.JOURNEYS
    assert {entry['device'] for entry in combined['results']} == {'desktop', 'phone'}
    assert all((output / device / 'native-chromium-results.json').exists()
               for device in ('desktop', 'phone'))
    monkeypatch.chdir(tmp_path)
    for name in (*ci_evidence.INPUTS, '.github/workflows/targeted-native.yml'):
        candidate = Path(name)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        candidate.write_bytes(b'committed')
    browser = Path('node_modules/playwright-core/browsers.json')
    browser.parent.mkdir(parents=True)
    browser.write_text('{"browsers":[{"name":"chromium","revision":"1"}]}', encoding='utf-8')
    monkeypatch.setattr(ci_evidence.platform, 'system', lambda: 'Linux')
    monkeypatch.setattr(ci_evidence.platform, 'machine', lambda: 'x86_64')
    monkeypatch.setattr(ci_evidence, 'git', lambda *args: revision.encode())
    monkeypatch.setattr(ci_evidence.importlib.metadata, 'version', lambda name: 'verified')
    monkeypatch.setattr(ci_evidence.subprocess, 'check_output',
                        lambda args, **kwargs: 'v22' if args[0] == 'node' else b'committed')
    env = dict(GITHUB_SHA=revision, GITHUB_EVENT_NAME='workflow_dispatch', FPA_ENGINE='chromium',
               FPA_JOURNEY='backup', GITHUB_RUN_ID='1', GITHUB_RUN_ATTEMPT='1', RUNNER_TEMP=str(tmp_path))
    # Full-run receipt uses the same browser evidence path and requires all selected journeys.
    monkeypatch.setattr(ci_evidence, 'merge_parents', lambda sha: ['a' * 40, 'c' * 40])
    env.update(GITHUB_EVENT_NAME='pull_request', FPA_PR_BASE='a' * 40, FPA_PR_HEAD='c' * 40)
    workflow = Path('.github/workflows/contribution.yml')
    workflow.parent.mkdir(parents=True, exist_ok=True)
    workflow.write_bytes(b'committed')
    receipt = ci_evidence.receipt('chromium', env)
    assert receipt['native']['passed_by_device'] == {'desktop': 2, 'phone': 1}
    phone = output / 'phone' / 'native-chromium-results.json'
    data = json.loads(phone.read_text(encoding='utf-8'))
    data['source_commit'] = 'c' * 40
    phone.write_text(json.dumps(data), encoding='utf-8')
    assert subprocess.run(['node', '-e', script, str(root / 'tools/visual_review/test_native_ui.cjs'),
                           str(output), revision], capture_output=True).returncode != 0
    assert not (output / 'native-chromium-results.json').exists()
    with pytest.raises(FileNotFoundError):
        ci_evidence.receipt('chromium', env)
    data['source_commit'] = revision
    data['results'][0]['outcome'] = 'BLOCKED'
    phone.write_text(json.dumps(data), encoding='utf-8')
    assert subprocess.run(['node', '-e', script, str(root / 'tools/visual_review/test_native_ui.cjs'),
                           str(output), revision], capture_output=True).returncode != 0
    assert not (output / 'native-chromium-results.json').exists()
    phone.unlink()
    assert subprocess.run(['node', '-e', script, str(root / 'tools/visual_review/test_native_ui.cjs'),
                           str(output), revision], capture_output=True).returncode != 0
    assert not (output / 'native-chromium-results.json').exists()
