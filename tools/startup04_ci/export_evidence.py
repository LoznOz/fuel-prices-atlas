"""Only fixed-schema synthetic measurements/hashes leave the private test home."""
import argparse
from hashlib import sha256
import json
import math
import re
from pathlib import Path


def storage_batches(value):
    """Allow only fixed synthetic batch counts and finite timing numbers."""
    assert type(value) is list and len(value)==4
    result=[]
    for row,batch in zip(value,(8,16,32,64)):
        assert type(row) is dict and set(row)=={'batch','passes','unlinked','median_ms','max_ms','max_loop_delay_ms'}
        assert type(row['batch']) is int and row['batch']==batch
        assert type(row['passes']) is int and row['passes']==3
        assert type(row['unlinked']) is int and row['unlinked']==3*batch
        for key in ('median_ms','max_ms','max_loop_delay_ms'):
            assert type(row[key]) in (int,float) and math.isfinite(row[key]) and 0<=row[key]<=86400000
        assert row['median_ms']<=row['max_ms']
        result.append(dict(row))
    return result

def storage_combined(value):
    """Allow only the fixed combined synthetic fixture and timing numbers."""
    assert type(value) is dict and set(value)=={'body_files','event_files','elapsed_ms','max_loop_delay_ms','lock_wait_ms'}
    assert type(value['body_files']) is int and value['body_files']==32
    assert type(value['event_files']) is int and value['event_files']==32
    for key in ('elapsed_ms','max_loop_delay_ms','lock_wait_ms'):
        assert type(value[key]) in (int,float) and math.isfinite(value[key]) and 0<=value[key]<=86400000
    return dict(value)

def storage_broad_marker_hold(value):
    """Export only the fixed synthetic hold witness and bounded timing facts."""
    assert type(value) is dict and set(value)=={'passes','event_files','body_files','unlinked','elapsed_ms','max_loop_delay_ms'}
    assert all(type(value[key]) is int for key in ('passes','event_files','body_files','unlinked'))
    assert (value['passes'],value['event_files'],value['body_files'],value['unlinked'])==(2,32,32,0)
    for key in ('elapsed_ms','max_loop_delay_ms'):
        assert type(value[key]) in (int,float) and math.isfinite(value[key]) and 0<=value[key]<=86400000
    return dict(value)

def storage_large_queue(value):
    """Export only the fixed synthetic fixture and its bounded numeric facts."""
    assert type(value) is dict and set(value)=={'protected_roots','checkpoint_bytes','unlinked','elapsed_ms','max_loop_delay_ms','lock_wait_ms','python_peak_bytes'}
    assert type(value['protected_roots']) is int and value['protected_roots']==245000
    assert type(value['checkpoint_bytes']) is int and 30*1024*1024<=value['checkpoint_bytes']<=32*1024*1024
    assert type(value['unlinked']) is int and value['unlinked']==32
    assert type(value['python_peak_bytes']) is int and 0<=value['python_peak_bytes']<=16*1024**3
    for key in ('elapsed_ms','max_loop_delay_ms','lock_wait_ms'):
        assert type(value[key]) in (int,float) and math.isfinite(value[key]) and 0<=value[key]<=86400000
    return dict(value)

def storage_large_queue_untraced(value):
    assert type(value) is dict and 'python_peak_bytes' not in value
    checked=storage_large_queue(dict(value,python_peak_bytes=0))
    del checked['python_peak_bytes']
    return checked

def storage_sustained(value):
    """Allow only the fixed disposable sustained-backlog fixture and timings."""
    assert type(value) is dict and set(value)=={'batch','passes','unlinked','total_ms','max_ms','max_loop_delay_ms'}
    assert type(value['batch']) is int and value['batch']==32
    assert type(value['passes']) is int and value['passes']==16
    assert type(value['unlinked']) is int and value['unlinked']==512
    for key in ('total_ms','max_ms','max_loop_delay_ms'):
        assert type(value[key]) in (int,float) and math.isfinite(value[key]) and 0<=value[key]<=86400000
    assert value['max_ms']<=value['total_ms']
    return dict(value)

def storage_inventory_workload(value):
    """Export only finite metrics for the fixed synthetic metadata fixture."""
    assert type(value) is dict and set(value)=={'files','slices','elapsed_ms','max_slice_ms','max_loop_delay_ms','max_io_wait_ms','python_peak_bytes'}
    assert type(value['files']) is int and value['files']==14000
    assert type(value['slices']) is int and 55<=value['slices']<=14010
    assert type(value['python_peak_bytes']) is int and 0<=value['python_peak_bytes']<=16*1024**3
    for key in ('elapsed_ms','max_slice_ms','max_loop_delay_ms','max_io_wait_ms'):
        assert type(value[key]) in (int,float) and math.isfinite(value[key]) and 0<=value[key]<=86400000
    assert value['max_slice_ms']<=value['elapsed_ms']
    return dict(value)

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
            if 'storage_batch_measurements' in row:
                assert 'storage_batch_measurements' not in result
                result['storage_batch_measurements']=storage_batches(row['storage_batch_measurements'])
            if 'storage_legacy_event_batch_measurements' in row:
                assert 'storage_legacy_event_batch_measurements' not in result
                result['storage_legacy_event_batch_measurements']=storage_batches(row['storage_legacy_event_batch_measurements'])
            if 'storage_combined_measurement' in row:
                assert 'storage_combined_measurement' not in result
                result['storage_combined_measurement']=storage_combined(row['storage_combined_measurement'])
            if 'storage_broad_marker_hold' in row:
                assert 'storage_broad_marker_hold' not in result
                result['storage_broad_marker_hold']=storage_broad_marker_hold(row['storage_broad_marker_hold'])
            if 'storage_large_queue_measurement' in row:
                assert 'storage_large_queue_measurement' not in result
                result['storage_large_queue_measurement']=storage_large_queue(row['storage_large_queue_measurement'])
            if 'storage_large_queue_untraced_measurement' in row:
                assert 'storage_large_queue_untraced_measurement' not in result
                result['storage_large_queue_untraced_measurement']=storage_large_queue_untraced(row['storage_large_queue_untraced_measurement'])
            if 'storage_sustained_measurement' in row:
                assert 'storage_sustained_measurement' not in result
                result['storage_sustained_measurement']=storage_sustained(row['storage_sustained_measurement'])
            if 'storage_inventory_measurement' in row:
                assert 'storage_inventory_measurement' not in result
                result['storage_inventory_measurement']=storage_inventory_workload(row['storage_inventory_measurement'])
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
