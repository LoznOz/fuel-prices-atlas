"""Only fixed-schema synthetic measurements/hashes leave the private test home."""
import argparse
from hashlib import sha256
import json
import re
from pathlib import Path

def resources(value):
    result={k:v for k,v in value.items() if k in ('process_cpu_seconds','peak_rss_bytes','rss_bytes')
        and type(v) in (float,int) and v>=0}
    result['kernel_io']={k:v for k,v in value.get('kernel_io',{}).items() if k in
        ('rchar','wchar','syscr','syscw','read_bytes','write_bytes','cancelled_write_bytes') and type(v) is int and v>=0}
    return result

def export(source,destination,commit):
    source=Path(source);destination=Path(destination)
    assert len(commit)==40 and all(c in '0123456789abcdef' for c in commit)
    assert not destination.exists();destination.mkdir(parents=True)
    report=source/'native-review.json'
    result={'source_commit':commit,'status':'FAIL','scope':'uncompleted native run; no acceptance',
        'evidence_complete':False}
    if report.is_file():
        value=json.loads(report.read_text())
        assert value['status']=='PASS' and value['role'] in ('atlas','library')
        # These fields contain only runtime/version strings, counts, measurements
        # and hashes authored by the coordinator, never Core config or logs.
        result.update({key:value[key] for key in ('status','role','python','kernel','machine','network','limitations')})
        result['report_sha256']=sha256(report.read_bytes()).hexdigest()
        result['evidence_complete']=True
        result['scope']='completed native '+value['role']+' verification; physical HAOS excluded'
        versions=value.get('runtime_versions',{})
        assert all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*',name) and
            re.fullmatch(r'[A-Za-z0-9_.+!-]+',version) for name,version in versions.items())
        result['runtime_versions']=versions
        if type(value.get('logical_cpus')) is int:result['logical_cpus']=value['logical_cpus']
        result['measurements']=[]
        for row in value['facts']:
            observation={k:row[k] for k in ('elapsed_seconds','reload_cycles','registered_entities','heartbeat_max_seconds','tests','subtests',
                'provider_cohort_restored','active_restore_cancellation_proven','instrumented_acquisition_dispatches')
                if k in row and type(row[k]) in (bool,int,float)}
            if row.get('mode') in ('boot','restart','reload','cancel'):observation['mode']=row['mode']
            for key in ('collection_sha256','fixture_sha256','code_sha256'):
                digest=row.get(key,'')
                if len(digest)==64 and all(c in '0123456789abcdef' for c in digest):observation[key]=digest
            for key in ('before','after'):
                if key in row:observation[key]=resources(row[key])
            result['measurements'].append(observation)
    (destination/'review.json').write_text(json.dumps(result,indent=2))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True)
    p.add_argument('--destination',type=Path,required=True);p.add_argument('--commit',required=True)
    a=p.parse_args();export(a.source,a.destination,a.commit)
