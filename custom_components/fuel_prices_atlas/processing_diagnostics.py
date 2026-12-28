"""Closed structural diagnostics. Never return payload strings or exception text."""
import json
from collections import Counter
from decimal import Decimal

FIELDS=('stations','fueltypes','brands','trendperiods','sortfields','prices',
        'Stations','FuelTypes','Brands','data','result','response','error','errorDetails','message')
TABLES=('stations','fueltypes','brands','trendperiods','sortfields','prices')
REFERENCE_CODE_FIELDS=('missing_codes','null_codes','non_string_codes','empty_string_codes',
    'whitespace_only_codes','duplicate_string_codes','duplicate_string_excess','unique_nonempty_string_codes',
    'unscoped_codes','invalid_code_states','NSW_scoped_codes','TAS_scoped_codes',
    'NSW_duplicate_codes','TAS_duplicate_codes','cross_domain_repeated_codes',
    'NSW_identical_duplicate_codes','NSW_conflicting_duplicate_codes',
    'TAS_identical_duplicate_codes','TAS_conflicting_duplicate_codes')
TYPES=('object','array','string','integer','number','boolean','null','missing','other')
STAGES=('preflight','acquisition','response_document','clock_validation','cache_load',
        'reference_validation','full_validation','publication_authorization','complete')
EXCEPTIONS=('ValueError','TypeError','KeyError','JSONDecodeError','UnicodeDecodeError',
 'RecursionError','TimeoutError','StorageError','BudgetHold','NSWFuelApiClientError',
 'NSWFuelApiClientDataError','NSWFuelApiClientAuthError','NSWFuelApiClientConnectionError',
 'NSWFuelApiClientRateLimitError','NSWFuelApiClientLocalProcessingError','OtherException')
CODES=('success','partial_jurisdiction_retained','jurisdiction_data_rejected',
 'unsupported_combined_shape','unsupported_reference_shape','invalid_reference_catalogue',
 'invalid_reference_fuels','unattributable_combined_row','source_integrity_mismatch',
 'routine_clock_conflict','routine_stopped_before_publication','response_json_invalid',
 'response_document_invalid','authentication_rejected','transport_or_http_failure',
 'cache_load_failed','local_processing_timeout','unexpected_processing_error','diagnostic_unavailable')


def kind(value):
    if value is None:return 'null'
    return {dict:'object',list:'array',str:'string',int:'integer',Decimal:'number',float:'number',bool:'boolean'}.get(type(value),'other')


