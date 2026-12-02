"""Guarded native test child; coordinator alone may start child processes."""
import os
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
root=Path(sys.argv[1]).resolve();selection=sys.argv[2];evidence=Path(sys.argv[3])
sys.dont_write_bytecode=True
sys.path[:0]=[str(root),str(root/'tests'),str(root/'src') if selection=='library' else
    str(root/'custom_components/fuel_prices_atlas/_vendor')]
os.environ['PYTEST_DISABLE_PLUGIN_AUTOLOAD']='1'
from native_guard import install
install(Path.home(),verification=selection in ('library','atlas'))
import pytest
from tools.engineering.gates import code_fingerprint
from tools.engineering.receipt_plugin import ReceiptPlugin
paths=['tests','tools/engineering'] if selection=='library' else ['tools/startup04_ci/native_cases.py']
if selection=='atlas':
    paths=['tests','tools/fpa_dev72','tools/fpa_dev63/test_dev63.py',
        'tools/fpa_dev63/test_fuelwatch_rss.py','tools/fpa_dev63/test_settings_backup.py',
        'tools/fpa_dev63/test_wa_acquisition.py','tools/fpa_dev73','tools/provider_validation',
        'tools/fpa_vic_01_investigation','tools/visual_review','tools/housekeeping','tools/marketplace',
        'tools/fpa_startup_02','tools/fpa_startup_03','tools/engineering','tools/readiness']
raise SystemExit(pytest.main(['-q','-p','pytest_asyncio.plugin','-p','no:cacheprovider',
    '-o','pythonpath=','--assert=plain',*paths,'--basetemp',str(Path.home()/('pytest-'+selection)),
    '--junitxml',str(evidence/(selection+'.xml'))],
    plugins=[ReceiptPlugin(evidence/(selection+'-observations'),code_fingerprint(root),root)]))
