"""Explicit platform selection; unsupported storage semantics fail closed."""
import os
import sys

if os.name=='nt':
    from ._storage_windows import Directory,Reader,Checkpoint
elif os.name=='posix' and sys.platform.startswith('linux'):
    from ._storage_posix import Directory,Reader,Checkpoint
else:
    raise RuntimeError('Private snapshot storage is not verified on this platform')
