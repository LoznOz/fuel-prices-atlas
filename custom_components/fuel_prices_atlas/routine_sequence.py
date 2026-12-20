"""Absolute event addresses for legacy and checkpoint journal views."""

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
import hashlib
import re


def sequence_tip(state):
    return state['events'].tip if isinstance(state['events'], EventView) else len(state['events'])


def numbered_events(state):
    events = state['events']
    return iter(events.numbered) if isinstance(events, EventView) else enumerate(events, 1)


def reversed_events(state):
    events = state['events']
    if isinstance(events, EventView):
        return reversed(events.numbered)
    return zip(range(len(events), 0, -1), reversed(events))


def event_at(state, sequence):
    events = state['events']
    if isinstance(events, EventView):
        return events.at(sequence)
    if type(sequence) is not int or not 1 <= sequence <= len(events):
        raise ValueError('routine_event_address_invalid')
    return events[sequence - 1]


@dataclass(frozen=True)
class EventView(Sequence):
    """Ordered retained evidence. Sequence addresses never depend on retention."""

    tip: int
    numbered: tuple

    def __post_init__(self):
        if type(self.tip) is not int or self.tip < 0:
            raise ValueError('routine_event_tip_invalid')
        previous = 0
        for sequence, event in self.numbered:
            if type(sequence) is not int or not previous < sequence <= self.tip:
                raise ValueError('routine_event_address_invalid')
            if not isinstance(event, dict):
                raise ValueError('routine_event_invalid')
            previous = sequence

    def __len__(self):
        return len(self.numbered)

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(event for _, event in self.numbered[index])
        return self.numbered[index][1]

    def __iter__(self):
        return (event for _, event in self.numbered)

    def at(self, sequence):
        if type(sequence) is not int or not 1 <= sequence <= self.tip:
            raise ValueError('routine_event_address_invalid')
        index = bisect_left(self.numbered, sequence, key=lambda entry: entry[0])
        if index == len(self.numbered) or self.numbered[index][0] != sequence:
            raise ValueError('routine_event_evidence_missing')
        return self.numbered[index][1]



@dataclass(frozen=True)
class CheckpointAnchor:
    tip: int
    digest: str | None

    def __post_init__(self):
        if type(self.tip) is not int or self.tip < 0:
            raise ValueError('routine_checkpoint_address_invalid')
        if (self.tip == 0 and self.digest is not None or
                self.tip > 0 and (not isinstance(self.digest, str) or
                                  re.fullmatch('[0-9a-f]{64}', self.digest) is None)):
            raise ValueError('routine_checkpoint_anchor_invalid')


def checkpoint_bytes(origin, anchor, projection, *, encode, canonical=False):
    """Encode an origin-bound checkpoint with independent checksum."""
    payload = dict(schema='fpa.routine.checkpoint.v2', origin=hashlib.sha256(encode(origin)).hexdigest(),
                   sequence=anchor.tip, digest=anchor.digest, projection=projection)
    payload_bytes=encode(payload)
    checksum=hashlib.sha256(payload_bytes).hexdigest()
    if canonical:
        # The caller's fixed sorted compact JSON encoder uses this exact outer
        # representation. Reuse the encoded payload instead of walking the
        # potentially large projection a second time.
        return b''.join((b'{"payload":',payload_bytes,b',"sha256":"',checksum.encode('ascii'),b'"}'))
    return encode(dict(payload=payload,sha256=checksum))


def read_checkpoint(raw, origin, *, encode, decode):
    """Validate the envelope. The caller validates the provider projection."""
    record = decode(raw)
    if not isinstance(record, dict) or set(record) != {'payload', 'sha256'}:
        raise ValueError('routine_checkpoint_integrity')
    payload = record['payload']
    if (not isinstance(payload, dict) or
            set(payload) != {'schema', 'origin', 'sequence', 'digest', 'projection'} or
            payload['schema'] != 'fpa.routine.checkpoint.v2' or
            record['sha256'] != hashlib.sha256(encode(payload)).hexdigest() or
            payload['origin'] != hashlib.sha256(encode(origin)).hexdigest() or
            not isinstance(payload['projection'], dict)):
        raise ValueError('routine_checkpoint_integrity')
    return CheckpointAnchor(payload['sequence'], payload['digest']), payload['projection']

def replay_tail(checkpoint, entries, *, decode, limit, expected_tip, expected_digest, last_at=None):
    """Verify a bounded contiguous tail against a previously validated anchor."""
    anchor = CheckpointAnchor(checkpoint.tip, checkpoint.digest)
    tip = anchor.tip
    previous = anchor.digest
    if type(limit) is not int or limit < 0:
        raise ValueError('routine_checkpoint_tail_limit')
    numbered = []
    for sequence, raw in entries:
        if len(numbered) >= limit:
            raise ValueError('routine_checkpoint_tail_limit')
        if type(sequence) is not int or sequence != tip + 1:
            raise ValueError('routine_chain_gap')
        record = decode(raw)
        if (not isinstance(record, dict) or set(record) != {'schema', 'previous', 'payload'} or
                record['schema'] != 'fpa.routine.event.v1' or record['previous'] != previous or
                not isinstance(record['payload'], dict)):
            raise ValueError('routine_chain_integrity')
        payload = record['payload']
        at = datetime.fromisoformat(payload['at'])
        if at.utcoffset() is None or last_at is not None and at < last_at:
            raise ValueError('routine_clock_conflict')
        last_at = at
        numbered.append((sequence, payload))
        previous = hashlib.sha256(raw).hexdigest()
        tip = sequence
    if type(expected_tip) is not int or expected_tip != tip or expected_digest != previous:
        raise ValueError('routine_checkpoint_tail_incomplete')
    return EventView(tip, tuple(numbered)), previous
