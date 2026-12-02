"""Atomic exact repository + canonical lifecycle generation.

    Independent native/common attempt accounting is not rolled back or stored in
    this checkpoint. No scheduler, history owner or polling policy is added.
"""
from datetime import date
from pathlib import Path

from .exact_prices import aware
from .exact_repository_store import (ExactStoreError, decode_exact_repository, encode_exact_repository,
                                     read_json, read_stamp, shape, write_atomic)
from .refresh import RefreshState
from .state_store import encode_refresh_state

SCHEMA = "fpa.exact_checkpoint"
VERSION = 1
STATE_FIELDS = ("schema_version", "provider_day", "full_completed_for_day", "last_successful_incremental",
                "last_reference_success", "consecutive_failures")


def _state(value):
    if type(value) is not RefreshState:
        raise ExactStoreError("Typed lifecycle state required")
    if value.provider_day is not None and type(value.provider_day) is not date:
        raise ExactStoreError("Invalid provider day")
    if (type(value.full_completed_for_day) is not bool or type(value.consecutive_failures) is not int
        or value.consecutive_failures < 0):
        raise ExactStoreError("Invalid lifecycle flags")
    aware(value.last_successful_incremental, optional=True)
    aware(value.last_reference_success, optional=True)
    return encode_refresh_state(value)


def _read_state(value):
    shape(value, STATE_FIELDS)
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ExactStoreError("Invalid lifecycle schema")
    day = value["provider_day"]
    if day is not None and type(day) is not str:
        raise ExactStoreError("Invalid provider day")
    state = RefreshState(date.fromisoformat(day) if day is not None else None,
        value["full_completed_for_day"], read_stamp(value["last_successful_incremental"]),
        read_stamp(value["last_reference_success"]), value["consecutive_failures"])
    _state(state)
    return state


class ExactCheckpoint:
    def __init__(self, path):
        self.path = Path(path)

    def save(self, repo, state):
        repository=encode_exact_repository(repo)
        payload = {"schema": SCHEMA, "version": repository['version'],
                   "repository": repository, "canonical_state": _state(state)}
        write_atomic(self.path, payload)

    def load(self):
        try:
            value = read_json(self.path.read_text(encoding="utf-8"))
            shape(value, ("schema", "version", "repository", "canonical_state"))
            if (value["schema"] != SCHEMA or type(value["version"]) is not int or value["version"] not in (1,2)
                or type(value['repository']) is not dict or type(value['repository'].get('version')) is not int
                or value['repository']['version']!=value['version']):
                raise ExactStoreError("Unsupported exact checkpoint")
            repo = decode_exact_repository(value["repository"])
            state = _read_state(value["canonical_state"])
            return repo, state
        except (OSError, UnicodeError, ValueError, TypeError, KeyError, ArithmeticError):
            raise ExactStoreError("Exact checkpoint unavailable or invalid") from None
