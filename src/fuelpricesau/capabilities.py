from dataclasses import dataclass

@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    current_prices: bool = True
    future_prices: bool = False
    delayed_prices: bool = False
    history: bool = False
    availability: bool = False
    reference_products: bool = False
    server_side_radius_search: bool = False
    bulk_acquisition: bool = False
