"""Export public native metadata for isolated review; never access HA storage."""
import json
from pathlib import Path
import sys

root=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root.parents[1]))
from custom_components.fuel_prices_atlas.provider_onboarding import catalog
from custom_components.fuel_prices_atlas.fuelcheck_connection import DEFINITION as FAMILY
from custom_components.fuel_prices_atlas.provider_runtime import DEFINITIONS
from custom_components.fuel_prices_atlas.nt_runtime import DEFINITION as NT
from custom_components.fuel_prices_atlas.wa_support import PERSONAL_USE, ATTRIBUTION, TERMS_URL
print(json.dumps(dict(providers=catalog((FAMILY,*DEFINITIONS,NT)),
    compliance=json.loads((root/'provider_compliance.json').read_text(encoding='utf-8')),
    wa=dict(personal_use=PERSONAL_USE,attribution=ATTRIBUTION,terms_url=TERMS_URL))))
