"""Check repository-relative links in the current user/contributor documentation."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def check():
    files = [ROOT / 'README.md', ROOT / 'CONTRIBUTING.md', *sorted((ROOT / 'docs/user').glob('*.md'))]
    errors = []
    for path in files:
        text = path.read_text(encoding='utf-8')
        for target in re.findall(r'\]\(([^)]+)\)', text):
            if '://' in target or target.startswith('#'):
                continue
            target = target.split('#')[0]
            if target and not (path.parent / target).is_file():
                errors.append(f'{path.relative_to(ROOT)}: missing {target}')
    if errors:
        raise ValueError('\n'.join(errors))
    print(f'PASS: local links in {len(files)} user/contributor documents')


if __name__ == '__main__':
    check()
