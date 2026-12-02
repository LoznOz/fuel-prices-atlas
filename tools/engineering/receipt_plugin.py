"""Actual collection/outcome/import observations, separate from pytest summaries.

Local raw evidence only. Never upload this directory without the fixed-schema
privacy reviewer. No provider acquisition and no outcome suppression.
"""
import hashlib
import json
import os
from pathlib import Path
import sys

class ReceiptPlugin:
    def __init__(self,directory,code_sha256,root=None):
        self.directory=Path(directory);self.code=code_sha256;self.nodes=[]
        from tools.engineering.gates import fixture_fingerprint
        self.fixture=fixture_fingerprint(root or Path.cwd())
        self.deselected=0;self.xfail=0;self.xpass=0;self.executed=[]
        self.subtests=[]
    def pytest_collection_modifyitems(self,items):self.nodes=[i.nodeid for i in items]
    def pytest_deselected(self,items):self.deselected+=len(items)
    def pytest_runtest_logreport(self,report):
        if report.when=='call':
            from _pytest.subtests import SubtestReport
            (self.subtests if isinstance(report,SubtestReport) else self.executed).append(report.nodeid)
        if hasattr(report,'wasxfail'):
            if report.skipped:self.xfail+=1
            elif report.passed:self.xpass+=1
    def pytest_sessionfinish(self,session,exitstatus):
        self.directory.mkdir(parents=True,exist_ok=True)
        (self.directory/'collection.json').write_text(json.dumps({'code_sha256':self.code,'fixture_sha256':self.fixture,
            'nodes':self.nodes,'executed_nodes':self.executed,'subtest_nodes':self.subtests,
            'deselected':self.deselected,'xfail':self.xfail,'xpass':self.xpass,
            'exitstatus':int(exitstatus)},indent=2))
        modules=[]
        for name,module in tuple(sys.modules.items()):
            if set(name.split('.'))&{'fuelpricesau','nsw_tas_fuel'}:
                value=getattr(module,'__file__',None)
                if value and Path(value).suffix=='.py':
                    path=Path(value).resolve();modules.append({'module':name,'path':str(path),
                        'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
        (self.directory/'imports.json').write_text(json.dumps({'code_sha256':self.code,'modules':modules},indent=2))

def pytest_configure(config):
    path=os.environ.get('FPA_GATE_OBSERVATIONS')
    if path:config.pluginmanager.register(ReceiptPlugin(path,os.environ['FPA_GATE_CODE_SHA256']),'fpa-observed-receipts')
