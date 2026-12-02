
from __future__ import annotations
import asyncio
from dataclasses import dataclass
from typing import Any
from .core_contract import ProviderBatch
from .repository import InMemoryRepository

@dataclass(slots=True)
class FPAClient:
    providers: tuple[Any,...]
    repository: InMemoryRepository

    async def async_refresh_all(self) -> tuple[ProviderBatch,...]:
        batches=await asyncio.gather(*(p.async_fetch_prices() for p in self.providers))
        for batch in batches:
            self.repository.apply_batch(batch)
        return tuple(batches)
