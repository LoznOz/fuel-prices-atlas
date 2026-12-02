
# FPA Configuration & Capability Contract — v0.14

## User model
> Evolution note - 7 October 2026: [v0.33](FPA_ARCHITECTURE_AND_UX_v0.33.md) adds editable durable-resource UX and
> fixed-coordinate v1 location inputs. Provider-native history capability below is separate from approved opt-in
> FPA semantic history; HA config flows and history storage are not implemented by that approval.

FPA is not configured as "all Australia or nothing". A user enables only the jurisdictions/providers they need.
Typical valid installations include NSW only, NSW+QLD near the border, or several providers for travel.

Providers can be added, reconfigured or removed later without rebuilding unrelated provider configuration.

## Credential ownership
Credentials belong to the individual Home Assistant user/installation. FPA does not operate a shared credential pool
or central data-distribution service. This is the architectural default; jurisdiction approval still governs whether
a particular provider permits individual credentials.

## Configuration declaration
A provider declares:
- provider identity and friendly name;
- jurisdictions it can serve;
- credential fields HA must collect;
- capability information separately from credentials.

The declaration tells HA **what to ask for**. Authentication code still belongs to the provider adapter.

Example:
- FuelCheck: Client ID + Client secret;
- SAFPIS: Subscriber token;
- Queensland Direct API: Subscriber token.

The latter two credential shapes are technically documented, but individual household eligibility remains externally
gated pending responses from SA CBS and Fuel Prices Queensland.

## HA flow
A future HA Config Flow should:
1. let the user choose/add a provider or jurisdiction;
2. render only that provider's declared credential fields;
3. validate through the provider adapter;
4. create/update that provider configuration independently;
5. allow another provider to be added later;
6. allow provider removal without disturbing other providers.

Do not create one giant national form containing credentials for every state.

## Capability separation
Credentials answer "how may this installation authenticate?"
Capabilities answer "what can this provider do?"

These must remain separate. For example, future-effective pricing, history, availability and server-side radius search
are provider capabilities and must not be inferred from credential type.

## Cross-border searches
A search may use multiple enabled providers. Missing credentials for an unconfigured jurisdiction are not an error in
an otherwise valid installation; the response must instead make provider coverage/completeness intelligible.

## Secrets
Secret values must not be exposed through diagnostics, logs, entity attributes or exported configuration summaries.
Configuration contracts may expose field names/labels, never values.

## UI principle
The setup experience should be progressive and provider-aware: configure what the user needs now, then add/remove
jurisdictions later. This supports single-state users without penalising border/travel users.
