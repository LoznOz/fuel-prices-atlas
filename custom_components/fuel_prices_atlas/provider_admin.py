"""Local non-secret initialization/import only. Contains no HTTP or credential input."""
import argparse
from pathlib import Path
from .provider_storage import Store,Grant
from .fuelcheck_storage import decode
from . import provider_snapshots as sources

def main(argv=None):
    parser=argparse.ArgumentParser(description='FPA private provider evidence; no network')
    parser.add_argument('action',choices=('init','import'))
    parser.add_argument('--directory',required=True)
    parser.add_argument('--provider',choices=sources.PROVIDERS,required=True)
    parser.add_argument('--grant-file')
    parser.add_argument('--manifest-file')
    args=parser.parse_args(argv)
    store=None
    try:
        if args.action=='init':
            if not args.grant_file or args.manifest_file:raise ValueError()
            grant=Grant.restore(decode(Path(args.grant_file).read_bytes()))
            store=Store(args.directory,args.provider,create=True,grant=grant)
        else:
            if not args.manifest_file or args.grant_file:raise ValueError()
            store=Store(args.directory,args.provider);state=store.restore()
            if state['requires_review']:raise ValueError()
            manifest=decode(Path(args.manifest_file).read_bytes())
            if type(manifest) is not dict or set(manifest)!={'schema','provider','documents'} or manifest['schema']!='fpa.provider.import.v1' or manifest['provider']!=args.provider:raise ValueError()
            docs=[]
            for record in manifest['documents']:
                if type(record) is not dict or set(record)!={'body_file','envelope'}:raise ValueError()
                a=sources.Envelope.restore(record['envelope']);docs.append(sources.Document(Path(record['body_file']).read_bytes(),a))
            sources.build(args.provider,tuple(docs)) # all admission/shape checks before publication
            store.save(tuple(docs),status='retained_snapshot')
        print('Private provider operation complete; no network or credential access')
        return 0
    except Exception:
        print('Private provider operation refused; originals retained; review local evidence')
        return 1
    finally:
        if store is not None:store.close()

if __name__=='__main__':raise SystemExit(main())
