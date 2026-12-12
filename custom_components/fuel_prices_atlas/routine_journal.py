"""Durable v2 journal head and bounded tail using the private store boundary."""

from datetime import datetime
from pathlib import Path
import os

from .fuelcheck_storage import PrivateDirectory, StorageError, decode, digest, encode
from .routine_sequence import CheckpointAnchor, checkpoint_bytes, read_checkpoint, replay_tail

FENCE = 'retired-by-routine-v2.json'
HEAD = 'head.json'
ACTIVE = 'authority-committed.json'
RETIREMENT = 'retirement-authorised.json'
SLOTS = ('checkpoint-0.json', 'checkpoint-1.json')
TAIL_LIMIT = 256
MAX_BYTES = 32 * 1024 * 1024


class Directory(PrivateDirectory):
    """Atomic replacement restricted to the v2 journal files."""

    def replace_record(self, name, raw):
        if name not in (HEAD, *SLOTS) or len(raw) > MAX_BYTES:
            raise StorageError('routine_v2_record_invalid')
        stage = 'stage-' + name
        if stage in self.names():
            self._check_artifact(stage)
            directory = self.directory
            directory.check()
            if os.name == 'nt':
                os.unlink(directory.path / stage)
            else:
                os.unlink(stage, dir_fd=directory.fd)
                os.fsync(directory.fd)
        self.write_once(stage, raw)
        self._replace_stage(stage, name)

    def _check_artifact(self,name):
        if os.name=='nt':
            self.read(name)
        else:
            fd=self.directory._open_read(name)
            os.close(fd)

    def _replace_stage(self, stage, name):
        if name not in (HEAD, *SLOTS) or stage != 'stage-' + name:
            raise StorageError('routine_v2_record_invalid')
        directory = self.directory
        directory.check()
        self._check_artifact(stage)
        if name in self.names():
            self._check_artifact(name)
        if os.name == 'nt':
            os.replace(directory.path / stage, directory.path / name)
        else:
            os.replace(stage, name, src_dir_fd=directory.fd, dst_dir_fd=directory.fd)
            os.fsync(directory.fd)
        directory.check()


class Journal:
    """The caller serialises all operations under the legacy provider lock."""

    def __init__(self, path, origin, *, create=False):
        self.io = Directory(Path(path), create=create)
        self.origin = origin
        self.binding = digest(encode(origin))

    def close(self):
        self.io.close()

    def retirement_enabled(self):
        if RETIREMENT not in self.io.names():
            return False
        if decode(self.io.read(RETIREMENT)) != self.retirement_authority():
            raise StorageError('routine_v2_retirement_authority_invalid')
        return True

    def retirement_authority(self):
        return dict(schema='fpa.routine.retirement.v2',origin=self.binding)


    def _read_head(self):
        data = decode(self.io.read(HEAD))
        if not isinstance(data, dict) or set(data) != {'record', 'sha256'}:
            raise StorageError('routine_v2_head_invalid')
        record = data['record']
        if (not isinstance(record, dict) or
                set(record) != {'schema', 'origin', 'slot', 'checkpoint_sha256', 'tip', 'digest', 'tail'} or
                record['schema'] != 'fpa.routine.head.v2' or record['origin'] != self.binding or
                digest(encode(record)) != data['sha256'] or type(record['slot']) is not int or
                record['slot'] not in (0, 1) or not isinstance(record['tail'], list) or
                len(record['tail']) > TAIL_LIMIT):
            raise StorageError('routine_v2_head_invalid')
        return record

    def _save_head(self, record):
        raw = encode({'record': record, 'sha256': digest(encode(record))})
        self.io.replace_record(HEAD, raw)
        if self.io.read(HEAD) != raw:
            raise StorageError('routine_v2_head_unverified')

    def load(self):
        head = self._read_head()
        raw = self.io.read(SLOTS[head['slot']])
        if digest(raw) != head['checkpoint_sha256']:
            raise StorageError('routine_v2_checkpoint_mismatch')
        anchor, projection = read_checkpoint(raw, self.origin, encode=encode, decode=decode)
        last_at = projection.get('last_at')
        tail, tip_hash = replay_tail(
            anchor, ((sequence, encode(record)) for sequence, record in head['tail']),
            decode=decode, limit=TAIL_LIMIT, expected_tip=head['tip'],
            expected_digest=head['digest'], last_at=datetime.fromisoformat(last_at) if last_at else None,
        )
        return anchor, projection, tail, tip_hash, head

    def checkpoint(self, anchor, projection, *, previous=None, refresh_prepared=False):
        if previous is None:
            if HEAD in self.io.names():
                raise StorageError('routine_v2_already_prepared')
            slot = 0
        else:
            if refresh_prepared:
                if ACTIVE in self.io.names() or previous['tail'] or anchor.tip < previous['tip']:
                    raise StorageError('routine_v2_preparation_not_inert')
            if (self._read_head() != previous or not refresh_prepared and
                    (anchor.tip != previous['tip'] or anchor.digest != previous['digest'])):
                raise StorageError('routine_v2_checkpoint_stale')
            slot = 1 - previous['slot']
        raw = checkpoint_bytes(self.origin, anchor, projection, encode=encode)
        self.io.replace_record(SLOTS[slot], raw)
        if self.io.read(SLOTS[slot]) != raw:
            raise StorageError('routine_v2_checkpoint_unverified')
        self._save_head(dict(schema='fpa.routine.head.v2', origin=self.binding, slot=slot,
                             checkpoint_sha256=digest(raw), tip=anchor.tip, digest=anchor.digest, tail=[]))

    def append(self, head, event):
        if len(head['tail']) >= TAIL_LIMIT:
            raise StorageError('routine_v2_checkpoint_required')
        if self._read_head() != head:
            raise StorageError('routine_v2_head_changed')
        sequence = head['tip'] + 1
        record = dict(schema='fpa.routine.event.v1', previous=head['digest'], payload=event)
        self._save_head(dict(head, tip=sequence, digest=digest(encode(record)),
                             tail=[*head['tail'], [sequence, record]]))
        return sequence
