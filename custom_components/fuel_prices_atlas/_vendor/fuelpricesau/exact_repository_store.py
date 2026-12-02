"""Namespaced exact repository codec; explicit fields, no native payloads/HA."""
from dataclasses import fields
from datetime import datetime
from decimal import Decimal, InvalidOperation, localcontext
import json
import math
from pathlib import Path
import re

from .exact_prices import (PriceBasis, PriceProvenance, SourceField,
                           TimeMeaning, validate_exact_observation)
from .models import (CanonicalProduct, Coordinates, PriceObservation, ProviderProduct,
                     Station, TemporalClass)
from .repository import InMemoryRepository

SCHEMA = "fpa.exact_repository"
VERSION = 1
DECLARATION_VERSION = 2
V1_PROVENANCE_FIELDS = tuple(f.name for f in fields(PriceProvenance) if f.name not in ('declaration_receipt','admission_receipt'))


class ExactStoreError(ValueError):
    pass


def shape(value, names):
    if type(value) is not dict or set(value) != set(names):
        raise ExactStoreError("Invalid exact record shape")


def pack_decimal(value):
    if type(value) is not Decimal or not value.is_finite():
        raise ExactStoreError("Exact Decimal required")
    return {"type": "decimal", "text": str(value)}


def unpack_decimal(value):
    shape(value, ("type", "text"))
    if (value["type"] != "decimal" or type(value["text"]) is not str or
        re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?", value["text"]) is None):
        raise ExactStoreError("Invalid tagged Decimal")
    try:
        result = _decimal_token(value["text"])
        if not result.is_finite():
            raise ExactStoreError("Nonfinite exact amount")
        return result
    except (ValueError, ArithmeticError):
        raise ExactStoreError("Invalid Decimal text") from None


def _basis(value):
    if type(value) is not PriceBasis:
        raise ExactStoreError("Typed basis required")
    return {"currency": value.currency, "denominator_quantity": pack_decimal(value.denominator_quantity),
            "denominator_unit": value.denominator_unit}


def _read_basis(value):
    shape(value, ("currency", "denominator_quantity", "denominator_unit"))
    return PriceBasis(value["currency"], unpack_decimal(value["denominator_quantity"]), value["denominator_unit"])


def _stamp(value):
    if value is None:
        return None
    if type(value) is not datetime or value.utcoffset() is None:
        raise ExactStoreError("Aware timestamp required")
    return value.isoformat()


def read_stamp(value):
    if value is None:
        return None
    if type(value) is not str:
        raise ExactStoreError("Invalid timestamp")
    result = datetime.fromisoformat(value)
    if result.utcoffset() is None:
        raise ExactStoreError("Naive timestamp")
    return result


def _field(value):
    if type(value) is not SourceField:
        raise ExactStoreError("Typed source field required")
    return {"present": value.present, "value": value.value}


def _read_field(value):
    shape(value, ("present", "value"))
    return SourceField(value["present"], value["value"])


def _receipt(r):
    from .exact_declarations import ProviderDeclarationReceipt
    r.validate()
    result={}
    for f in fields(ProviderDeclarationReceipt):
        name=f.name;v=getattr(r,name)
        if name=='source_amount':v=({'type':'int','text':str(v)} if type(v) is int else pack_decimal(v))
        elif name in ('multiplier','denominator_quantity'):v=pack_decimal(v)
        elif name in ('retrieval_started_at','retrieval_finished_at'):v=_stamp(v)
        elif name=='source_snapshots':v=[list(p) for p in v]
        elif name in ('product_scope','record_path'):v=list(v)
        result[name]=v
    return result


def _read_receipt(value):
    from .exact_declarations import ProviderDeclarationReceipt
    shape(value,(f.name for f in fields(ProviderDeclarationReceipt)))
    kwargs=dict(value)
    for name in ('product_scope','record_path','source_snapshots'):
        if type(value[name]) is not list:raise ExactStoreError('Invalid declaration sequence')
        if name=='source_snapshots':
            if any(type(p) is not list for p in value[name]):raise ExactStoreError('Invalid declaration sources')
            kwargs[name]=tuple(tuple(p) for p in value[name])
        else:kwargs[name]=tuple(value[name])
    amount=value['source_amount']
    if type(amount) is dict and amount.get('type')=='int':
        shape(amount,('type','text'))
        if type(amount['text']) is not str or re.fullmatch(r'-?(?:0|[1-9][0-9]*)',amount['text']) is None:
            raise ExactStoreError('Invalid declaration integer')
        kwargs['source_amount']=int(amount['text'])
    else:kwargs['source_amount']=unpack_decimal(amount)
    for name in ('multiplier','denominator_quantity'):kwargs[name]=unpack_decimal(value[name])
    for name in ('retrieval_started_at','retrieval_finished_at'):kwargs[name]=read_stamp(value[name])
    return ProviderDeclarationReceipt(**kwargs)


def _provenance(p, version=VERSION):
    # Iteration is restricted to this closed Core-owned DTO; no payload/asdict.
    result = {}
    for name in V1_PROVENANCE_FIELDS:
        value = getattr(p, name)
        if name == "source_amount":
            result[name] = ({"type": "int", "text": str(Decimal(value))} if type(value) is int else pack_decimal(value))
        elif type(value) is SourceField:
            result[name] = _field(value)
        elif type(value) is PriceBasis:
            result[name] = _basis(value)
        elif name == "multiplier":
            result[name] = pack_decimal(value)
        elif name in ("source_instant", "retrieval_started_at", "retrieval_finished_at"):
            result[name] = _stamp(value)
        elif name == "time_meaning":
            result[name] = value.value
        else:
            result[name] = value
    if version==VERSION:
        if p.declaration_receipt is not None or p.admission_receipt is not None:raise ExactStoreError('Declaration requires codec v2')
        return result
    if p.admission_receipt is not None:
        return {'variant':'documented-provider-admission-v1','value':result,
            'declaration':_receipt(p.declaration_receipt),'admission':_admission(p.admission_receipt)}
    if p.declaration_receipt is None:return {'variant':'emitted-unit-v1','value':result}
    return {'variant':'documented-provider-basis-v1','value':result,'declaration':_receipt(p.declaration_receipt)}


def _read_provenance(value,version=VERSION):
    receipt=admission=None
    if version==DECLARATION_VERSION:
        if type(value) is not dict:raise ExactStoreError('Invalid provenance variant')
        variant=value.get('variant')
        if type(variant) is not str:raise ExactStoreError('Invalid provenance variant')
        if variant=='documented-provider-admission-v1':
            shape(value,('variant','value','declaration','admission'))
            receipt=_read_receipt(value['declaration']);admission=_read_admission(value['admission'])
        elif variant=='documented-provider-basis-v1':
            shape(value,('variant','value','declaration'));receipt=_read_receipt(value['declaration'])
        elif variant=='emitted-unit-v1':shape(value,('variant','value'))
        else:raise ExactStoreError('Unsupported provenance variant')
        value=value['value']
    shape(value, V1_PROVENANCE_FIELDS)
    kwargs = dict(value)
    for name in ("source_unit", "source_currency", "source_timestamp", "source_timezone"):
        kwargs[name] = _read_field(value[name])
    amount = value["source_amount"]
    if type(amount) is dict and amount.get("type") == "int":
        shape(amount, ("type", "text"))
        if type(amount["text"]) is not str or re.fullmatch(r"-?(?:0|[1-9][0-9]*)", amount["text"]) is None:
            raise ExactStoreError("Invalid native integer")
        kwargs["source_amount"] = int(Decimal(amount["text"]))
    else:
        kwargs["source_amount"] = unpack_decimal(amount)
    kwargs["multiplier"] = unpack_decimal(value["multiplier"])
    kwargs["encoding_basis"] = _read_basis(value["encoding_basis"])
    kwargs["time_meaning"] = TimeMeaning(value["time_meaning"])
    for name in ("source_instant", "retrieval_started_at", "retrieval_finished_at"):
        kwargs[name] = read_stamp(value[name])
    return PriceProvenance(**kwargs,declaration_receipt=receipt,admission_receipt=admission)


def _admission(r):
    from .exact_admission import ProviderAdmissionReceipt
    r.validate();result={}
    for f in fields(ProviderAdmissionReceipt):
        name=f.name;v=getattr(r,name)
        if name in ('catalogue_coordinates','price_coordinates'):
            v=[{'type':'int','text':str(x)} if type(x) is int else pack_decimal(x) for x in v]
        elif name=='source_changed_at':v=_stamp(v)
        result[name]=v
    return result


def _read_admission(value):
    from .exact_admission import ProviderAdmissionReceipt
    shape(value,(f.name for f in fields(ProviderAdmissionReceipt)))
    kwargs=dict(value)
    for name in ('catalogue_coordinates','price_coordinates'):
        if type(value[name]) is not list or len(value[name])!=2:raise ExactStoreError('Invalid admitted coordinates')
        coords=[]
        for v in value[name]:
            if type(v) is dict and v.get('type')=='int':
                shape(v,('type','text'))
                if type(v['text']) is not str or re.fullmatch(r'-?(?:0|[1-9][0-9]*)',v['text']) is None:
                    raise ExactStoreError('Invalid admitted coordinate integer')
                coords.append(int(v['text']))
            else:coords.append(unpack_decimal(v))
        kwargs[name]=tuple(coords)
    kwargs['source_changed_at']=read_stamp(value['source_changed_at'])
    return ProviderAdmissionReceipt(**kwargs)


STATION_FIELDS = ("provider", "native_id", "name", "brand", "address", "jurisdiction", "distance_km", "timezone")
PRODUCT_FIELDS = ("provider", "native_code", "native_name", "canonical", "is_search_group")
TIMES = ("retrieved_at", "observed_at", "published_at", "effective_from", "effective_until")


def _station(s):
    for value in (s.provider, s.native_id, s.name):
        if type(value) is not str or not value.strip():
            raise ExactStoreError("Invalid station text")
    for value in (s.brand, s.address, s.jurisdiction, s.timezone):
        if value is not None and type(value) is not str:
            raise ExactStoreError("Invalid optional station text")
    lat, lon = s.location.latitude, s.location.longitude
    if (type(lat) not in (int, float) or type(lon) not in (int, float) or
        not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180):
        raise ExactStoreError("Invalid station coordinates")
    if s.distance_km is not None and (type(s.distance_km) not in (int, float) or
                                     not math.isfinite(s.distance_km) or s.distance_km < 0):
        raise ExactStoreError("Invalid station distance")
    return {**{n: getattr(s, n) for n in STATION_FIELDS}, "latitude": lat, "longitude": lon}


def _product(p):
    if (type(p) is not ProviderProduct or any(type(v) is not str or not v.strip()
        for v in (p.provider, p.native_code, p.native_name)) or type(p.is_search_group) is not bool or
        (p.canonical is not None and type(p.canonical) is not CanonicalProduct)):
        raise ExactStoreError("Invalid product metadata")
    return {**{n: getattr(p, n) for n in PRODUCT_FIELDS if n != "canonical"},
            "canonical": p.canonical.value if p.canonical else None}


def encode_exact_repository(repo):
    try:
        stations, prices = [], []
        namespaces = {}
        version=DECLARATION_VERSION if any(getattr(p.provenance,'declaration_receipt',None) is not None for p in repo.prices.values()) else VERSION
        for key, s in repo.stations.items():
            if key != (s.provider, s.native_id):
                raise ExactStoreError("Station cache key conflict")
            stations.append(_station(s))
        for key, p in repo.prices.items():
            validate_exact_observation(p)
            if key != (p.provider, p.station_id, p.product.native_code) or key[:2] not in repo.stations:
                raise ExactStoreError("Orphan or conflicting price key")
            if p.provenance.admission_receipt is not None:
                p.provenance.admission_receipt.validate_station(repo.stations[key[:2]],p.provenance)
            if key[:2] in namespaces and namespaces[key[:2]] != p.provenance.namespace:
                raise ExactStoreError("Station namespace collision")
            namespaces[key[:2]] = p.provenance.namespace
            prices.append({"provider": p.provider, "station_id": p.station_id, "product": _product(p.product),
                "price": pack_decimal(p.price), "unit": p.unit, "basis": _basis(p.basis),
                "provenance": _provenance(p.provenance,version), "temporal_class": p.temporal_class.value,
                **{name: _stamp(getattr(p, name)) for name in TIMES}})
        return {"schema": SCHEMA, "version": version, "stations": stations, "prices": prices}
    except (ValueError, TypeError, AttributeError, ArithmeticError):
        raise ExactStoreError("Exact repository validation failed") from None


def _geo(value):
    if type(value) not in (int, float, Decimal):
        raise ExactStoreError("Invalid coordinate token")
    return float(value)  # Geographic Core values only, never price quantities.


def decode_exact_repository(value):
    try:
        shape(value, ("schema", "version", "stations", "prices"))
        if value["schema"] != SCHEMA or type(value["version"]) is not int or value["version"] not in (VERSION,DECLARATION_VERSION):
            raise ExactStoreError("Unsupported exact repository schema")
        if type(value["stations"]) is not list or type(value["prices"]) is not list:
            raise ExactStoreError("Invalid exact collections")
        repo = InMemoryRepository()
        for row in value["stations"]:
            shape(row, (*STATION_FIELDS, "latitude", "longitude"))
            kwargs = {n: row[n] for n in STATION_FIELDS}
            if kwargs["distance_km"] is not None:
                kwargs["distance_km"] = _geo(kwargs["distance_km"])
            s = Station(**kwargs, location=Coordinates(_geo(row["latitude"]), _geo(row["longitude"])))
            key = (s.provider, s.native_id)
            if key in repo.stations:
                raise ExactStoreError("Duplicate station")
            repo.stations[key] = s
        for row in value["prices"]:
            shape(row, ("provider", "station_id", "product", "price", "unit", "basis", "provenance", "temporal_class", *TIMES))
            pr = row["product"]; shape(pr, PRODUCT_FIELDS)
            product = ProviderProduct(pr["provider"], pr["native_code"], pr["native_name"],
                CanonicalProduct(pr["canonical"]) if pr["canonical"] is not None else None, pr["is_search_group"])
            p = PriceObservation(row["provider"], row["station_id"], product, unpack_decimal(row["price"]),
                row["unit"], TemporalClass(row["temporal_class"]),
                **{name: read_stamp(row[name]) for name in TIMES}, basis=_read_basis(row["basis"]),
                provenance=_read_provenance(row["provenance"],value['version']))
            key = (p.provider, p.station_id, p.product.native_code)
            if key in repo.prices:
                raise ExactStoreError("Duplicate price key")
            repo.prices[key] = p
        encode_exact_repository(repo)  # Complete validation before exposing anything.
        return repo
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError):
        raise ExactStoreError("Invalid exact repository") from None


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ExactStoreError("Duplicate JSON key")
        result[key] = value
    return result


