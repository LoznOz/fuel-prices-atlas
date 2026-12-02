"""Private, synchronous validation reuse. Never a persisted trust assertion.

Only bytes-in admission operations open a scope. Frozen parsed objects are
minted by their decoder inside that scope; caller-created objects never gain
identity trust. Repeated receipt digests use exact typed field values, while
policy and relational validation always runs. No eligibility or rights cache.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from functools import wraps
from enum import Enum
from inspect import iscoroutinefunction
import asyncio
from threading import get_ident

_CURRENT=ContextVar('fpa_validation_generation',default=None)
_SCALAR_TYPES=(str,int,bool,type(None),bytes)


def _owner():
    try:task=asyncio.current_task()
    except RuntimeError:task=None
    return get_ident(),task


class _Context:
    def __init__(self):
        self.owner=_owner();self.active=True
        self.parsed={};self.prepared={};self.receipts={}

    def clear(self):
        self.active=False
        self.parsed.clear();self.prepared.clear();self.receipts.clear()


def _current():
    value=_CURRENT.get()
    return value if value is not None and value.active and value.owner==_owner() else None


@contextmanager
def _generation():
    existing=_current()
    if existing is not None:
        try:yield
        except BaseException:
            existing.clear()
            raise
        return
    value=_Context();token=_CURRENT.set(value)
    try:yield
    finally:
        value.clear();_CURRENT.reset(token)


def generation(function):
    """Join only an existing synchronous operation owned by this thread/task."""
    if iscoroutinefunction(function):raise TypeError('Validation scope must be synchronous')
    @wraps(function)
    def run(*args,**kwargs):
        with _generation():return function(*args,**kwargs)
    return run


def _atom(value):
    # Equality must preserve Decimal representation and datetime serialization;
    # ordinary tuple equality would conflate int/bool and Decimal trailing zeros.
    kind=type(value)
    # Exact built-in types cannot also be Enum instances. Most receipt fields
    # take this branch; preserve Enum subclass handling and typed signatures.
    if kind is str or kind is int or kind is bool or kind is bytes or value is None:return kind,value
    if kind is Decimal:return kind,value.as_tuple()
    if kind is datetime:return kind,value.isoformat()
    if kind is tuple:return kind,tuple(_atom(v) for v in value)
    if isinstance(value,Enum):return kind,_atom(value.value)
    # Preserve the historical fallback for other caller-defined types, including
    # their metaclass equality semantics, after the Enum branch.
    if kind in _SCALAR_TYPES:return kind,value
    raise TypeError('Non-immutable validation input')


def parsed(decoder,body,acquisition):
    context=_current()
    if context is None:return decoder(body,acquisition)
    # Acquisition __post_init__/validate is not replaced by a digest assertion.
    acquisition.validate()
    key=(decoder,_atom(body),type(acquisition),tuple((f.name,_atom(getattr(acquisition,f.name))) for f in fields(acquisition)))
    if key not in context.parsed:context.parsed[key]=decoder(body,acquisition)
    return context.parsed[key]


def prepared(builder,source,*,stations,types,brands=None):
    context=_current()
    if context is None:return builder(source,stations=stations,types=types,brands=brands)
    docs=(source,stations,types)+((brands,) if brands is not None else ())
    # Only decoder-minted immutable documents can reuse candidate preparation.
    # Other inputs take the complete original provenance comparison path.
    known={id(value):value for value in context.parsed.values()}
    if any(known.get(id(d)) is not d for d in docs):
        return builder(source,stations=stations,types=types,brands=brands)
    key=(builder,tuple(id(d) for d in docs))
    if key not in context.prepared:
        context.prepared[key]=builder(source,stations=stations,types=types,brands=brands)
    return context.prepared[key]


def receipt_digest(receipt,values,digest):
    context=_current()
    if context is None:return digest(values)
    signature=tuple((name,_atom(value)) for name,value in values.items())
    key=id(receipt);old=context.receipts.get(key)
    if old is not None and old[0] is receipt and old[1]==signature:return old[2]
    result=digest(values)
    context.receipts[key]=(receipt,signature,result)
    if len(context.receipts)>64:context.receipts.pop(next(iter(context.receipts)))
    return result
