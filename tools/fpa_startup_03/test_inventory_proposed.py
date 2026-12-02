"""Synthetic-only acceptance: metadata access, privacy, refusal and race handling."""
import builtins
import io
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import pytest
from tools.fpa_startup_03 import inventory_proposed as inv

def fixture(tmp_path):
    root=tmp_path/'authored-config'
    for _,_,name in inv.NAMESPACES:(root/'.storage'/name).mkdir(parents=True,exist_ok=True)
    directory=root/'.storage'/inv.NAMESPACES[0][2]
    (directory/('body-'+'a'*64+'.bin')).write_bytes(b'SYNTHETIC SECRET BODY')
    day=directory/'2026-11-29';day.mkdir();(day/'e-000000001.json').write_bytes(b'SYNTHETIC SECRET JOURNAL')
    (root/'.storage'/'unrelated-credentials').write_text('SECRET CREDENTIALS')
    return root,directory

def test_aggregate_without_content_access_or_output_leak(tmp_path,monkeypatch):
    root,directory=fixture(tmp_path)
    expected=sum(p.stat().st_size for p in directory.rglob('*') if p.is_file())
    def forbidden(*a,**k):raise AssertionError('content open or process forbidden')
    monkeypatch.setattr(builtins,'open',forbidden);monkeypatch.setattr(io,'open',forbidden)
    monkeypatch.setattr(subprocess,'Popen',forbidden)
    original=os.open
    def only_directory(path,flags,*a,**kw):
        assert os.name!='nt' and flags & os.O_DIRECTORY
        assert not flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT)
        return original(path,flags,*a,**kw)
    monkeypatch.setattr(os,'open',only_directory)
    result=inv.inventory(str(root));assert result['complete'],result
    row=result['namespaces'][0]
    assert (row['files'],row['body_files'],row['journal_files'],row['shards'])==(2,1,1,1)
    assert row['logical_bytes']==expected
    text=json.dumps(result)
    for secret in ('SECRET',str(root),'2026-11-29','a'*64,'unrelated-credentials'):
        assert secret not in text
    assert result['unavailable']  # No inferred payload workload dimensions.

@pytest.mark.parametrize('root',['','relative/config','/','../config','/config/../other','/config/*','/config/.storage'])
def test_unsafe_root_refused_without_traversal(root,monkeypatch):
    monkeypatch.setattr(inv,'Directory',lambda *a,**k:pytest.fail('unsafe traversal'))
    assert not inv.inventory(root)['complete']

def test_missing_storage_and_unknown_file_are_incomplete(tmp_path):
    root=tmp_path/'empty';root.mkdir()
    assert inv.inventory(str(root))['status']=='storage_absent'
    root,directory=fixture(tmp_path/'populated');(directory/'secret-unknown').write_text('not opened')
    result=inv.inventory(str(root));assert not result['complete']
    assert result['namespaces'][0]['unknown_entries']==1
    assert 'secret-unknown' not in json.dumps(result)

@pytest.mark.parametrize('fault',['link','reparse','hardlink','special'])
def test_unsafe_metadata_refused(fault):
    import stat
    value=SimpleNamespace(st_mode=stat.S_IFREG,st_nlink=1,st_file_attributes=0)
    if fault=='link':value.st_mode=stat.S_IFLNK
    elif fault=='reparse':value.st_file_attributes=0x400
    elif fault=='hardlink':value.st_nlink=2
    else:value.st_mode=stat.S_IFIFO
    with pytest.raises(inv.Unsafe):inv.safe_stat(value)

def test_native_hardlink_refused(tmp_path):
    root,directory=fixture(tmp_path);body=next(directory.glob('body-*'))
    os.link(body,directory/('body-'+'b'*64+'.bin'))
    result=inv.inventory(str(root));assert not result['complete']
    assert result['namespaces'][0]['status']=='special_or_hardlinked_file'

