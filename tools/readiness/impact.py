"""Conservative contribution impact: unknown, tests and workflows require full checks."""
from pathlib import PurePosixPath


def classify(paths):
    paths = list(paths)
    if not paths:
        return 'runtime'
    def docs(path):
        return (path.endswith('.md') or path.startswith('docs/')) and not path.startswith('docs/decisions/')
    if all(docs(path) for path in paths):
        return 'docs'
    if all(docs(path) or (path.startswith('custom_components/fuel_prices_atlas/') and
                          PurePosixPath(path).suffix in ('.js', '.css')) for path in paths):
        return 'ui'
    return 'runtime'
