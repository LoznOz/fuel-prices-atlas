"""Immutable provider-neutral JSON evidence for opt-in bytes-in adapters.

No IO or interpretation. Existing provider adapters are deliberately unchanged.
"""
from dataclasses import dataclass,field,fields,is_dataclass
from decimal import Decimal
import json

MAX_BODY=32*1024*1024

def value(v):
    if type(v) not in (type(None),bool,int,str,Decimal,Object,Array):raise ValueError('Unsupported source value')
    if type(v) is Decimal and not v.is_finite():raise ValueError('Nonfinite source value')

@dataclass(frozen=True,slots=True)
class Field:
    present:bool
    value:object=field(default=None,repr=False)
    def __post_init__(self):
        if type(self.present) is not bool or (not self.present and self.value is not None):raise ValueError('Invalid source presence')
        value(self.value)

@dataclass(frozen=True,slots=True)
class Object:
    members:tuple=field(repr=False)
    def __post_init__(self):
        if type(self.members) is not tuple or any(type(p) is not tuple or len(p)!=2 or type(p[0]) is not str for p in self.members):
            raise ValueError('Invalid immutable object')
        if len({p[0] for p in self.members})!=len(self.members):raise ValueError('Duplicate source member')
        for _,v in self.members:value(v)
    def get(self,key):
        for k,v in self.members:
            if k==key:return Field(True,v)
        return Field(False)
    def keys(self):return frozenset(k for k,_ in self.members)

@dataclass(frozen=True,slots=True)
class Array:
    values:tuple=field(repr=False)
    def __post_init__(self):
        if type(self.values) is not tuple:raise ValueError('Invalid immutable array')
        for v in self.values:value(v)

def freeze(v):
    if type(v) is dict:return Object(tuple((k,freeze(x)) for k,x in v.items()))
    if type(v) is list:return Array(tuple(freeze(x) for x in v))
    value(v);return v

def same(a,b):
    if type(a) is not type(b):return False
    if type(a) is Decimal:return a.as_tuple()==b.as_tuple()
    if type(a) is tuple:return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if is_dataclass(a):return all(same(getattr(a,f.name),getattr(b,f.name)) for f in fields(a))
    return a==b

def parse(body):
    if type(body) is not bytes or not 0<len(body)<=MAX_BODY:raise ValueError('Invalid immutable body')
    text=body.decode('utf-8-sig');depth=0;quoted=escaped=False
    for c in text:
        if quoted:
            if escaped:escaped=False
            elif c=='\\':escaped=True
            elif c=='"':quoted=False
        elif c=='"':quoted=True
        elif c in '[{':
            depth+=1
            if depth>64:raise ValueError('Source nesting bound exceeded')
        elif c in ']}':depth-=1
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError('Duplicate source member')
            result[k]=v
        return result
    def invalid(_):raise ValueError('Nonfinite JSON token')
    return freeze(json.loads(text,parse_float=Decimal,object_pairs_hook=pairs,parse_constant=invalid))
