"""Routine acquisition declarations; never a government quota oracle."""
from datetime import UTC,datetime,timedelta
from math import ceil

OPTION='routine_updates'
KEY='_fpa_routine_updates_v1'
WINDOW=timedelta(days=31)
POLICIES={
    'NT':{'service':'myfuel_nt','default_minutes':720,'minimum_minutes':360,
        'default_ceiling':4000,'maximum_ceiling':4000,
        'operations':('token','reference','prices'),'pretransport_operations':('reference','prices'),
        'pretransport_source_deadline':True},
    # Local engineering defaults only; dormant until separate first-party
    # clearance. A scheduling declaration does not authorise dispatch.
    'WA':{'service':'wa_fuelwatch','default_minutes':1440,'minimum_minutes':1,
        'default_ceiling':700,'maximum_ceiling':100000,
        'operations':tuple(f'{p}-{day}' for p in (4,5,6,10,11,1,2) for day in ('today','tomorrow'))},
    'VIC':{'service':'vic_fair_fuel','default_minutes':1440,'minimum_minutes':1440,
        'default_ceiling':64,'maximum_ceiling':100000,'operations':('brands','types','stations','prices')},
    'NSW':{'service':'fuelcheck_onegov','default_minutes':120,'minimum_minutes':60,
        'default_ceiling':2000,'maximum_ceiling':2000,'operations':('oauth','full','reference'),
        'pretransport_operations':('full','reference')},
    'QLD':{'service':'qld_direct','default_minutes':30,'minimum_minutes':1,
        'default_ceiling':4000,'maximum_ceiling':100000,'operations':('brands','types','stations','prices')},
}

def utc(value):
    if type(value) is not datetime or value.utcoffset() is None:raise ValueError('aware_routine_time_required')
    return value.astimezone(UTC)

def defaults(provider):
    p=POLICIES[provider]
    return dict(version=1,enabled=False,price_minutes=p['default_minutes'],catalogue_hours=168 if provider in ('VIC','NT') else 24,
        rolling_limit=p['default_ceiling'])

def parse(provider,value):
    p=POLICIES[provider];v=defaults(provider) if value is None else dict(value)
    if set(v)!=set(defaults(provider)) or type(v['version']) is not int or v['version']!=1 or type(v['enabled']) is not bool:
        raise ValueError('invalid_routine_options')
    if any(type(v[k]) is not int for k in ('price_minutes','catalogue_hours','rolling_limit')):
        raise ValueError('invalid_routine_options')
    if not p['minimum_minutes']<=v['price_minutes']<=1440 or not 24<=v['catalogue_hours']<=720:
        raise ValueError('provider_refresh_interval_rejected')
    if not 1<=v['rolling_limit']<=p['maximum_ceiling']:raise ValueError('routine_ceiling_rejected')
    return v

def estimates(provider,options):
    v=parse(provider,options);prices=ceil(31*1440/v['price_minutes'])
    if provider=='WA':
        products=len({operation.split('-')[0] for operation in POLICIES['WA']['operations']})
        return dict(days=31,prices=31*products,references=0,total=31*products,
                    bootstrap_extra=products,local_ceiling=v['rolling_limit'],provider_numeric_quota=None)
    if provider=='NT':
        # At most 50 ten-outlet batches per cohort, plus token and reference work.
        references=ceil(31*24/v['catalogue_hours'])
        return dict(days=31,prices=50*prices,references=references,
            total=51*prices+2*references,local_ceiling=v['rolling_limit'],provider_numeric_quota=None)
    if provider=='NSW':
        # Published ~12-hour token is an estimate; runtime uses actual expiry.
        return dict(days=31,full_prices=prices,oauth_steady_estimate=ceil(31*24/11),
            references=ceil(31*24/v['catalogue_hours']),worst_case_cold_dispatches=2*(prices+ceil(31*24/v['catalogue_hours'])),local_ceiling=v['rolling_limit'])
    references=3*ceil(31*24/v['catalogue_hours'])
    return dict(days=31,prices=prices,references=references,total=prices+references,
        local_ceiling=v['rolling_limit'],provider_numeric_quota=None)
