"""Generic native presentation of trusted provider declarations; no I/O."""
from .data import runtime
OWNER_TITLE='FPA — Fuel Search'


def provider_label(definition,regions=()):
    view=definition.presentation
    if view is None:return definition.title
    return dict(view.geography_titles).get(next(iter(regions),''),view.provider_title)


def options_copy(definition):
    """Use the full connector identity, never a transient selected geography."""
    view = definition.presentation
    return {'options_provider': (view.options_title if view else '') or
            (view.provider_title if view else definition.title)}


def credential_copy(definition,regions=()):
    view=definition.presentation
    labels={'client_id':'Client ID','client_secret':'Client secret'}
    if view is not None:labels.update(view.credential_labels)
    result={'provider':provider_label(definition,regions),
        'connection_help':view.help_text if view is not None else '',
        'credential_instruction':('Save your provider credentials securely in Home Assistant. Saving in local installation mode sends no API or OAuth request. Saving does not verify credentials or enable fuel-price updates; acquisition requires an approved allowance.'
            if definition.credential_fields else 'This provider requires no credentials. Saving a connection does not enable fuel-price updates; any acquisition remains subject to its approved provider policy.')}
    has_credentials=bool(definition.credential_fields)
    if view is not None and view.credential_prompt:
        result['credential_instruction']=view.credential_prompt
    term=view.credential_term if view is not None else 'credentials'
    names=[labels.get(key,key.replace('_',' ').capitalize()) for key in definition.credential_fields]
    summary=' and '.join(names) if len(names)<3 else ', '.join(names[:-1])+' and '+names[-1]
    result.update(
        setup_action='Set up '+term if has_credentials else 'Set up connection',
        enter_action='Enter '+term if has_credentials else 'Set up connection',
        update_action='Update '+term if has_credentials else 'Review connection',
        saved_heading=term[0].upper()+term[1:]+' saved' if has_credentials else 'Connection saved',
        saved_message=('Your '+summary+(' has' if len(names)==1 else ' have')+' been saved successfully.') if has_credentials else 'Your connection has been saved in Home Assistant. No credentials are required.',
        validation_note='Saving does not verify these credentials.' if has_credentials else 'Saving does not confirm service availability.',
        availability_note='Acquisition authorisation and fuel-price availability are reported separately. Saving does not change acquisition authorisation or enable fuel-price updates.')
    for key in set(definition.credential_fields)|set(labels):
        result[key+'_label']=labels.get(key,key.replace('_',' ').capitalize())
    return result


def completion_copy(hass,definition,regions=()):
    """Project managed save status without acquiring or changing authorisation."""
    result=credential_copy(definition,regions)
    from .local_installation import KEY
    installation=hass.data.get(KEY)
    if installation is not None and definition.credential_fields:
        # The managed saver intentionally does not authenticate credentials.
        status=installation.status(installation.provider(definition.service))
        result['validation_note']='Credentials have not yet been validated.'
        if status.get('acquisition_enabled') is False:
            result['availability_note']='Fuel-price updates remain disabled.'
    return result


def connection_title(definition):
    return definition.presentation.connection_title if definition.presentation else definition.title


def completion_key(definition):
    return (definition.presentation.completion_key if definition.presentation else None) or ('provider_credentials' if definition.credential_fields else 'provider_connection')


def upgrade_title(hass,entry):
    """Only replace known generated defaults; keep identities and custom names."""
    if entry.data.get('kind')=='owner':
        title=OWNER_TITLE if getattr(entry,'title',None) in ('Fuel Prices AU','FPA saved resources','FPA — Fuel Search & Preferences') else None
    else:
        definition=runtime(hass).definition(entry.data.get('service'))
        view=definition.presentation if definition else None
        title=view.connection_title if view is not None and getattr(entry,'title',None) in view.legacy_titles else None
    if title is not None and title != entry.title:
        hass.config_entries.async_update_entry(entry,title=title)
