"""Compare memory-only observer CPU/time and actual formatted log bytes."""
import argparse
import json
import logging
from pathlib import Path
import statistics
import subprocess
import time
import types

ROOT=Path(__file__).resolve().parents[2]
REL='custom_components/fuel_prices_atlas/startup_observer.py'
parser=argparse.ArgumentParser();parser.add_argument('--baseline',default='8da0ae6')
args=parser.parse_args()
class Sink(logging.Handler):
    def __init__(self):super().__init__();self.bytes=0;self.records=0
    def emit(self,record):self.bytes+=len(record.getMessage().encode());self.records+=1

results={}
for name,source in [('baseline',subprocess.check_output(['git','show',f'{args.baseline}:{REL}'],cwd=ROOT).decode()),
                    ('candidate',(ROOT/REL).read_text())]:
    module=types.ModuleType('synthetic_observer_'+name)
    exec(compile(source,str(ROOT/REL),'exec'),module.__dict__)
    logger=module.LOGGER;logger.propagate=False;logger.setLevel(logging.INFO)
    sink=Sink();logger.addHandler(sink)
    obs=module.Observer(slow=1000000);obs.stop.set();obs.thread.join()
    root=obs.begin('component');start=time.perf_counter();cpu=time.process_time()
    for _ in range(25):
        parent=obs.begin('routine_provider_restore',parent=root,provider='VIC')
        leaf=obs.begin('routine_load',parent=parent)
        obs.active[leaf]['started']-=21;obs.active[parent]['started']-=21;obs.slow=20
        obs.finish(leaf);obs.finish(parent)
    obs.finish(root)
    facts=dict(records=sink.records,utf8_bytes=sink.bytes,wall_seconds=time.perf_counter()-start,
               cpu_seconds=time.process_time()-cpu)
    logger.removeHandler(sink);logger.setLevel(logging.CRITICAL)
    runs=[]
    for _ in range(5):
        obs=module.Observer(slow=1000000);obs.stop.set();obs.thread.join();root=obs.begin('component')
        start=time.perf_counter();cpu=time.process_time()
        for _ in range(5000):
            number=obs.begin('routine_load',parent=root,provider='VIC');obs.finish(number)
        obs.finish(root);runs.append(dict(wall=time.perf_counter()-start,cpu=time.process_time()-cpu))
    facts['fast_5000_stage_runs']=runs
    facts['median_wall_seconds']=statistics.median(r['wall'] for r in runs)
    # Deterministic queued-check/worker-start interleaving. Baseline used to
    # remove an already observed worker as start-unobserved. No real job or I/O.
    obs=module.Observer(slow=1000000);obs.stop.set();obs.thread.join()
    root=obs.begin('component');worker=obs.begin('executor',parent=root,kind='executor')
    original=obs.finish
    def raced(number,*values,**kwargs):
        if number==worker and kwargs.get('outcome')=='await_cancelled_start_unobserved':obs.worker_start(worker)
        return original(number,*values,**kwargs)
    obs.finish=raced;obs.cancelled_await(worker)
    facts['worker_start_race']={'running_worker_remains_observable':worker in obs.active,
        'premature_unknown_outcomes':sum(e.get('id')==worker and e.get('outcome')=='await_cancelled_start_unobserved' for e in obs.history)}
    obs.finish(worker);obs.finish(root)
    results[name]=facts
print(json.dumps(dict(scope='memory-only identical 25 slow pairs; 5000-stage fast overhead, five samples; no disk handler',results=results),indent=2))
