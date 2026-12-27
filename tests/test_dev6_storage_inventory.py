"""Synthetic inventory coverage and safety checks; native POSIX tests remain required."""
import stat
from types import SimpleNamespace

from custom_components.fuel_prices_atlas import storage_inventory as inventory


class FakeOS:
    name = 'posix'
    O_RDONLY = 1
    O_DIRECTORY = 2
    O_NOFOLLOW = 4

    def __init__(self):
        self.paths = {0: {
            'fuel_prices_au_routine_v1': {'QLD': {
                'body-' + 'a' * 64 + '.bin': (stat.S_IFREG, 300, 1),
                'journal': {'e-1.json': (stat.S_IFREG, 10, 1)},
                'shared': (stat.S_IFREG, 100, 2),
                'link': (stat.S_IFLNK, 1, 1),
            }},
            'fuel_prices_atlas.identity_example': (stat.S_IFREG, 200, 1),
            'home-assistant_v2.db': (stat.S_IFREG, 9999, 1),
        }}
        self.next_fd = 1

    def open(self, name, flags, dir_fd=None):
        assert flags & self.O_NOFOLLOW
        if dir_fd is None:
            return 0
        value = self.paths[dir_fd][name]
        assert isinstance(value, dict)
        fd = self.next_fd
        self.next_fd += 1
        self.paths[fd] = value
        return fd

    def fstat(self, fd):
        return SimpleNamespace(st_dev=1, st_ino=fd if fd else 0)

    def close(self, fd):
        pass

    def scandir(self, fd):
        parent = self.paths[fd]
        owner = self
        class Entry:
            def __init__(self, name, value):
                self.name, self.value = name, value
            def stat(self, follow_symlinks):
                assert not follow_symlinks
                if isinstance(self.value, dict):
                    # The child receives the next descriptor when opened.
                    return SimpleNamespace(st_mode=stat.S_IFDIR, st_dev=1, st_ino=owner.next_fd)
                mode, size, links = self.value
                return SimpleNamespace(st_mode=mode, st_size=size, st_nlink=links, st_blocks=1, st_dev=1)
        class Entries:
            def __init__(self):
                self.it = iter(Entry(name, value) for name, value in parent.items())
            def __next__(self):
                return next(self.it)
            def close(self):
                pass
        return Entries()


def test_inventory_slices_known_roots_and_excludes_shared_files(monkeypatch):
    monkeypatch.setattr(inventory, 'os', FakeOS())
    monkeypatch.setattr(inventory, 'SLICE_ENTRIES', 1)
    scan = inventory.Inventory('/synthetic/.storage')
    steps = 0
    while not scan.step():
        steps += 1
        assert steps < 30
    result = scan.result()
    assert steps > 3
    assert result['coverage'] == 'partial'
    assert result['files'] == 3 and result['logical_bytes'] == 510
    assert result['allocated_bytes'] == 1536
    assert set(result['issues']) == {'links or special files excluded', 'shared hard-linked files excluded'}
    assert {row['category'] for row in result['categories']} == {
        'Routine provider data — source bodies', 'Routine provider data — journal events',
        'Home Assistant FPA stores'}


def test_unavailable_storage_is_not_reported_as_zero(monkeypatch):
    monkeypatch.setattr(inventory, 'os', SimpleNamespace(name='nt'))
    scan=inventory.Inventory('synthetic')
    assert scan.step()
    result=scan.result()
    assert result['coverage']=='partial' and result['issues']==['storage unavailable']
    assert result['files'] is result['logical_bytes'] is result['allocated_bytes'] is None
