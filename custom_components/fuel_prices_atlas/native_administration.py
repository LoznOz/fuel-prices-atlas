"""Native options over the existing monitor and portable-settings authorities."""
from copy import deepcopy
from functools import partial

import voluptuous as vol
from homeassistant.helpers import selector
from homeassistant.helpers.http import current_request

from . import consumer_settings, monitor_model
from .fuel_names import DEFAULTS, label
from .fuelcheck_consumer import DATA
from .monitoring import KEY


def select(values):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        mode=selector.SelectSelectorMode.DROPDOWN,
        options=[selector.SelectOptionDict(value=key, label=value) for key, value in values.items()]))


class NativeAdministrationMixin:
    async def _native_context(self):
        # Native flows do not carry a caller user id. Use HA's authenticated
        # request context, also used by its OAuth flows; never infer the owner.
        request = current_request.get()
        user = request.get('hass_user') if request is not None else None
        if user is None or not user.is_active or not user.is_admin:
            raise ValueError('native_admin_required')
        current = await self.hass.auth.async_get_user(user.id)
        if current is None or not current.is_active or not current.is_admin:
            raise ValueError('native_admin_required')
        previous = getattr(self, '_native_actor', user.id)
        if previous != user.id:
            raise ValueError('native_admin_required')
        self._native_actor = user.id
        coordinator = self.hass.data.get(KEY)
        if (coordinator is None or coordinator._closed
                or coordinator.entry is not self.config_entry
                or self.config_entry.data.get('kind') != 'owner'):
            raise ValueError('native_administration_unavailable')
        bound = getattr(self, '_native_coordinator', coordinator)
        if bound is not coordinator:
            raise ValueError('native_administration_unavailable')
        self._native_coordinator = coordinator
        return coordinator, user

    def _native_failure(self, error):
        reason = str(error)
        return self.async_abort(reason=(reason if reason in (
            'native_admin_required', 'native_administration_unavailable')
            else 'native_settings_changed'))

    async def async_step_native_management(self, user_input=None):
        try:
            await self._native_context()
        except ValueError as error:
            return self._native_failure(error)
        return self.async_show_menu(step_id='native_management', menu_options=[
            'native_favourites', 'native_areas', 'native_statistics'])

    async def async_step_native_favourites(self, user_input=None):
        try:
            coordinator, _ = await self._native_context()
            choices = {'new': 'Add a favourite'} | {
                item['id']: item['name'] for item in coordinator.config['favourites']}
            if user_input is not None:
                if set(user_input) != {'favourite'} or user_input['favourite'] not in choices:
                    raise ValueError('invalid_favourite')
                self._native_revision = coordinator.config['revision']
                self._native_item = next((deepcopy(item) for item in coordinator.config['favourites']
                    if item['id'] == user_input['favourite']), None)
                return await (self.async_step_native_favourite_search() if self._native_item is None
                              else self.async_step_native_favourite_edit())
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        return self.async_show_form(step_id='native_favourites',
            data_schema=vol.Schema({vol.Required('favourite', default='new'): select(choices)}))

    async def async_step_native_favourite_search(self, user_input=None):
        errors = {}
        try:
            coordinator, user = await self._native_context()
            if user_input is not None:
                if (set(user_input) != {'text', 'fuel'} or type(user_input['text']) is not str
                        or not 0 < len(user_input['text'].strip()) <= 120
                        or user_input['fuel'] not in DEFAULTS):
                    raise ValueError('invalid_search')
                cache = self.hass.data.get(DATA)
                if cache is None:
                    raise ValueError('native_administration_unavailable')
                rows = await self.hass.async_add_executor_job(partial(cache.eligible_projected_rows,
                    viewer_id=user.id, required=lambda row: row.canonical == user_input['fuel']))
                await self._native_context()
                if self.hass.data.get(DATA) is not cache:
                    raise ValueError('native_settings_changed')
                terms = user_input['text'].casefold().split()
                choices = {}
                self._native_candidates = {}
                for row in rows:
                    text = ' '.join(str(row.get(key, '')) for key in (
                        'station_name', 'address', 'suburb', 'station_code')).casefold()
                    if row['canonical_fuel'] != user_input['fuel'] or not all(term in text for term in terms):
                        continue
                    key = str(len(choices))
                    choices[key] = f"{row['station_name']} — {row.get('address', '')} ({row['provider']})"
                    self._native_candidates[key] = {
                        'identity': monitor_model.identity(row), 'name': row['station_name']}
                    if len(choices) == 25:
                        break
                if choices:
                    self._native_choices = choices
                    self._native_revision = coordinator.config['revision']
                    return await self.async_step_native_favourite_choose()
                errors['base'] = 'native_no_matches'
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        return self.async_show_form(step_id='native_favourite_search', errors=errors,
            data_schema=vol.Schema({vol.Required('text'): str,
                vol.Required('fuel', default='premium_diesel'): select({key: label(key) for key in DEFAULTS})}))

    async def async_step_native_favourite_choose(self, user_input=None):
        try:
            coordinator, _ = await self._native_context()
            if user_input is not None:
                if (not {'station', 'retention_days'} <= set(user_input)
                        or set(user_input) - {'station', 'name', 'retention_days'}
                        or type(user_input.get('name', '')) is not str):
                    raise ValueError('invalid_favourite')
                item = self._native_candidates[user_input['station']]
                await coordinator.mutate('favourite_save', {'revision': self._native_revision,
                    'value': {**item, 'name': user_input.get('name', '').strip() or item['name'],
                              'retention_days': user_input['retention_days']}})
                self._native_candidates = {}
                return await self.async_step_native_management()
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        return self.async_show_form(step_id='native_favourite_choose', data_schema=vol.Schema({
            vol.Required('station'): select(self._native_choices),
            vol.Optional('name'): str,
            vol.Required('retention_days', default=28): vol.In([28, 90])}))

    async def async_step_native_favourite_edit(self, user_input=None):
        try:
            coordinator, _ = await self._native_context()
            item = self._native_item
            if user_input is not None:
                if set(user_input) != {'name', 'retention_days', 'action'}:
                    raise ValueError('invalid_favourite')
                if user_input['action'] == 'remove':
                    self._native_delete = ('favourite_delete', item['id'], self._native_revision)
                    return await self.async_step_native_delete()
                if user_input['action'] != 'save':
                    raise ValueError('invalid_favourite')
                await coordinator.mutate('favourite_save', {'revision': self._native_revision,
                    'value': {**item, 'name': user_input['name'], 'retention_days': user_input['retention_days']}})
                return await self.async_step_native_management()
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        return self.async_show_form(step_id='native_favourite_edit', data_schema=vol.Schema({
            vol.Required('name', default=item['name']): str,
            vol.Required('retention_days', default=item['retention_days']): vol.In([28, 90]),
            vol.Required('action', default='save'): select({'save': 'Save changes', 'remove': 'Remove favourite'})}))

    async def async_step_native_areas(self, user_input=None):
        try:
            coordinator, _ = await self._native_context()
            choices = {'new': 'Add an area monitor'} | {
                item['id']: item['name'] for item in coordinator.config['monitors']}
            if user_input is not None:
                if set(user_input) != {'monitor'} or user_input['monitor'] not in choices:
                    raise ValueError('invalid_monitor')
                self._native_revision = coordinator.config['revision']
                self._native_item = next((deepcopy(item) for item in coordinator.config['monitors']
                    if item['id'] == user_input['monitor']), None)
                return await self.async_step_native_area_edit()
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        return self.async_show_form(step_id='native_areas',
            data_schema=vol.Schema({vol.Required('monitor', default='new'): select(choices)}))

    async def async_step_native_area_edit(self, user_input=None):
        try:
            coordinator, _ = await self._native_context()
            item = self._native_item or {'name': '', 'origin': 'home', 'fuel': 'premium_diesel', 'radius': 30}
            origins = {'home': 'Home Assistant Home'} | {
                'saved:' + sub.data['resource_id']: sub.title for sub in self.config_entry.subentries.values()
                if sub.subentry_type == 'saved_location'}
            if user_input is not None:
                if set(user_input) != {'name', 'origin', 'fuel', 'radius', 'action'}:
                    raise ValueError('invalid_monitor')
                if user_input['action'] == 'remove' and self._native_item:
                    self._native_delete = ('monitor_delete', item['id'], self._native_revision)
                    return await self.async_step_native_delete()
                if user_input['action'] != 'save' or user_input['origin'] not in origins:
                    raise ValueError('invalid_monitor')
                await coordinator.mutate('monitor_save', {'revision': self._native_revision,
                    'value': {**item, **{key: user_input[key] for key in ('name', 'origin', 'fuel', 'radius')}}})
                return await self.async_step_native_management()
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        actions = {'save': 'Save monitor'} | ({'remove': 'Remove monitor'} if self._native_item else {})
        return self.async_show_form(step_id='native_area_edit', data_schema=vol.Schema({
            vol.Required('name', default=item['name']): str,
            vol.Required('origin', default=item['origin']): select(origins),
            vol.Required('fuel', default=item['fuel']): select({key: label(key) for key in DEFAULTS}),
            vol.Required('radius', default=item['radius']): selector.NumberSelector(
                selector.NumberSelectorConfig(min=.1, max=500, step='any', mode=selector.NumberSelectorMode.BOX, unit_of_measurement='km')),
            vol.Required('action', default='save'): select(actions)}))

    async def async_step_native_statistics(self, user_input=None):
        try:
            coordinator, _ = await self._native_context()
            if user_input is not None:
                if set(user_input) != {'fuel', 'jurisdiction', 'sensors'}:
                    raise ValueError('invalid_statistics')
                await coordinator.mutate('statistics_save', {'revision': self._native_revision,
                    'value': dict(user_input)})
                return await self.async_step_native_management()
            self._native_revision = coordinator.config['revision']
            item = coordinator.config['statistics'] or {'fuel': 'premium_diesel', 'jurisdiction': 'AU', 'sensors': False}
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        return self.async_show_form(step_id='native_statistics', data_schema=vol.Schema({
            vol.Required('fuel', default=item['fuel']): select({key: label(key) for key in DEFAULTS}),
            vol.Required('jurisdiction', default=item['jurisdiction']): select(
                {'AU': 'All configured Australian coverage', **dict(consumer_settings.JURISDICTIONS)}),
            vol.Required('sensors', default=item['sensors']): bool}))

    async def async_step_native_delete(self, user_input=None):
        try:
            coordinator, _ = await self._native_context()
            if user_input is not None:
                if user_input != {'confirm': True}:
                    return await self.async_step_native_management()
                operation, identity, revision = self._native_delete
                await coordinator.mutate(operation, {'revision': revision, 'value': {'id': identity}})
                return await self.async_step_native_management()
        except (ValueError, TypeError, KeyError) as error:
            return self._native_failure(error)
        return self.async_show_form(step_id='native_delete',
            data_schema=vol.Schema({vol.Required('confirm', default=False): bool}))
