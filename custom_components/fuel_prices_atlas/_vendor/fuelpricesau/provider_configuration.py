
from __future__ import annotations
from .configuration import CredentialField, CredentialKind, ProviderConfiguration
from .models import ProviderId

# These are configuration-shape contracts only. They do not grant access or assert
# that an individual-user registration model has been approved by the jurisdiction.
FUELCHECK = ProviderConfiguration(
    provider=ProviderId("fuelcheck"),
    display_name="NSW FuelCheck",
    jurisdictions=frozenset({"NSW","ACT","TAS"}),
    credential_fields=(
        CredentialField("client_id","Client ID",CredentialKind.TEXT),
        CredentialField("client_secret","Client secret",CredentialKind.SECRET),
    ),
)

# SA/QLD shapes follow their published Direct API authentication mechanism.
# User-owned credential eligibility remains externally gated pending authority replies.
SAFPIS = ProviderConfiguration(
    provider=ProviderId("safpis_sa"),
    display_name="SA Fuel Pricing Information Scheme",
    jurisdictions=frozenset({"SA"}),
    credential_fields=(CredentialField("subscriber_token","Subscriber token"),),
)

QLD = ProviderConfiguration(
    provider=ProviderId("qld_fpps"),
    display_name="Fuel Prices Queensland",
    jurisdictions=frozenset({"QLD"}),
    credential_fields=(CredentialField("subscriber_token","Subscriber token"),),
)

def by_id() -> dict[ProviderId, ProviderConfiguration]:
    return {x.provider:x for x in (FUELCHECK,SAFPIS,QLD)}