def _constant(value):
    raise ExactStoreError("Non-JSON constant")


def _decimal_token(value):
    # String construction is exact, but unsupported exponents must not leak
    # InvalidOperation or mutate the caller's flags when its traps are disabled.
    try:
        with localcontext() as ctx:
            ctx.traps[InvalidOperation] = True
            result = Decimal(value)
        if not result.is_finite():
            raise ExactStoreError("Invalid exact numeric token")
        return result
    except (ArithmeticError, ValueError):
        raise ExactStoreError("Unrepresentable exact numeric token") from None


def read_json(text):
    try:
        return json.loads(text, object_pairs_hook=_object, parse_float=_decimal_token, parse_constant=_constant)
    except (ValueError, TypeError, ArithmeticError, RecursionError):
        raise ExactStoreError("Invalid exact JSON") from None


def write_atomic(path, payload):
    # Finish all validation/encoding before touching even the temporary file.
    serialized = json.dumps(payload, allow_nan=False, sort_keys=True)
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(serialized, encoding="utf-8"); tmp.replace(path)


class ExactRepositoryStore:
    def __init__(self, path):
        self.path = Path(path)

    def save(self, repo):
        write_atomic(self.path, encode_exact_repository(repo))

    def load(self):
        try:
            return decode_exact_repository(read_json(self.path.read_text(encoding="utf-8")))
        except (OSError, UnicodeError):
            raise ExactStoreError("Exact store unavailable") from None

    def restore_into(self, repo):
        candidate = self.load()
        repo.stations, repo.prices = candidate.stations, candidate.prices
