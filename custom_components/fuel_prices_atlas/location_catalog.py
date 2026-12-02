"""Read-only projection of native Saved Location subentries; never a second store."""
from . import resource_schema as schema
from .const import LOCATION_TYPE


def saved_places(owner):
    if owner is None:
        return ()
    schema.owner(owner.data)
    places = []
    for subentry in owner.subentries.values():
        if subentry.subentry_type != LOCATION_TYPE:
            continue
        schema.location(subentry.data)
        # Native Rename changes the subentry title, not its configuration data.
        places.append((subentry.data['resource_id'], schema.name(subentry.title),
                       subentry.data['latitude'], subentry.data['longitude']))
    return tuple(places)
