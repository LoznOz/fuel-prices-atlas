from pathlib import Path
import sys
from types import ModuleType
ROOT=Path(__file__).resolve().parents[2];MASTER=ROOT.parents[1];TOOLS=ROOT/'tools'
sys.dont_write_bytecode=True
sys.path[:0]=[str(TOOLS/p) for p in ('fpa_dev63','fpa_dev62','fpa_vic_01','fpa_dev56_ui','fpa_dev58_ux','fpa_dev59')]
import run_tests as suite
suite.MASTER=MASTER
def boundary():
    from test_source_boundary import test_dev63_structure_matches_reviewed_boundary,test_dev63_protected_bytes_match_accepted_dev62
    test_dev63_structure_matches_reviewed_boundary();test_dev63_protected_bytes_match_accepted_dev62()
legacy=ModuleType('test_candidate');legacy.test_baseline_all_protected_bytes_and_query_unchanged=boundary;sys.modules['test_candidate']=legacy
additional=tuple(TOOLS/p for p in (
 'fpa_dev49_stabilisation/test_monitoring.py','fpa_vic_reliability/test_vic_lifecycle.py',
 'fpa_vic_prevention/test_vic_prevention.py','fpa_provider_options_repair/test_repair.py',
 'fpa_vic_station_drift/test_station_drift.py','fpa_vic_station_drift/test_publication_lifecycle.py',
 'fpa_dev55_ui/test_source_counts.py','fpa_dev56_ui/test_search.py','fpa_dev57_locations/test_locations.py',
 'fpa_dev58_ux/test_ux.py','fpa_dev59/test_dev59.py','fpa_dev59/test_statistics_identity.py',
 'fpa_cpu_01/test_cpu.py','fpa_cpu_01/test_onegov.py','fpa_dev61a/test_cpu_reuse.py',
 'fpa_dev63/test_dev63.py','fpa_dev62/test_settings_backup.py'))
suite.main(candidate_test=TOOLS/'fpa_dev63/test_source_boundary.py',additional_tests=additional,
 additional_cases=85+48+22+16+13+38,source_root=ROOT,capture_failures=True,
 windows_core=MASTER/'.worktrees/fpa-dev38-acquisition-recovery/tools/fpa_dev38_recovery/_runtime/ha-core',isolate_browser_fixture=True)
