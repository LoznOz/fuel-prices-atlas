"""Read retained offline evidence, validate deterministic gates, report envelopes."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[2]

def envelope(values):
    values=list(values)
    return {'samples':len(values),'min':min(values),'median':statistics.median(values),'max':max(values)}

def measurements(data):
    samples=data['samples'];out=[]
    assert len(samples)==10 and {s['batch'] for s in samples}=={0,1}
    assert len({s['library']['output_sha256'] for s in samples})==1
    for batch in (0,1):
        group=[s for s in samples if s['batch']==batch];assert len(group)==5
        result={'batch':batch,'fresh_processes_per_workload':5}
        for mode,multiple in (('baseline',2),('candidate',1)):
            runs=[]
            for sample in group:
                replay=sample['replay']['results'][0]
                assert replay['events']==100 and replay['originals_unchanged'] and replay['output_equivalent']
                for run in replay['samples'][mode]:
                    io=run['logical_io'];assert io['event_reads']==100*multiple
                    assert io['directory_open']==io['directory_close']
                    runs.append(run)
            result['replay_'+mode]={key:envelope(r[key] for r in runs) for key in ('wall_seconds','cpu_seconds')}
            result['replay_'+mode]['logical_io_distinct']=[dict(t) for t in sorted({tuple(sorted(r['logical_io'].items())) for r in runs})]
        result['library']={key:envelope(s['library'][key] for s in group) for key in ('elapsed_seconds','cpu_seconds')}
        result['library']['memory_after']={key:envelope(s['library']['memory_after'][key] for s in group)
            for key in ('rss_bytes','peak_rss_bytes','private_commit_bytes')}
        result['executor']={}
        for mode in ('queue','lock'):
            selected=[next(e for e in s['executor']['results'] if e['mode']==mode) for s in group]
            workers=[r for e in selected for r in e['samples']]
            result['executor'][mode]={key:envelope(e[key] for e in selected)
                for key in ('idle_median_gap','gap_p50','gap_p95','gap_p99','gap_max')}
            result['executor'][mode]['worker']={key:envelope(r['worker'][key] for r in workers)
                for key in ('elapsed_seconds','queue_seconds','worker_seconds','worker_cpu_seconds')}
            result['executor'][mode]['lock_wait_seconds']=envelope(r['lock']['lock_wait_seconds'] for r in workers)
            result['executor'][mode]['settled_memory']={key:envelope(r['settled_process'][key] for r in workers)
                for key in ('rss_bytes','peak_rss_bytes','private_commit_bytes')}
        out.append(result)
    return {'batches':out,'deterministic_gates':'PASS: 100 versus 200 event reads, balanced directory lifetime, unchanged originals/state, identical full library output hash',
        'physical_io':None,'limitations':['Warm Windows filesystem and native-directory seam, not Linux/HAOS',
            'Replay has 3 nested repetitions per process; these are not 15 independent processes',
            'Windows thread/process CPU timer quantization can exceed elapsed on a short sample',
            'Only two drained rounds per executor mode, not long-duration leak acceptance']}

def outcomes(directory):
    result=[]
    for path in sorted(directory.glob('*.xml')):
        tree=ET.parse(path);suites=list(tree.getroot().iter('testsuite'))
        row={'file':path.name,**{k:sum(int(s.get(k,0)) for s in suites) for k in ('tests','failures','errors','skipped')}}
        row['raw_summary']=[]
        log=path.with_suffix('.log')
        if log.exists():
            row['raw_summary']=[line for line in log.read_text(encoding='utf-8-sig').splitlines()
                if (' passed' in line or ' failed' in line or 'no tests ran' in line) and not line.startswith(('FAILED','ERROR'))][-2:]
        row['unsuccessful']=[{'module':c.get('classname'),'test':c.get('name')}
            for c in tree.getroot().iter('testcase') if c.find('failure') is not None or c.find('error') is not None]
        result.append(row)
    return result

def preserved(base):
    rows=[]
    for line in (base/'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
        digest,name=line.split(None,1);path=base/name.strip()
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest.lower()==actual,(base.name,name)
        rows.append({'name':name.strip(),'sha256':actual})
    return rows

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--evidence',type=Path,default=ROOT/'dist/fpa-startup-03');args=parser.parse_args()
    data=json.loads((args.evidence/'repeatability.json').read_text(encoding='utf-8-sig'))
    result={'measurements':measurements(data),'runs':outcomes(args.evidence),
        'original_investigation':preserved(ROOT.parents[1]/'tools/fpa_startup_performance_20261129'),
        'startup02_evidence':preserved(ROOT.parent/'fpa-startup-02/dist/fpa-startup-02')}
    vendor=ROOT/'custom_components/fuel_prices_atlas/_vendor/fuelpricesau'
    library=ROOT.parent/'fpa-startup-03-library/src/fuelpricesau'
    provenance=json.loads((ROOT/'custom_components/fuel_prices_atlas/LIBRARY_PROVENANCE_STARTUP02.json').read_text())
    rows=[]
    for item in provenance['files']:
        relative=item['path'];a=hashlib.sha256((vendor/relative).read_bytes()).hexdigest()
        b=hashlib.sha256((library/relative).read_bytes()).hexdigest()
        assert a==b==item['sha256'];rows.append({'path':relative,'sha256':a})
    result['vendoring']={'runtime_library_pin':provenance['source_commit'],'matched_files':len(rows),'files':rows}
    print(json.dumps(result,indent=2))

if __name__=='__main__':main()
