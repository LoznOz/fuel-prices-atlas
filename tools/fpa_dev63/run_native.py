from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];MASTER=ROOT.parents[1]
sys.dont_write_bytecode=True
sys.path[:0]=[str(ROOT/'tools/fpa_dev63'),str(ROOT/'tools/fpa_dev62'),str(ROOT/'tools/fpa_vic_01'),str(ROOT/'tools/fpa_dev56_ui'),str(ROOT/'tools/fpa_dev58_ux'),str(ROOT/'tools/fpa_dev59')]
import run_tests as suite
suite.MASTER=MASTER
tests=(ROOT/'tools/fpa_dev59/test_dev59.py',ROOT/'tools/fpa_dev59/test_statistics_identity.py',ROOT/'tools/fpa_dev61a/test_cpu_reuse.py')
suite.main(source_root=ROOT,focused_tests=tests,focused_cases=61,capture_failures=True,
           windows_core=MASTER/'.worktrees/fpa-dev38-acquisition-recovery/tools/fpa_dev38_recovery/_runtime/ha-core',isolate_browser_fixture=True)
