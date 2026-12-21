"""Incremental, read-only inventory of known FPA-owned HA storage locations.

Directory descriptors are pinned, links and other-device boundaries are not
followed, and file contents are never read. Same-device bind mounts cannot be
identified by device number alone. The result is not a snapshot.
"""
from datetime import UTC, datetime
import os
import re
import stat
import time

ROOTS = {
    'fuel_prices_au_routine_v1': 'Routine provider data',
    'fuel_prices_au_private': 'Legacy provider data',
    'fuel_prices_au_private_managed_v1': 'Managed legacy provider data',
    'fuel_prices_au_validation_v1': 'Validation data',
}
STORE_PREFIX = 'fuel_prices_atlas.'
MAX_ENTRIES = 100_000
MAX_DEPTH = 16
SLICE_ENTRIES = 256
SLICE_SECONDS = 0.05
MAX_SECONDS = 30


class Inventory:
    def __init__(self, storage_path):
        self.started = time.monotonic()
        self.started_at = datetime.now(UTC).isoformat()
        self.stack = []
        self.count = 0
        self.rows = {}
        self.issues = set()
        self.complete = False
        self.root_device = None
        self.storage_path = storage_path
        self.opened = False

    def _open(self):
        self.opened = True
        try:
            if os.name != 'posix':
                raise OSError('unsupported platform')
            fd = os.open(self.storage_path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                self.root_device = os.fstat(fd).st_dev
            except BaseException:
                os.close(fd)
                raise
            self._push(fd, None)
        except OSError:
            self.root_device = None
            self.issues.add('storage unavailable')

    def _push(self, fd, category):
        try:
            entries = os.scandir(fd)
        except BaseException:
            os.close(fd)
            raise
        self.stack.append((fd, entries, category))

    def close(self):
        while self.stack:
            fd, entries, _ = self.stack.pop()
            entries.close()
            os.close(fd)

    def step(self):
        if not self.opened:
            self._open()
        start = time.monotonic()
        processed = 0
        while self.stack and processed < SLICE_ENTRIES and time.monotonic() - start < SLICE_SECONDS:
            if self.count >= MAX_ENTRIES or time.monotonic() - self.started >= MAX_SECONDS:
                self.issues.add('measurement limit reached')
                self.close()
                break
            fd, entries, category = self.stack[-1]
            try:
                entry = next(entries)
            except StopIteration:
                entries.close()
                os.close(fd)
                self.stack.pop()
                continue
            except OSError:
                self.issues.add('directory unreadable or changed')
                entries.close()
                os.close(fd)
                self.stack.pop()
                continue
            processed += 1
            self.count += 1
            if category is None:
                if entry.name in ROOTS:
                    child_category = ROOTS[entry.name]
                elif entry.name.startswith(STORE_PREFIX):
                    child_category = 'Home Assistant FPA stores'
                else:
                    continue
            else:
                child_category = category
            try:
                info = entry.stat(follow_symlinks=False)
                if info.st_dev != self.root_device:
                    self.issues.add('directory or file on another filesystem')
                    continue
                if stat.S_ISDIR(info.st_mode):
                    if category is None and entry.name not in ROOTS:
                        self.issues.add('unexpected FPA store directory')
                        continue
                    if len(self.stack) >= MAX_DEPTH:
                        self.issues.add('directory depth limit')
                        continue
                    child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                    try:
                        opened = os.fstat(child)
                    except BaseException:
                        os.close(child)
                        raise
                    if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
                        os.close(child)
                        self.issues.add('directory changed during measurement')
                        continue
                    self._push(child, child_category)
                elif stat.S_ISREG(info.st_mode):
                    if category is None and entry.name in ROOTS:
                        self.issues.add('expected directory is not a directory')
                        continue
                    if info.st_nlink != 1:
                        self.issues.add('shared hard-linked files excluded')
                        continue
                    if category is not None and re.fullmatch(r'body-[0-9a-f]{64}\.bin', entry.name):
                        child_category += ' — source bodies'
                    elif category is not None and re.fullmatch(r'e-[0-9]+\.json', entry.name):
                        child_category += ' — journal events'
                    elif category is not None:
                        child_category += ' — other files'
                    row = self.rows.setdefault(child_category, {'files': 0, 'logical_bytes': 0, 'allocated_bytes': 0})
                    row['files'] += 1
                    row['logical_bytes'] += info.st_size
                    blocks = getattr(info, 'st_blocks', None)
                    if type(blocks) is not int or blocks < 0:
                        row['allocated_bytes'] = None
                    elif row['allocated_bytes'] is not None:
                        row['allocated_bytes'] += blocks * 512
                else:
                    self.issues.add('links or special files excluded')
            except OSError:
                self.issues.add('entry unreadable or changed')
        if not self.stack:
            self.complete = not self.issues
        return not self.stack

    def result(self):
        rows = [{'category': name, **row} for name, row in sorted(self.rows.items())]
        available = self.root_device is not None
        return {'started_at': self.started_at, 'measured_at': datetime.now(UTC).isoformat(),
                'coverage': 'complete' if self.complete else 'partial', 'issues': sorted(self.issues),
                'categories': rows, 'files': sum(row['files'] for row in rows) if available else None,
                'logical_bytes': sum(row['logical_bytes'] for row in rows) if available else None,
                'allocated_bytes': (sum(row['allocated_bytes'] for row in rows)
                                    if available and all(row['allocated_bytes'] is not None for row in rows) else None)}
