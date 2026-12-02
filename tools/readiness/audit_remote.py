"""Read-only publication inventory; local logs stay outside committed source.

Reports signal categories and object hashes, never matching credential values.
This is screening, not a claim that unknown secrets or rights are cleared.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--gh', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repository', default='LoznOz/fuel-prices-atlas')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    def api(endpoint):
        return json.loads(subprocess.check_output([args.gh, 'api', f'repos/{args.repository}/{endpoint}']))
    branches = api('branches?per_page=100')
    tags = api('tags?per_page=100')
    runs = api('actions/runs?per_page=100')
    artifacts = api('actions/artifacts?per_page=100')
    releases = api('releases?per_page=100')
    assert len(branches) < 100 and len(tags) < 100 and len(releases) < 100
    assert runs['total_count'] == len(runs['workflow_runs'])
    assert artifacts['total_count'] == len(artifacts['artifacts'])
    inventory = {'repository': args.repository, 'branches': branches, 'tags': tags,
                 'runs': runs, 'artifacts': artifacts, 'releases': releases}
    (args.output / 'remote-inventory.json').write_text(json.dumps(inventory, indent=2), encoding='utf-8')
    patterns = {
        'token_format': rb'(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,}|AKIA[0-9A-Z]{16})',
        'private_key': rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
        'owner_path': rb'[A-Z]:[\\/](?:Users|HA Dev Work)[\\/]',
        'internal_narrative': rb'\b(?:Codex|ChatGPT)\b',
    }
    def signals(raw):
        return [key for key, pattern in patterns.items() if re.search(pattern, raw)]
    logs = []
    for run in runs['workflow_runs']:
        retained=args.output / f"run-{run['id']}.txt"
        result = (subprocess.CompletedProcess([],0,retained.read_bytes()) if retained.exists() else
                  subprocess.run([args.gh, 'run', 'view', str(run['id']), '--repo', args.repository, '--log'], capture_output=True))
        raw = result.stdout
        if result.returncode == 0:
            (args.output / f"run-{run['id']}.txt").write_bytes(raw)
        logs.append({'id': run['id'], 'available': result.returncode == 0,
                     'bytes': len(raw), 'sha256': sha256(raw).hexdigest(), 'signals': signals(raw)})
    tips = [b['commit']['sha'] for b in branches + tags]
    objects = subprocess.check_output(['git', '-c', 'safe.directory='+str(Path.cwd()), 'rev-list', '--objects', *tips]).splitlines()
    # One batch process, deduplicated blobs; no redundant full disk hashing.
    proc = subprocess.Popen(['git', '-c', 'safe.directory='+str(Path.cwd()), 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    findings = []; scanned = 0
    for line in objects:
        oid, _, name = line.partition(b' ')
        proc.stdin.write(oid + b'\n'); proc.stdin.flush()
        header = proc.stdout.readline().split()
        assert len(header) == 3
        raw = proc.stdout.read(int(header[2])); assert proc.stdout.read(1) == b'\n'
        if header[1] not in (b'blob', b'commit', b'tag'):
            continue
        scanned += 1
        found = signals(raw)
        if found:
            findings.append({'object': oid.decode(), 'path': name.decode(errors='replace'), 'signals': found})
    proc.stdin.close(); assert proc.wait() == 0
    result = {'scanned_objects': scanned, 'history_findings': findings, 'logs': logs,
              'limitations': 'Pattern screening does not clear unknown credentials, provider rights, author identities or operational fixture provenance.'}
    (args.output / 'publication-screening.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({'objects': scanned, 'history_findings': len(findings), 'logs': len(logs),
                      'logs_unavailable': sum(not x['available'] for x in logs),
                      'publication': 'NO-GO pending classified findings and rights/governance review'}))


if __name__ == '__main__':
    main()
