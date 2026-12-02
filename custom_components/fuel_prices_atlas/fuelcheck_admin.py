"""Local private-cache initialization/import only. No HTTP or credential input.

Run from the HA configuration directory using its Python environment. This tool
does not configure a connection, enable acquisition, repair quota or migrate v1.
"""
import argparse
from datetime import datetime,timedelta
import json,zipfile
from pathlib import Path
from .fuelcheck_storage import Store,adapter,provider,decode
from .fuelcheck_runtime import DisabledSession

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation',choices=('init','import'))
    parser.add_argument('--directory',required=True)
    parser.add_argument('--budget-file')
    parser.add_argument('--body-file');parser.add_argument('--reference-file')
    args=parser.parse_args()
    if args.operation=='init':
        if not args.budget_file or args.body_file or args.reference_file:parser.error('init requires only a non-secret budget file')
        data=decode(Path(args.budget_file).read_bytes())
        if set(data)!={'account_reference','period_start','period_end','confirmed_remaining','authorization_limit'}:raise ValueError('invalid_budget_input')
        budget=provider.Budget(data['account_reference'],datetime.fromisoformat(data['period_start']),datetime.fromisoformat(data['period_end']),data['confirmed_remaining'],data['authorization_limit'])
        store=Store(args.directory,create=True)
        try:store.ledger(budget)
        finally:store.close()
    else:
        if not args.body_file or not args.reference_file or args.budget_file:parser.error('import requires body and original reference evidence')
        path=Path(args.body_file);reference=decode(Path(args.reference_file).read_bytes())
        if path.suffix.lower()=='.zip':
            with zipfile.ZipFile(path) as archive:
                members=archive.infolist()
                if len(members)!=1 or members[0].is_dir() or members[0].file_size>32*1024*1024:raise ValueError('invalid_private_archive')
                raw=archive.read(members[0])
        else:
            if path.stat().st_size>32*1024*1024:raise ValueError('private_body_limit')
            raw=path.read_bytes()
        acquisition=adapter.Acquisition(reference['selector'],reference['body_sha256'],
            datetime.fromisoformat(reference['started_at']) if reference['started_at'] else None,
            datetime.fromisoformat(reference['finished_at']) if reference['finished_at'] else None,reference['evidence'])
        dataset=adapter.restore(reference,original_raw=raw,original_acquisition=acquisition)
        store=Store(args.directory)
        try:
            store.ledger() # Verify original budget and all existing reservations.
            scheduler=provider.FullScheduler(DisabledSession(),intervals={'NSW':timedelta(hours=6),'TAS':timedelta(hours=6)})
            if store.restore(scheduler):raise ValueError('unpublished_acquisition_requires_manual_review')
            scheduler.datasets[acquisition.selector]=dataset
            scheduler.status[acquisition.selector]='retained_snapshot'
            store.save(scheduler)
        finally:store.close()
    print('Private cache operation completed; no credential or provider operation performed')
if __name__=='__main__':main()
