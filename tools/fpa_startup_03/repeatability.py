"""Two sequential batches of five fresh processes; stdout JSON evidence only."""
import argparse
import json
from pathlib import Path
import platform
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser()
parser.add_argument('--scratch',type=Path,required=True)
parser.add_argument('--library',type=Path,required=True)
args=parser.parse_args()
results=[]
for batch in range(2):
    for sample in range(5):
        commands={
            'replay':['benchmark_replay.py','--counts','100','--scratch',str(args.scratch/f'replay-benchmark-repeat-{batch}-{sample}')],
            'library':['benchmark_library.py','--stations','64','--fuels','4','--library',str(args.library)],
            'executor':['benchmark_executor.py','--stations','64','--rounds','2']}
        run={'batch':batch,'sample':sample}
        for key,command in commands.items():
            process=subprocess.run([sys.executable,'-B',str(ROOT/'tools/fpa_startup_02'/command[0]),*command[1:]],
                cwd=ROOT,capture_output=True,text=True,check=True)
            run[key]=json.loads(process.stdout)
        replay=run['replay']['results'][0]
        assert replay['originals_unchanged'] and replay['output_equivalent']
        for mode,multiplier in (('baseline',2),('candidate',1)):
            for observation in replay['samples'][mode]:
                assert observation['logical_io']['event_reads']==100*multiplier
                assert observation['logical_io']['directory_open']==observation['logical_io']['directory_close']
        results.append(run)
assert len({r['library']['output_sha256'] for r in results})==1
print(json.dumps({'scope':'Windows warm filesystem, fresh processes; two batches five; no physical/cold HAOS claim',
    'python':sys.version,'platform':platform.platform(),'samples':results},indent=2))
