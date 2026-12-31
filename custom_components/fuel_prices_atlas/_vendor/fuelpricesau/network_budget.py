"""Cumulative network deadline which excludes explicitly scoped local work.

The deadline remains finite across all network stages of one HTTP operation.
Local work can be suspended only by the owner of the durable operation; this
does not cancel a worker or confer request authority.
"""
import asyncio
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar

_current = ContextVar('fpa_network_budget', default=None)
LOCAL_OPERATION_SECONDS = 60


class LocalOperationTimeout(TimeoutError):
    """A local operation exceeded its deadline; it is not a network timeout."""


def _owns(budget):
    try:
        return budget is not None and budget.owner is asyncio.current_task()
    except RuntimeError:
        return False


class _Budget:
    def __init__(self, seconds, loop):
        self.timer = None
        self.loop = loop
        self.owner = asyncio.current_task()
        self.remaining = seconds
        self.depth = 0

    @contextmanager
    def local(self):
        if self.timer is None:
            yield
            return
        if self.depth == 0:
            deadline = self.timer.when()
            if deadline is None:
                raise RuntimeError('network_deadline_unavailable')
            self.remaining = max(0.0, deadline - self.loop.time())
            self.timer.reschedule(None)
        self.depth += 1
        try:
            yield
        finally:
            self.depth -= 1
            if self.depth == 0:
                self.timer.reschedule(self.loop.time() + self.remaining)


@asynccontextmanager
async def operation(seconds):
    """Use a shared budget across network stages and sequential HTTP requests."""
    budget = _current.get()
    if not _owns(budget):
        budget = None
    if budget is not None and budget.timer is not None:
        yield
        return
    token = None
    if budget is None:
        budget = _Budget(seconds, asyncio.get_running_loop())
        token = _current.set(budget)
    try:
        async with asyncio.timeout(budget.remaining) as timer:
            budget.timer = timer
            try:
                yield
            finally:
                deadline = timer.when()
                if deadline is not None:
                    budget.remaining = max(0.0, deadline - budget.loop.time())
                budget.timer = None
    finally:
        if token is not None:
            _current.reset(token)


@asynccontextmanager
async def acquisition(seconds):
    """Share one network budget across an explicitly composed acquisition."""
    current = _current.get()
    if _owns(current):
        yield
        return
    token = _current.set(_Budget(seconds, asyncio.get_running_loop()))
    try:
        yield
    finally:
        _current.reset(token)


@contextmanager
def local_work():
    """Exclude local accounting or validation from the active network budget."""
    budget = _current.get()
    if not _owns(budget):
        yield
    else:
        with budget.local():
            yield


async def local_io(awaitable):
    """Bound the wait; a shielded durable writer still drains on cancellation."""
    with local_work():
        timer = asyncio.timeout(LOCAL_OPERATION_SECONDS)
        try:
            async with timer:
                return await awaitable
        except TimeoutError as error:
            if timer.expired():
                raise LocalOperationTimeout('local_operation_timeout') from error
            raise


async def drain(awaitable):
    """Finish a local worker before returning cancellation to its owner."""
    task = asyncio.ensure_future(awaitable)
    cancelled = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            cancelled = error
        except Exception:
            if cancelled is None:
                raise
    if cancelled is not None:
        if not task.cancelled():
            task.exception()
        raise cancelled
    return task.result()


async def local_thread(function, *args):
    """Bound a local worker while draining it before cancellation is returned."""
    return await local_io(drain(asyncio.to_thread(function, *args)))


class Session:
    """Wrap an existing session without changing its connection or authority."""
    def __init__(self, session):
        self.session = session

    def request(self, *args, **kwargs):
        return self._select(self.session.request, *args, **kwargs)

    def get(self, *args, **kwargs):
        return self._select(self.session.get, *args, **kwargs)

    def _select(self, request, *args, **kwargs):
        import aiohttp
        timeout = kwargs.get('timeout')
        if not isinstance(timeout, aiohttp.ClientTimeout) or timeout.total is None or timeout.total <= 0:
            return request(*args, **kwargs)
        return self._request(request, *args, **kwargs)

    @asynccontextmanager
    async def _request(self, request, *args, **kwargs):
        import aiohttp
        import attr
        timeout = kwargs.get('timeout')
        if not isinstance(timeout, aiohttp.ClientTimeout) or timeout.total is None or timeout.total <= 0:
            async with request(*args, **kwargs) as response:
                yield response
            return
        seconds = timeout.total
        kwargs['timeout'] = attr.evolve(timeout, total=None)
        async with operation(seconds):
            async with request(*args, **kwargs) as response:
                yield response
