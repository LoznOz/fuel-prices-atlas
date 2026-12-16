"""Permanent ARCH-01 conformance checks in the existing verification lane."""
import ast
from contextlib import asynccontextmanager
from datetime import UTC,datetime
from pathlib import Path
from types import SimpleNamespace
import asyncio

import pytest
from custom_components.fuel_prices_atlas import provider_transport as adapter,routine_storage
from custom_components.fuel_prices_atlas.routine_runtime import ObservedSession
from tools.fpa_vic_station_drift.disk_fixture import DiskDirectory

ROOT=Path(__file__).resolve().parents[2]
COMPONENT=ROOT/'custom_components/fuel_prices_atlas'


def conforms(source):
    tree=ast.parse(source)
    # The host may wire policy/documents and retain the FuelCheck facade. The
    # extracted request/client implementation must not quietly return here.
    forbidden={'ORIGINS','PATHS','FIELDS','OPERATIONS'}
    for node in ast.walk(tree):
        if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in {
            'acquire','request_definition','minimum_gap','retry_after','credentials'}:
            return False
        if isinstance(node,ast.Constant) and isinstance(node.value,str) and (
            node.value.startswith('https://') or node.value in {'Authorization','x-consumer-id','Retry-After'}):
            return False
        if isinstance(node,ast.Assign) and isinstance(node.value,(ast.Dict,ast.Tuple,ast.List)):
            if any(isinstance(t,ast.Name) and t.id in forbidden for t in node.targets):return False
    return True


def test_host_wires_single_library_transport_and_keeps_no_protocol():
    source=(COMPONENT/'provider_transport.py').read_text(encoding='utf-8')
    assert conforms(source)
    assert "core_module('provider_transport')" in source
    assert 'class Client(transport.Client)' in source


@pytest.mark.parametrize('recurrence',[
    '\ndef request_definition(provider,operation):return None\n',
    '\nORIGINS={"QLD":"https://example.invalid"}\n',
    '\nasync def acquire(self,operation):pass\n'])
def test_conformance_rejects_protocol_recurrence(recurrence):
    assert not conforms((COMPONENT/'provider_transport.py').read_text(encoding='utf-8')+recurrence)


def test_library_has_no_integration_dependency_including_lazy_imports():
    from tools.engineering.import_gate import inventory
    _,violations=inventory(COMPONENT/'_vendor')
    assert not violations


def test_legacy_reservation_reuses_verified_accounting_without_extra_replay(tmp_path,monkeypatch):
    monkeypatch.setattr(routine_storage,'PrivateDirectory',DiskDirectory)
    store=routine_storage.Store(tmp_path/'QLD','QLD','account','connection',1,create=True)
    original=store.scan
    scans=[]
    def observed_scan():
        scans.append(1)
        return original()
    monkeypatch.setattr(store,'scan',observed_scan)
    checks=[]
    def guard(operation,at,state,charges):
        checks.append((operation,len(state['pending']),len(charges)))
    store.dispatch_guard=guard
    try:
        now=datetime(2028,2,28,7,tzinfo=UTC)
        identity=store.reserve('prices',now,adapter.minimum_gap('QLD','prices'))
        assert identity==1 and len(scans)==2  # State check plus independent append verification.
        assert checks==[('prices',0,0)]
        with pytest.raises(routine_storage.BudgetHold):
            store.reserve('prices',now,adapter.minimum_gap('QLD','prices'))
        assert len(store.charges())==1
    finally:
        store.close()