def structure(text):
    """Only known key names, types and aggregate counts cross this boundary."""
    result=dict(json_status='invalid',root_type='other',top_level_fields={},unknown_top_level_keys=0,collections={})
    if type(text) is not str or len(text.encode('utf-8'))>32*1024*1024:return result
    try:
        # This describes shape only; it never approves a document or changes the
        # strict duplicate-member parser used by the acquisition path.
        data=json.loads(text,parse_float=Decimal)
    except (ValueError,RecursionError,UnicodeError):return result
    result.update(json_status='parsed_for_structure_only',root_type=kind(data))
    if type(data) is not dict:return result
    result['top_level_fields']={key:kind(data[key]) for key in FIELDS if key in data}
    result['unknown_top_level_keys']=sum(key not in FIELDS for key in data)
    for key in TABLES:
        if key not in data:continue
        value=data[key];rows=value if type(value) is list else value.get('items') if type(value) is dict else None
        table=dict(container_type=kind(value),items_type=kind(value.get('items')) if type(value) is dict and 'items' in value else 'missing',
            count=len(rows) if type(rows) is list else None,item_types={})
        if type(rows) is list:
            for row in rows:
                typ=kind(row);table['item_types'][typ]=table['item_types'].get(typ,0)+1
            if key=='stations':
                states=dict(missing=0,null=0,NSW=0,TAS=0,ACT=0,other=0,non_object=0)
                codes={};missing_code=0
                for row in rows:
                    if type(row) is not dict:states['non_object']+=1;continue
                    if 'state' not in row:states['missing']+=1
                    elif row['state'] is None:states['null']+=1
                    elif type(row['state']) is str and row['state'] in ('NSW','TAS','ACT'):states[row['state']]+=1
                    else:states['other']+=1
                    if 'code' not in row:missing_code+=1
                    else:
                        typ=kind(row['code']);codes[typ]=codes.get(typ,0)+1
                table.update(state_fields=states,station_code_types=codes,missing_station_codes=missing_code)
            if key in ('fueltypes','brands'):
                table['missing_name_fields']=sum(type(row) is dict and 'name' not in row for row in rows)
            if key=='fueltypes':
                # Aggregate evidence only. This describes the exact existing
                # string/empty/duplicate predicates; it never validates or adapts.
                objects=[row for row in rows if type(row) is dict]
                strings=Counter(row['code'] for row in objects if type(row.get('code')) is str)
                table['reference_code_counts']=dict(
                    missing_codes=sum('code' not in row for row in objects),
                    null_codes=sum('code' in row and row['code'] is None for row in objects),
                    non_string_codes=sum('code' in row and type(row['code']) is not str for row in objects),
                    empty_string_codes=strings.get('',0),
                    whitespace_only_codes=sum(n for code,n in strings.items() if code and not code.strip()),
                    duplicate_string_codes=sum(n>1 for n in strings.values()),
                    duplicate_string_excess=sum(n-1 for n in strings.values()),
                    unique_nonempty_string_codes=sum(bool(code) for code in strings),
                    unscoped_codes=sum('state' not in row for row in objects),
                    invalid_code_states=sum('state' in row and (type(row['state']) is not str or row['state'] not in ('NSW','TAS')) for row in objects),
                    NSW_scoped_codes=sum(type(row.get('state')) is str and row['state']=='NSW' for row in objects),
                    TAS_scoped_codes=sum(type(row.get('state')) is str and row['state']=='TAS' for row in objects))
                for state in ('NSW','TAS'):
                    applicable=[row for row in objects if type(row.get('code')) is str and ('state' not in row or row['state']==state)]
                    scoped=Counter(row['code'] for row in applicable)
                    table['reference_code_counts'][state+'_duplicate_codes']=sum(n>1 for n in scoped.values())
                    definitions={};conflicts=set()
                    for row in applicable:
                        code=row['code'];definition={k:v for k,v in row.items() if k not in ('code','state')}
                        if code in definitions and definitions[code]!=definition:conflicts.add(code)
                        else:definitions.setdefault(code,definition)
                    table['reference_code_counts'][state+'_identical_duplicate_codes']=sum(n>1 and code not in conflicts for code,n in scoped.items())
                    table['reference_code_counts'][state+'_conflicting_duplicate_codes']=len(conflicts)
                explicit={state:{row['code'] for row in objects if type(row.get('code')) is str and row.get('state')==state} for state in ('NSW','TAS')}
                table['reference_code_counts']['cross_domain_repeated_codes']=len(explicit['NSW']&explicit['TAS'])
        result['collections'][key]=table
    return result


def failure(operation,stage,error,shape=None):
    name=type(error).__name__;name=name if name in EXCEPTIONS else 'OtherException'
    # Never serialize str(error), traceback, keys from KeyError, response text,
    # request headers, station records, token values or arbitrary class names.
    code='unexpected_processing_error'
    if type(error) is ValueError and len(error.args)==1 and type(error.args[0]) is str and error.args[0] in CODES:
        code=error.args[0]
    elif name in ('JSONDecodeError','UnicodeDecodeError','RecursionError'):code='response_json_invalid'
    elif name=='NSWFuelApiClientDataError':code='response_document_invalid'
    elif name=='NSWFuelApiClientAuthError':code='authentication_rejected'
    elif name=='NSWFuelApiClientLocalProcessingError':code='local_processing_timeout'
    elif name in ('NSWFuelApiClientConnectionError','NSWFuelApiClientRateLimitError','TimeoutError'):code='transport_or_http_failure'
    elif stage=='cache_load':code='cache_load_failed'
    elif stage=='response_document':code='response_document_invalid'
    elif name=='NSWFuelApiClientError' and shape and shape.get('json_status')=='invalid':code='response_json_invalid'
    return dict(schema='fpa.processing.diagnostic.v1',operation=operation if operation in ('full','reference') else 'other',
        validation_stage=stage if stage in STAGES else 'preflight',exception_type=name,diagnostic_code=code,response_structure=shape)
