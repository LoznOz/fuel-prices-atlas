"""One protected synchronous replay consumption, never a persistent state memo."""
import asyncio
from contextlib import contextmanager
from datetime import UTC,datetime,timedelta
import json
from pathlib import Path
from threading import Event,Thread
import pytest
from custom_components.fuel_prices_atlas import routine_storage as r
from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory

NOW=datetime(2026,11,26,tzinfo=UTC)

@pytest.fixture
def directory(tmp_path,monkeypatch):
    class Counted(DiskDirectory):
        reads=[];depth=0;closed=0
        def read(self,name):self.reads.append(name);return super().read(name)
        @contextmanager
        def locked(self):
            with super().locked():
                type(self).depth+=1
                try:yield
                finally:type(self).depth-=1
        def close(self):type(self).closed+=1
    monkeypatch.setattr(r,'PrivateDirectory',Counted)
    return tmp_path/'VIC',Counted

def open_store(path,**kw):return r.Store(path,'VIC','account','connection',64,**kw)

def populate(path,count=12):
    store=open_store(path,create=True)
    for index in range(count):store._append('resume',NOW+timedelta(seconds=index))
    store.close()

def test_single_replay_same_state_half_event_reads_and_no_write(directory):
    path,cls=directory;populate(path)
    before={str(p.relative_to(path)):p.read_bytes() for p in path.rglob('*') if p.is_file()}
    cls.reads.clear();baseline=open_store(path);expected=baseline.state();baseline.close()
    baseline_reads=sum(n.startswith('e-') for n in cls.reads);cls.reads.clear();seen=[]
    def load(store,state):
        assert cls.depth==1
        assert store.origin['account']=='account' and store.origin['connection']=='connection'
        seen.append(state)
        assert store.load_cache(state=state) is None
    candidate=open_store(path,_initial_load=load)
    assert seen==[expected]
    assert sum(n.startswith('e-') for n in cls.reads)==baseline_reads//2==12
    assert {str(p.relative_to(path)):p.read_bytes() for p in path.rglob('*') if p.is_file()}==before
    # Nothing is reusable after returning: a later state read replays all events.
    cls.reads.clear();assert candidate.state()==expected
    assert sum(n.startswith('e-') for n in cls.reads)==12
    candidate.close()

@pytest.mark.parametrize('change',['append','corrupt','missing','replace','owner'])
def test_subsequent_change_never_reuses_replay(directory,change):
    path,cls=directory;populate(path,2)
    store=open_store(path,_initial_load=lambda store,state:None)
    file=path/NOW.date().isoformat()/'e-000000002.json'
    if change=='append':
        store._append('resume',NOW+timedelta(seconds=3));assert len(store.state()['events'])==3
    elif change=='owner':
        origin=json.loads((path/'origin.json').read_bytes());origin['account']='other'
        (path/'origin.json').write_bytes(r.encode(origin))
        with pytest.raises(r.StorageError):open_store(path,_initial_load=lambda *a:pytest.fail('unverified owner'))
    else:
        if change=='missing':file.unlink()
        else:file.write_bytes(b'{bad' if change=='corrupt' else r.encode({'schema':'fpa.routine.event.v1','previous':'changed','payload':{}}))
        if change=='missing':assert len(store.state()['events'])==1  # Existing scanner has no trusted tail after restart.
        else:
            with pytest.raises(r.StorageError):store.state()
    store.close()

@pytest.mark.parametrize('error',[ValueError,asyncio.CancelledError])
def test_callback_failure_closes_store_and_restart_revalidates(directory,error):
    path,cls=directory;populate(path);closed=cls.closed
    def fail(*a):raise error()
    with pytest.raises(error):open_store(path,_initial_load=fail)
    assert cls.closed>closed and cls.depth==0
    cls.reads.clear();other=open_store(path,_initial_load=lambda *a:None)
    assert sum(n.startswith('e-') for n in cls.reads)==12
    other.close()

def test_pending_unknown_and_accounting_preserved(directory):
    path,cls=directory;store=open_store(path,create=True)
    request=store.reserve('prices',NOW,timedelta(seconds=60));store.handoff(request,NOW)
    expected=store.state();charges=store._charges(expected['events']);store.close();seen=[]
    current=open_store(path,_initial_load=lambda store,state:seen.append(state))
    assert seen==[expected] and seen[0]['pending'] and request in seen[0]['handoffs']
    assert current._charges(seen[0]['events'])==charges
    with pytest.raises(r.BudgetHold):current.reserve('prices',NOW+timedelta(seconds=61),timedelta(seconds=60))
    current.close()

def test_competing_writer_cannot_enter_during_consumption(directory):
    path,cls=directory;populate(path);attempt=Event();finished=Event();threads=[]
    def consume(store,state):
        def writer():
            attempt.set();other=open_store(path);other._append('resume',NOW+timedelta(minutes=1));other.close();finished.set()
        thread=Thread(target=writer);threads.append(thread);thread.start()
        assert attempt.wait(1) and not finished.wait(.03)
        assert len(state['events'])==12
    current=open_store(path,_initial_load=consume)
    for thread in threads:thread.join(2);assert not thread.is_alive()
    assert finished.is_set() and len(current.state()['events'])==13
    current.close()
