"""Retain every JUnit outcome and raw-log summary without conflating repeated runs."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser();parser.add_argument('--runtime-ref',required=True);args=parser.parse_args()
evidence=ROOT/'dist/fpa-startup-02';runs=[]
for path in sorted(evidence.glob('*.xml')):
    tree=ET.parse(path);suites=list(tree.getroot().iter('testsuite'))
    totals={key:sum(int(s.get(key,0)) for s in suites) for key in ('tests','failures','errors','skipped')}
    totals['passed_xml']=totals['tests']-totals['failures']-totals['errors']-totals['skipped']
    log=path.with_suffix('.log');summary=[]
    if log.exists():
        summary=[line for line in log.read_text(encoding='utf-8-sig').splitlines()
                 if re.match(r'\d+ (passed|failed|errors?|warnings?)',line)]
    failed=[dict(name=c.get('name'),group=c.get('classname'),kind='failure' if c.find('failure') is not None else 'error')
            for c in tree.getroot().iter('testcase') if c.find('failure') is not None or c.find('error') is not None]
    runs.append(dict(file=path.name,**totals,raw_summary=summary,unsuccessful=failed))
result=dict(runtime_commit=subprocess.check_output(['git','rev-parse',args.runtime_ref],cwd=ROOT,text=True).strip(),
            reporting_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            os=platform.platform(),python=sys.version,interpreter=sys.executable,
            dependencies={name:importlib.metadata.version(name) for name in ('pytest','pytest-asyncio','tzdata')},
            core_source_version='2026.10.4',runs=runs,
            limits=['JUnit totals include emitted subtests; raw pytest summaries distinguish them',
                    'Repeated runs are not unique-test totals','Deselections are recorded in raw summaries',
                    'Five historical standalone modules fail collection; their expanded cases did not run',
                    'No current Linux, genuinely cold disk, physical HAOS, browser or package acceptance claimed'])
print(json.dumps(result,indent=2))
