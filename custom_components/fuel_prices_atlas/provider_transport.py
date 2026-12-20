"""HA wiring for the library-owned QLD/VIC/WA transport.

This pilot retains host compliance, documents, durable stores and lifecycle.
Protocol behaviour has one implementation in the independently maintained library.
FuelCheck's existing single-dispatch facade is unchanged.
"""
from .startup_observer import request_boundary, acquisition
from . import provider_snapshots as sources
from . import provider_compliance as compliance
from .core_bridge import core_module
from .routine_storage import BudgetHold

transport=core_module('provider_transport')
AcquisitionError=transport.AcquisitionError
ORIGINS=transport.ORIGINS
PATHS=transport.PATHS
FIELDS=transport.FIELDS
request_definition=transport.request_definition
minimum_gap=transport.minimum_gap
retry_after=transport.retry_after
credentials=transport.credentials

class OneDispatchSession:
    """Public session facade: native client's existing reservation stays sole owner."""
    def __init__(self,session,*,provider=None,legacy_compliance_guard=None):
        self.session=session;self.provider=provider;self._legacy_compliance_guard=legacy_compliance_guard
    def request(self,*args,**kwargs):
        if self.provider is not None:
            compliance.require_legacy_transport_guard(self.provider,self._legacy_compliance_guard)
        called=False
        async def once(request,handler):
            nonlocal called
            if called:raise AcquisitionError('acquisition_failed')
            if self.provider is not None:
                compliance.require_legacy_transport_guard(self.provider,self._legacy_compliance_guard)
            called=True
            return await handler(request)
        request_boundary(self.session)
        return self.session.request(*args,**kwargs,middlewares=(once,))
    def get(self,*args,**kwargs):return self.request('GET',*args,**kwargs)

class Client(transport.Client):
    """Wire existing HA-owned capabilities without implementing provider protocol."""
    def __init__(self,*args,legacy_compliance_guard=None,**kwargs):
        self._legacy_compliance_guard=legacy_compliance_guard
        super().__init__(*args,**kwargs,check_compliance=self._check_compliance,
            document_factory=self._make_document,validate_document=self._validate_document,
            passthrough_errors=(BudgetHold,),observer=self._host_observer)

    def _check_compliance(self):
        pid=compliance.binding(self.provider)
        if pid is not None:
            compliance.require(pid,getattr(self.store,'compliance_controls',None),action='acquire',
                status=self.store.restore()['status'],now=self.clock())
        else:
            try:compliance.require_legacy_transport_guard(self.provider,self._legacy_compliance_guard)
            except compliance.ComplianceError as error:
                raise AcquisitionError('not_authorized') from error

    def _make_document(self,operation,raw,started,finished):
        return sources.Document(raw,sources.Envelope(self.provider,operation,
            sources.sha(raw),started,finished,'trusted_transport'))

    def _validate_document(self,document):
        sources.build('WA',(document,))

    @staticmethod
    def _host_observer(event,session):
        if event=='request_boundary':request_boundary(session)
        else:acquisition(kind=event)
