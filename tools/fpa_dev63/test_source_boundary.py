"""Dev63 reviewed change boundary against verified Dev62 source bytes."""
from pathlib import Path
from hashlib import sha256
import json
from runpy import run_path
ROOT=Path(__file__).resolve().parents[2]
PREFIX='custom_components/fuel_prices_au/'
CHANGED={'atlas_ui.js','consumer_ui.js','fuelcheck_panel.js','monitor_ui.js','monitor_model.py',
 'monitoring.py','multi_consumer.py','routine_runtime.py','provider_options.py','fuelcheck_view.py',
 'settings_backup.py','settings_restore.py','manifest.json','integration-build.json'}
ADDED={'price_quality.py','request_safety.py','request_safety_view.py'}
def inventory():return json.loads((ROOT/'tools/fpa_dev63/DEV62_SOURCE_HASHES.json').read_bytes())['inventory']
def test_dev63_structure_matches_reviewed_boundary():
    actual={p.relative_to(ROOT).as_posix() for p in (ROOT/PREFIX).rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    assert actual==set(inventory())|{PREFIX+n for n in ADDED}
def test_dev63_protected_bytes_match_accepted_dev62():
    for path,digest in inventory().items():
        if path.removeprefix(PREFIX) not in CHANGED:
            assert sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
inherited=run_path(str(ROOT/'tools/fpa_vic_01/test_candidate.py'))
for name,case in inherited.items():
    if name.startswith('test_') and name not in {'test_baseline_all_protected_bytes_and_query_unchanged','test_other_provider_parsers_are_byte_identical_ast'}:
        globals()[name]=case
