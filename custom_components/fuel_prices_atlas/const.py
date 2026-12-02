"""Stage 1 configuration constants; no provider acquisition policy."""

from .resource_schema import DEFAULT_RADIUS_KM, SCHEMA_VERSION

DOMAIN = "fuel_prices_atlas"
LEGACY_DOMAIN = "fuel_prices_au"
OWNER_UNIQUE_ID = "fpa-resource-owner"
LOCATION_TYPE = "saved_location"
SIGNAL = f"{DOMAIN}_configuration_changed"
