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
