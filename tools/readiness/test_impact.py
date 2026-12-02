import pytest
from tools.readiness.impact import classify


@pytest.mark.parametrize('paths,expected', [
    (['README.md'], 'docs'),
    (['custom_components/fuel_prices_atlas/atlas_ui.js', 'docs/user/FIND_FUEL.md'], 'ui'),
    (['.github/workflows/contribution.yml'], 'runtime'),
    (['tools/readiness/test_ui.cjs'], 'runtime'),
    (['custom_components/fuel_prices_atlas/monitoring.py'], 'runtime'),
    (['docs/decisions/OWNER_DECISIONS_STARTUP04.json'], 'runtime'),
    (['unknown'], 'runtime'), ([], 'runtime'),
])
def test_conservative_selection(paths, expected):
    assert classify(paths) == expected


def test_local_and_native_atlas_collection_order_agree():
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    local = ast.parse((root / 'tools/engineering/verify_local.py').read_text(encoding='utf-8'))
    native = ast.parse((root / 'tools/startup04_ci/pytest_worker.py').read_text(encoding='utf-8'))
    selection = lambda tree, name: [ast.literal_eval(node.value) for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.List)
        and any(isinstance(target, ast.Name) and target.id == name for target in node.targets)]
    assert selection(local, 'ATLAS_PATHS')[0] == selection(native, 'paths')[-1]
