"""Provision ONLY a new ephemeral runner fixture; never repair existing paths."""
import os
from pathlib import Path
import stat
import sys
import tempfile

def ancestors():
    for path in (Path('/'),Path('/var'),Path('/var/lib')):
        value=path.lstat()
        assert stat.S_ISDIR(value.st_mode) and not stat.S_ISLNK(value.st_mode)
        assert value.st_uid==0 and not value.st_mode&0o022
        assert not set(os.listxattr(path))&{'system.posix_acl_access','system.posix_acl_default'}

if __name__=='__main__':
    uid,gid=map(int,sys.argv[1:]);assert os.name=='posix' and os.geteuid()==0 and uid>0
    ancestors();home=Path(tempfile.mkdtemp(prefix='fpa-startup04-',dir='/var/lib'))
    assert home.parent==Path('/var/lib') and not home.is_symlink()
    os.chown(home,uid,gid);os.chmod(home,0o700)
    foreign=home/'foreign-owner';foreign.mkdir(mode=0o700)
    print(home)