def test_native_junction_or_symlink_not_followed(tmp_path):
    root,directory=fixture(tmp_path);outside=tmp_path/'outside';outside.mkdir()
    link=directory/'2026-11-28'
    if os.name=='nt':
        subprocess.run(['cmd','/c','mklink','/J',str(link),str(outside)],check=True,capture_output=True)
    else:link.symlink_to(outside,target_is_directory=True)
    try:
        result=inv.inventory(str(root));assert not result['complete']
        assert result['namespaces'][0]['status']=='link_or_reparse'
    finally:
        # Only the explicitly created link; never recursive traversal.
        if os.name=='nt':link.rmdir()
        else:link.unlink()

@pytest.mark.parametrize('failure',['changed','unreadable','limit'])
def test_unstable_unreadable_and_bounded_inventory(tmp_path,monkeypatch,failure):
    root,directory=fixture(tmp_path)
    if failure=='changed':monkeypatch.setattr(inv.Directory,'changed',lambda self:True)
    elif failure=='limit':monkeypatch.setattr(inv,'LIMIT',0)
    else:
        original=inv.Directory.entries
        def denied(self):
            if self.path==directory:raise PermissionError('private path should not leak')
            return original(self)
        monkeypatch.setattr(inv.Directory,'entries',denied)
    result=inv.inventory(str(root));assert not result['complete']
    assert 'private path' not in json.dumps(result)

def test_windows_network_root_refused(tmp_path,monkeypatch):
    if os.name=='nt':
        assert inv.inventory(r'\\server\share\config')['status']=='native_fixed_disk_required'
    else:
        # POSIX root validation is independent; no fake Windows native test claim.
        with pytest.raises(inv.Unsafe):inv.validate_root('relative')

def test_namespace_ancestor_link_refused_before_enumeration(tmp_path,monkeypatch):
    root,directory=fixture(tmp_path)
    source=root/'.storage'/'fuel_prices_au_routine_v1'
    moved=root/'authored-moved';source.rename(moved)
    if os.name=='nt':
        subprocess.run(['cmd','/c','mklink','/J',str(source),str(moved)],check=True,capture_output=True)
    else:source.symlink_to(moved,target_is_directory=True)
    visited=[];original=inv.Directory.entries
    def record(self):visited.append(self.path);return original(self)
    monkeypatch.setattr(inv.Directory,'entries',record)
    try:
        result=inv.inventory(str(root));assert not result['complete']
        # POSIX O_NOFOLLOW|O_DIRECTORY refuses the link in the kernel before
        # metadata classification. Windows opens the reparse itself and names it.
        reason='link_or_reparse' if os.name=='nt' else 'unavailable_or_changed'
        assert all(r['status']==reason for r in result['namespaces'][:5])
        assert all(r['files']==0 for r in result['namespaces'][:5])
        assert not any(path.is_relative_to(source) for path in visited)
    finally:
        if os.name=='nt':source.rmdir()
        else:source.unlink()

def test_live_directory_pin_prevents_windows_replacement_or_detects_posix_replacement(tmp_path):
    root,directory=fixture(tmp_path)
    with inv.Directory(directory) as pinned:
        replacement=directory.with_name('authored-replaced')
        if os.name=='nt':
            with pytest.raises(OSError):directory.rename(replacement)
            assert not pinned.changed()
        else:
            directory.rename(replacement)
            directory.mkdir()
            assert pinned.changed()

def test_scan_only_fixed_namespaces(tmp_path,monkeypatch):
    root,directory=fixture(tmp_path);visited=[];original=inv.Directory.entries
    def record(self):visited.append(self.path);return original(self)
    monkeypatch.setattr(inv.Directory,'entries',record)
    assert inv.inventory(str(root))['complete']
    expected={root/'.storage'/name for _,_,name in inv.NAMESPACES}
    expected.add(directory/'2026-11-29')
    assert set(visited)==expected
    assert root/'.storage' not in visited
