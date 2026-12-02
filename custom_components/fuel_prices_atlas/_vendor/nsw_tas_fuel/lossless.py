"""Opt-in native documents; no canonical, geographic or temporal interpretation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError("Non-JSON numeric constant")


@dataclass(frozen=True)
class NativeDocument:
    """Native JSON and original decoded text, deliberately excluded from repr.

    Objects retain field presence and list order; no rows are joined or dropped.
    Fractional JSON tokens use Decimal and integer tokens remain int. Numeric
    price fields additionally use Decimal, including integer-valued prices.
    Textual prices remain text. Raw text retains numeric spelling and whitespace.
    Payloads are caller-owned mutable dictionaries, not validated domain DTOs.
    No completeness, account, timezone or authority claim is attached.
    """

    data: dict[str, Any] = field(repr=False)
    raw_text: str = field(repr=False)
    endpoint: str | None = None
    requested_states: tuple[str, ...] | None = None
    requested_state: str | None = None

    @classmethod
    def parse(cls, text: str) -> NativeDocument:
        """Decode without float conversion; reject ambiguous/non-JSON objects."""
        data = json.loads(
            text,
            parse_float=Decimal,
            object_pairs_hook=_object,
            parse_constant=_invalid_constant,
        )
        if not isinstance(data, dict):
            raise ValueError("Expected a native JSON object")  # noqa: TRY004 - invalid JSON schema
        rows = data.get("prices")
        if isinstance(rows, list):
            for row in rows:
                if isinstance(row, dict) and type(row.get("price")) is int:
                    row["price"] = Decimal(row["price"])
        return cls(data=data, raw_text=text)
