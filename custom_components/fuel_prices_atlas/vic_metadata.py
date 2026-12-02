"""Generation-bound VIC metadata history. No transport, search or UI work."""
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Decimal

from .core_bridge import core_module
from ._vendor.fuelpricesau.coordinate_representation import equivalent


@dataclass(frozen=True, slots=True)
class Change:
    station_id: str
    previous_name: str
    current_name: str
    previous_brand_id: str
    current_brand_id: str
    previous_brand: str
    current_brand: str
    changed_at: str
    detected_at: str
    body_sha256: str
    record_index: int
    awareness: bool
    address: str
    latitude: str
    longitude: str
    brand_acquired_at: str
    brand_body_sha256: str

    def __post_init__(self):
        from .routine_policy import utc
        import re
        for value in (self.station_id, self.previous_name, self.current_name,
                      self.previous_brand_id, self.current_brand_id,
                      self.previous_brand, self.current_brand):
            if type(value) is not str or not 0 < len(value) <= 100:
                raise ValueError('vic_metadata_record_invalid')
        if (type(self.record_index) is not int or self.record_index < 0
                or type(self.awareness) is not bool
                or not re.fullmatch('[0-9a-f]{64}', self.body_sha256)):
            raise ValueError('vic_metadata_record_invalid')
        utc(datetime.fromisoformat(self.changed_at))
        utc(datetime.fromisoformat(self.detected_at))
        utc(datetime.fromisoformat(self.brand_acquired_at))
        if not re.fullmatch('[0-9a-f]{64}',self.brand_body_sha256):
            raise ValueError('vic_metadata_record_invalid')
        if (type(self.address) is not str or not self.address.strip() or len(self.address)>400
                or type(self.latitude) is not str or type(self.longitude) is not str
                or not Decimal(self.latitude).is_finite() or not -90<=Decimal(self.latitude)<=90
                or not Decimal(self.longitude).is_finite() or not -180<=Decimal(self.longitude)<=180):
            raise ValueError('vic_metadata_record_invalid')


def restore(values):
    if type(values) is not list:
        raise ValueError('vic_metadata_record_invalid')
    result = tuple(Change(**value) for value in values)
    if len({value.station_id for value in result}) != len(result):
        raise ValueError('vic_metadata_record_duplicate')
    return result


def floor(records, baseline=None):
    result = {key: dict(current_name=value['name'], current_brand_id=value['brand_id'],
                        changed_at=value['changed_at'], address=value['address'],
                        latitude=value['latitude'], longitude=value['longitude'],
                        current_brand=value['brand'],brand_acquired_at=value['brand_acquired_at'])
              for key,value in (baseline or {}).items()}
    result.update({record.station_id: asdict(record) for record in records})
    return result


def observations(parsed):
    vic = core_module('adapters.servo_saver_vic')
    source, catalogue = parsed['prices'], parsed['stations']
    stations = {row.raw.get('id').value: row for row in catalogue.rows if row.accepted}
    brands = {row.raw.get('id').value: row.raw.get('name').value
              for row in parsed['brands'].rows if row.accepted}
    result = {}
    for parent in source.rows:
        station_id = parent.raw.get('fuelStation').value.get('id').value
        reference = stations.get(station_id)
        if reference is None:
            continue
        choice = vic.station_metadata(parent, reference, source, catalogue)
        if choice is None:
            continue
        raw, at, body, index = choice
        brand_id = raw.get('brandId').value
        brand_end=parsed['brands'].acquisition.retrieval_finished_at
        if brand_id in brands and brand_end is not None:
            result[station_id] = dict(name=raw.get('name').value, brand_id=brand_id,
                                     brand=brands[brand_id], changed_at=at.isoformat(),
                                     body_sha256=body, record_index=index,
                                     address=raw.get('address').value,
                                     latitude=str(reference.raw.get('location').value.get('latitude').value),
                                     longitude=str(reference.raw.get('location').value.get('longitude').value),
                                     brand_acquired_at=brand_end.isoformat(),brand_body_sha256=parsed['brands'].sha256,
                                     catalogue_diff=(vic.metadata_text(raw.get('name').value)
                                                     != vic.metadata_text(reference.raw.get('name').value)
                                                     or brand_id != reference.raw.get('brandId').value))
    return result


