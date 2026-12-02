
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping, Protocol, runtime_checkable

@dataclass(frozen=True, slots=True)
class HTTPResponse:
    status: int
    data: Any
    headers: Mapping[str, str]

@runtime_checkable
class AsyncHTTPTransport(Protocol):
    async def request_json(
        self, method: str, url: str, *,
        headers: Mapping[str,str] | None=None,
        params: Mapping[str,str] | None=None,
        json_body: Mapping[str,object] | None=None,
        timeout_seconds: float=30.0,
    ) -> HTTPResponse: ...