@pytest.mark.parametrize('prior_replays',[False,True])
async def test_slow_accounting_consumes_request_budget_without_network(tmp_path,monkeypatch,prior_replays):
    """A deterministic scan-cost budget models the prior request-time replay."""
    from yarl import URL
    from custom_components.fuel_prices_atlas.routine_runtime import Host
    monkeypatch.setattr(routine_storage,'PrivateDirectory',DiskDirectory)
    monkeypatch.setattr(adapter.compliance,'require',lambda *a,**k:None)
    now=datetime(2028,2,28,7,tzinfo=UTC)
    store=routine_storage.Store(tmp_path/'QLD','QLD','account','connection',10,create=True)
    scan=store.scan;scan_calls=[];budget={'active':False,'remaining':9}
    def slow_scan():
        scan_calls.append(1)
        if budget['active']:
            budget['remaining']-=1
            if budget['remaining']<0:raise TimeoutError('synthetic request budget exhausted')
        return scan()
    monkeypatch.setattr(store,'scan',slow_scan)
    if prior_replays:
        def old_guard(*args):
            store.read_accounting();store.charges()
        store.dispatch_guard=old_guard
        def old_handoff(at):
            request=max(store.state()['pending'])
            store.handoff(request,at)
            return request
        store.handoff_latest=old_handoff
    async def io(fn,*args):return await asyncio.to_thread(fn,*args)
    host=SimpleNamespace(generations={'QLD':0},enabled=lambda p:True,stores={'QLD':store},
        io=io,clock=lambda:now,retry_after={},errors={},hass=SimpleNamespace(data={}),
        qld_accounting_failure=lambda *args:None)
    host.drained_io=Host.drained_io.__get__(host)
    class Wire:
        def request(self,method,url,*,middlewares,**kwargs):
            async def send(request):
                async def chunks(size):yield b'{"synthetic":true}'
                return SimpleNamespace(status=200,headers={'Content-Type':'application/json'},
                    content=SimpleNamespace(iter_chunked=chunks),close=lambda:None)
            async def call(index,request):
                if index==len(middlewares):return await send(request)
                return await middlewares[index](request,lambda value:call(index+1,value))
            @asynccontextmanager
            async def response():
                budget['active']=True
                try:
                    yield await call(0,SimpleNamespace(url=URL(url)))
                finally:
                    budget['active']=False
            return response()
    client=adapter.Client('QLD',ObservedSession(Wire(),host,'QLD'),store,
        {adapter.FIELDS['QLD'][0]:'synthetic-secret'},host.drained_io,clock=lambda:now,enabled=True)
    try:
        if prior_replays:
            with pytest.raises(adapter.AcquisitionError) as caught:
                await client.acquire('prices')
            assert caught.value.reason=='timeout'
        else:
            try:document=await client.acquire('prices')
            except adapter.AcquisitionError as error:
                pytest.fail(f'synthetic acquisition failed: {error.reason} at {error.stage}, status {error.http_status}; scans={len(scan_calls)}')
            assert document.body==b'{"synthetic":true}'
        assert len(store.charges())==1  # No retry or refund was introduced.
    finally:
        store.close()


async def test_populated_legacy_journal_slow_accounting_does_not_consume_network_budget(tmp_path,monkeypatch):
    """Use real journal replay with authored data and delayed local operations."""
    from yarl import URL
    from custom_components.fuel_prices_atlas.routine_runtime import Host,network_budget
    monkeypatch.setattr(routine_storage,'PrivateDirectory',DiskDirectory)
    monkeypatch.setattr(adapter.compliance,'require',lambda *a,**k:None)
    now=datetime(2028,2,28,7,tzinfo=UTC)
    store=routine_storage.Store(tmp_path/'QLD','QLD','account','connection',4000,create=True)
    day=store.path/now.date().isoformat();day.mkdir();previous=None
    for number in range(1,4097):
        raw=routine_storage.encode({'schema':'fpa.routine.event.v1','previous':previous,
            'payload':{'kind':'resume','at':now.isoformat()}})
        (day/f'e-{number:09d}.json').write_bytes(raw);previous=routine_storage.digest(raw)
    real_operation=network_budget.operation
    @asynccontextmanager
    async def scaled(seconds):
        assert seconds==30
        async with real_operation(0.20):yield
    monkeypatch.setattr(network_budget,'operation',scaled)
    async def io(fn,*args):
        await asyncio.sleep(0.25)  # Each local wait exceeds the scaled network budget.
        return await asyncio.to_thread(fn,*args)
    host=SimpleNamespace(generations={'QLD':0},enabled=lambda p:True,stores={'QLD':store},
        io=io,clock=lambda:now,retry_after={},errors={},hass=SimpleNamespace(data={}),
        qld_accounting_failure=lambda *args:None)
    host.drained_io=Host.drained_io.__get__(host)
    class Wire:
        def request(self,method,url,*,middlewares,**kwargs):
            async def send(request):
                async def chunks(size):yield b'{"synthetic":true}'
                return SimpleNamespace(status=200,headers={'Content-Type':'application/json'},
                    content=SimpleNamespace(iter_chunked=chunks),close=lambda:None)
            async def call(index,request):
                if index==len(middlewares):return await send(request)
                return await middlewares[index](request,lambda value:call(index+1,value))
            @asynccontextmanager
            async def response():yield await call(0,SimpleNamespace(url=URL(url)))
            return response()
    client=adapter.Client('QLD',ObservedSession(Wire(),host,'QLD'),store,
        {adapter.FIELDS['QLD'][0]:'synthetic-secret'},host.drained_io,clock=lambda:now,enabled=True)
    try:
        document=await client.acquire('prices')
        assert document.body==b'{"synthetic":true}'
        state,charges=store.read_accounting()
        assert len(charges)==1 and len(state['pending'])==1 and len(state['responses'])==1
        assert len(state['events'])==4099  # Original history plus reserve, handoff, response.
    finally:
        store.close()