def changes(records, previous, current, detected_at):
    """Retain latest material change and monotonic watermark per known station.

    First acquisition establishes a baseline. It never creates rename awareness.
    Retained watermarks are independent of the future UI visibility setting.
    """
    vic = core_module('adapters.servo_saver_vic')
    result = {record.station_id: record for record in records}
    for station_id in sorted(set(current)|set(previous)):
        value=current.get(station_id)
        record = result.get(station_id)
        prior = (dict(name=record.current_name, brand_id=record.current_brand_id,
                      brand=record.current_brand, address=record.address, latitude=record.latitude,
                      longitude=record.longitude, changed_at=record.changed_at,
                      body_sha256=record.body_sha256, record_index=record.record_index,
                      brand_acquired_at=record.brand_acquired_at,brand_body_sha256=record.brand_body_sha256)
                 if record is not None else previous.get(station_id))
        identity_changed = prior is not None and (
            value is None or vic.metadata_text(prior['address']) != vic.metadata_text(value['address'])
            or not equivalent(tuple(Decimal(prior[key]) for key in ('latitude','longitude')),
                              tuple(Decimal(value[key]) for key in ('latitude','longitude'))))
        if identity_changed:
            if record is None:
                result[station_id] = Change(
                    station_id, prior['name'], prior['name'], prior['brand_id'], prior['brand_id'],
                    prior['brand'], prior['brand'], prior['changed_at'], detected_at.isoformat(),
                    prior['body_sha256'], prior['record_index'], False,
                    prior['address'], prior['latitude'], prior['longitude'],
                    prior['brand_acquired_at'],prior['brand_body_sha256'])
            continue
        station_change = prior is not None and (
            vic.metadata_text(prior['name']) != vic.metadata_text(value['name'])
            or prior['brand_id'] != value['brand_id'])
        brand_change = (prior is not None and prior['brand_id']==value['brand_id']
                        and vic.metadata_text(prior['brand']) != vic.metadata_text(value['brand']))
        material = station_change or brand_change
        if record is not None and station_change and datetime.fromisoformat(value['changed_at']) <= datetime.fromisoformat(record.changed_at):
            continue
        if record is not None and brand_change and datetime.fromisoformat(value['brand_acquired_at']) <= datetime.fromisoformat(record.brand_acquired_at):
            continue
        coordinate_drift = prior is not None and any(Decimal(prior[k])!=Decimal(value[k]) for k in ('latitude','longitude'))
        if material or record is None and (coordinate_drift or prior is None and value['catalogue_diff']):
            baseline = prior or value
            result[station_id] = Change(
                station_id, baseline['name'], value['name'], baseline['brand_id'], value['brand_id'],
                baseline['brand'], value['brand'], value['changed_at'], detected_at.isoformat(),
                value['body_sha256'], value['record_index'], material,
                baseline['address'], baseline['latitude'], baseline['longitude'],
                value['brand_acquired_at'],value['brand_body_sha256'])
        elif record is not None:
            station_newer = datetime.fromisoformat(value['changed_at']) >= datetime.fromisoformat(record.changed_at)
            brand_newer = datetime.fromisoformat(value['brand_acquired_at']) >= datetime.fromisoformat(record.brand_acquired_at)
            result[station_id] = replace(
                record, current_name=value['name'] if station_newer else record.current_name,
                changed_at=value['changed_at'] if station_newer else record.changed_at,
                body_sha256=value['body_sha256'] if station_newer else record.body_sha256,
                record_index=value['record_index'] if station_newer else record.record_index,
                current_brand=value['brand'] if brand_newer else record.current_brand,
                brand_acquired_at=value['brand_acquired_at'] if brand_newer else record.brand_acquired_at,
                brand_body_sha256=value['brand_body_sha256'] if brand_newer else record.brand_body_sha256)
    return tuple(result[key] for key in sorted(result))
