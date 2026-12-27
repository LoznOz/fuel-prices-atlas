"""Reviewed managed-provider declarations, independent of flow orchestration."""
from .fuelcheck_connection import DEFINITION as FAMILY
from .provider_runtime import DEFINITIONS
INDEPENDENT={p:next(d for d in DEFINITIONS if p in d.regions) for p in ('QLD','VIC')}
DEFINITIONS=(FAMILY,*INDEPENDENT.values())
ACCOUNT_FOR_SERVICE={FAMILY.service:'NSW',**{d.service:p for p,d in INDEPENDENT.items()}}
ACCOUNT_FOR_SERVICE.update(wa_fuelwatch='WA',myfuel_nt='NT')
OPERATIONS=('brands','types','stations','prices')
INTERVALS={'QLD':dict(brands=86400,types=86400,stations=86400,prices=21600),
           'VIC':dict.fromkeys(OPERATIONS,60)}
SOURCE_POLICIES={'NSW':'provisional','ACT':'provisional; classified NSW-side coverage',
                 'TAS':'provisional','QLD':'provisional mapping and denomination','VIC':'24-hour delayed publication',
                 'NT':'provider-current at retrieval; no source timestamp',
                 'WA':'daily published periods; live pump availability unconfirmed'}
SOURCE_DOMAINS={'NSW':'NSW','ACT':'NSW','TAS':'TAS','QLD':'QLD','VIC':'VIC','NT':'NT','WA':'WA'}