@pytest.mark.parametrize('provider',['NSW','QLD','VIC','NT'])
async def test_observed_provider_accounting_is_outside_network_budget(provider):
    """Actual shared middleware retains handoff/response order for each path."""
    import aiohttp
    events=[]
    store=SimpleNamespace(handoff_latest=lambda at:(events.append('handoff') or 1),
        response=lambda *args:events.append('response'))
    async def io(fn,*args):
        await asyncio.sleep(0.16)
        return fn(*args)
    host=SimpleNamespace(generations={provider:0},enabled=lambda p:True,stores={provider:store},
        io=io,drained_io=io,clock=lambda:datetime(2028,2,28,7,tzinfo=UTC),retry_after={},
        errors={},hass=SimpleNamespace(data={}),nt_engine=SimpleNamespace(active=lambda:True),
        qld_accounting_failure=lambda *args:None)
    class Wire:
        @asynccontextmanager
        async def request(self,method,url,*,middlewares,**kwargs):
            async def send(request):
                events.append('network')
                return SimpleNamespace(status=200,headers={},close=lambda:None)
            response=await middlewares[-1](SimpleNamespace(),send)
            yield response
    session=ObservedSession(Wire(),host,provider)
    async with session.request('GET','https://synthetic.invalid',allow_redirects=False,
            timeout=aiohttp.ClientTimeout(total=0.10)) as response:
        assert response.status==200
    assert events==['handoff','network','response']


async def test_local_response_timeout_drains_before_releasing_request(monkeypatch):
    import aiohttp
    from custom_components.fuel_prices_atlas.routine_runtime import Host,network_budget
    monkeypatch.setattr(network_budget,'LOCAL_OPERATION_SECONDS',0.05)
    started=asyncio.Event();release=asyncio.Event();events=[]
    def handoff(at):events.append('handoff');return 1
    def response(*args):events.append('response_committed')
    store=SimpleNamespace(handoff_latest=handoff,response=response)
    async def io(fn,*args):
        if fn is response:
            started.set();await release.wait()
        return fn(*args)
    host=SimpleNamespace(generations={'QLD':0},enabled=lambda p:True,stores={'QLD':store},
        io=io,clock=lambda:datetime(2028,2,28,7,tzinfo=UTC),retry_after={},errors={},
        hass=SimpleNamespace(data={}),qld_accounting_failure=lambda *args:events.append('review'))
    host.drained_io=Host.drained_io.__get__(host)
    class Wire:
        @asynccontextmanager
        async def request(self,method,url,*,middlewares,**kwargs):
            async def send(request):
                events.append('network')
                return SimpleNamespace(status=200,headers={},close=lambda:events.append('closed'))
            yield await middlewares[-1](SimpleNamespace(),send)
    async def run():
        async with ObservedSession(Wire(),host,'QLD').request('GET','https://synthetic.invalid',
                allow_redirects=False,timeout=aiohttp.ClientTimeout(total=0.02)):
            pytest.fail('local timeout must not yield a response')
    task=asyncio.create_task(run());await started.wait();await asyncio.sleep(0.08)
    assert not task.done() and events==['handoff','network']
    release.set()
    with pytest.raises(network_budget.LocalOperationTimeout):await task
    assert events==['handoff','network','response_committed','review','closed']


