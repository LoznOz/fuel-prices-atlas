"""Versioned consumer preferences, separate from access, queries and cache policy.

This module has no credential, network, geocoder, scheduler or source-data access.
No public Core/configuration contract is changed by this internal option model.
"""
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
import math
from types import MappingProxyType

from .fuel_names import DEFAULTS

OPTION='consumer_preferences'
VERSION=1
DEFAULT_SEARCH_RADIUS_KM=30
COUNTRIES=MappingProxyType({'AU':'Australia'})
# Display order is alphabetical by full name. Codes are stable internal IDs.
JURISDICTIONS=MappingProxyType({
    'ACT':'Australian Capital Territory',
    'NSW':'New South Wales',
    'NT':'Northern Territory',
    'QLD':'Queensland',
    'SA':'South Australia',
    'TAS':'Tasmania',
    'VIC':'Victoria',
    'WA':'Western Australia',
})
# This revision exposes configuration foundations, not operational live services.
IMPLEMENTATION=MappingProxyType({
    'ACT':'incomplete','NSW':'incomplete','NT':'incomplete','QLD':'incomplete',
    'SA':'unavailable','TAS':'incomplete','VIC':'offline_development','WA':'unavailable',
})


class AccessState(StrEnum):
    REQUIRED='details_required'
    CONFIGURED='details_configured'
    ATTENTION='needs_attention'
    NO_ACCOUNT='no_account_required'
    UNSUPPORTED='not_supported'


def access_state(*,implemented,requires_account,validated_connection=False,
                 saved_connection=False,needs_attention=False):
    """Consume nonsecret connector status; saved details alone prove no validity."""
    if any(type(v) is not bool for v in
           (implemented,validated_connection,saved_connection,needs_attention)):
        raise ValueError('invalid_access_status')
    if requires_account is not None and type(requires_account) is not bool:
        raise ValueError('invalid_access_status')
    if not implemented or requires_account is None:return AccessState.UNSUPPORTED
    if needs_attention:return AccessState.ATTENTION
    if not requires_account:return AccessState.NO_ACCOUNT
    if validated_connection:return AccessState.CONFIGURED
    if saved_connection:return AccessState.ATTENTION
    return AccessState.REQUIRED


def country_suggestion(configured_country):
    # HA's explicit country is reliable metadata. A coordinate rectangle is not
    # a country/jurisdiction boundary and must not be used as one.
    return 'AU' if type(configured_country) is str and configured_country=='AU' else None


def jurisdiction_suggestion(latitude,longitude):
    # No reviewed polygon/geocoding authority is packaged in this revision.
    # In particular, do not guess ACT/NSW from provider scope or bounding boxes.
    return None


def jurisdiction(code):
    if type(code) is not str or code not in JURISDICTIONS:
        raise ValueError('invalid_jurisdiction')
    return code


def number(value):
    if type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('invalid_consumer_settings')
    return value


@dataclass(frozen=True,slots=True)
class Home:
    latitude:float
    longitude:float
    origin:str

    def __post_init__(self):
        if not -90<=number(self.latitude)<=90 or not -180<=number(self.longitude)<=180:
            raise ValueError('invalid_home')
        if type(self.origin) is not str or self.origin not in ('ha_copy','manual'):
            raise ValueError('invalid_home')

    def public(self):
        return {'latitude':self.latitude,'longitude':self.longitude,'origin':self.origin}

    @classmethod
    def parse(cls,value):
        if not isinstance(value,Mapping) or set(value)!={'latitude','longitude','origin'}:
            raise ValueError('invalid_home')
        return cls(**value)


@dataclass(frozen=True,slots=True)
class Preferences:
    country:str
    initial_jurisdiction:str
    jurisdictions:tuple[str,...]
    fuel_type:str
    search_radius_km:float
    home:Home

    def __post_init__(self):
        if type(self.country) is not str or self.country not in COUNTRIES:
            raise ValueError('unsupported_country')
        jurisdiction(self.initial_jurisdiction)
        if type(self.jurisdictions) is not tuple or not self.jurisdictions:
            raise ValueError('invalid_jurisdiction')
        for code in self.jurisdictions:jurisdiction(code)
        if len(set(self.jurisdictions))!=len(self.jurisdictions) or self.initial_jurisdiction not in self.jurisdictions:
            raise ValueError('invalid_jurisdiction')
        if type(self.fuel_type) is not str or self.fuel_type not in DEFAULTS:
            raise ValueError('invalid_fuel_type')
        if number(self.search_radius_km)<=0:raise ValueError('invalid_radius')
        if type(self.home) is not Home:raise ValueError('invalid_home')

    def public(self):
        return {'schema_version':VERSION,'country':self.country,
            'initial_jurisdiction':self.initial_jurisdiction,'jurisdictions':list(self.jurisdictions),
            'fuel_type':self.fuel_type,'search_radius_km':self.search_radius_km,'home':self.home.public()}

    @classmethod
    def parse(cls,value):
        keys={'schema_version','country','initial_jurisdiction','jurisdictions','fuel_type','search_radius_km','home'}
        if (not isinstance(value,Mapping) or set(value)!=keys or
            type(value['schema_version']) is not int or value['schema_version']!=VERSION or
            type(value['jurisdictions']) is not list):
            raise ValueError('invalid_consumer_settings')
        return cls(value['country'],value['initial_jurisdiction'],tuple(value['jurisdictions']),
            value['fuel_type'],value['search_radius_km'],Home.parse(value['home']))


def add_jurisdiction(preferences,code):
    """Metadata only: never a provider refresh or an exclusive search filter."""
    jurisdiction(code)
    if code in preferences.jurisdictions:return preferences
    return replace(preferences,jurisdictions=(*preferences.jurisdictions,code))