async def test_network_timeout_keeps_handoff_without_inventing_response():
    import aiohttp
    events=[]
    store=SimpleNamespace(handoff_latest=lambda at:(events.append('handoff') or 1),
        response=lambda *args:events.append('response'))
    async def io(fn,*args):return fn(*args)
    host=SimpleNamespace(generations={'QLD':0},enabled=lambda p:True,stores={'QLD':store},
        io=io,drained_io=io,clock=lambda:datetime(2028,2,28,7,tzinfo=UTC),retry_after={},
        errors={},hass=SimpleNamespace(data={}),qld_accounting_failure=lambda *args:events.append('review'))
    class Wire:
        @asynccontextmanager
        async def request(self,method,url,*,middlewares,**kwargs):
            async def send(request):
                events.append('network');await asyncio.sleep(0.20)
                return SimpleNamespace(status=200,headers={},close=lambda:None)
            yield await middlewares[-1](SimpleNamespace(),send)
    with pytest.raises(TimeoutError):
        async with ObservedSession(Wire(),host,'QLD').request('GET','https://synthetic.invalid',
                allow_redirects=False,timeout=aiohttp.ClientTimeout(total=0.05)):
            pytest.fail('network timeout must not yield a response')
    assert events==['handoff','network']


@pytest.mark.parametrize('provider',['QLD','VIC'])
@pytest.mark.parametrize('case',['ok','401','stream','cancel','generation'])
async def test_real_host_adapter_and_observed_session_preserve_journal(provider,case,tmp_path,monkeypatch):
    from yarl import URL
    monkeypatch.setattr(routine_storage,'PrivateDirectory',DiskDirectory)
    checks=[]
    monkeypatch.setattr(adapter.compliance,'require',lambda *args,**kwargs:checks.append(kwargs.get('action')))
    now=datetime(2028,2,28,7,tzinfo=UTC);sent=[];retained=[];failures=[]
    store=routine_storage.Store(tmp_path/provider,provider,'account','connection',10,create=True)
    async def io(fn,*args):return fn(*args)
    host=SimpleNamespace(generations={provider:0},enabled=lambda p:True,stores={provider:store},
        io=io,drained_io=io,clock=lambda:now,retry_after={},errors={},hass=SimpleNamespace(data={}),
        qld_accounting_failure=lambda *args:None)
    class Wire:
        def request(self,method,url,*,middlewares,**kwargs):
            assert method=='GET' and kwargs['allow_redirects'] is False
            async def send(request):
                state=store.state()
                assert len(state['pending'])==len(state['handoffs'])==1
                sent.append(str(request.url))
                async def chunks(size):
                    if case=='stream':raise OSError('synthetic_interrupted_body')
                    if case=='cancel':raise asyncio.CancelledError()
                    yield b'{"synthetic": true}'
                return SimpleNamespace(status=401 if case=='401' else 200,
                    headers={'Content-Type':'application/json'},content=SimpleNamespace(iter_chunked=chunks))
            async def call(index,request):
                if index==len(middlewares):return await send(request)
                return await middlewares[index](request,lambda r:call(index+1,r))
            @asynccontextmanager
            async def response():yield await call(0,SimpleNamespace(url=URL(url)))
            return response()
    async def record(*args,**kwargs):pass
    async def fail(*args):failures.append(args)
    lifecycle=SimpleNamespace(request_id=None,record=record,fail=fail,
        retain_download=lambda doc:(retained.append(doc) or doc))
    async def persist(fn,*args):
        result=fn(*args)
        if case=='generation' and fn==store.reserve:host.generations[provider]+=1
        return result
    client=adapter.Client(provider,ObservedSession(Wire(),host,provider),store,
        {adapter.FIELDS[provider][0]:'synthetic-secret'},persist,clock=lambda:now,enabled=True)
    try:
        if case=='ok':
            document=await client.acquire('prices',lifecycle=lifecycle)
            assert type(document) is adapter.sources.Document
            assert document.body==b'{"synthetic": true}' and document.envelope.evidence=='trusted_transport'
        else:
            with pytest.raises(asyncio.CancelledError if case=='cancel' else adapter.AcquisitionError):
                await client.acquire('prices',lifecycle=lifecycle)
        state=store.state()
        assert sum(e['kind']=='reserve' for e in state['events'])==1
        assert len(sent)==(0 if case=='generation' else 1)
        assert len(retained)==(1 if case=='ok' else 0)
        assert checks.count('acquire')==(3 if case in ('401','stream','cancel','generation') else 4)
        assert len(state['responses'])==(0 if case=='generation' else 1)
        # Restart must retain the same charged, unresolved transaction; the
        # acquisition engine remains responsible for its eventual outcome.
        store.close()
        reopened=routine_storage.Store(tmp_path/provider,provider,'account','connection',10)
        try:assert reopened.state()==state
        finally:reopened.close()
    finally:store.close()
