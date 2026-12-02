"""Trusted stdlib-only preparation, before any Core/application import.

Core asks platform for processor metadata. On Linux Python lazily invokes
`uname -p`. Resolve it once in the already isolated, unprivileged namespace,
verifying the root-owned ELF before/after. Runtime process permissions are not
expanded: the full audit guard is installed immediately afterwards.
"""
import os
from pathlib import Path
import platform
import shutil
import socket
import sys

def warm_processor():
    if sys.platform!='linux' or os.geteuid()==0 or os.geteuid()!=os.getuid():
        raise RuntimeError('core_prerequisite_requires_unprivileged_linux')
    executable=shutil.which('uname')
    if executable is None or Path(executable).resolve()!=Path('/usr/bin/uname').resolve():
        raise RuntimeError('core_prerequisite_unexpected_uname')
    from native_lookup import trusted_file
    before,_=trusted_file('/usr/bin/uname')
    platform.processor()
    after,_=trusted_file('/usr/bin/uname')
    if before!=after:raise RuntimeError('core_prerequisite_uname_changed')

def loopback_port():
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
        probe.bind(('127.0.0.1',0))
        port=probe.getsockname()[1]
    if not 1<=port<=65535:raise RuntimeError('core_prerequisite_invalid_http_port')
    return port
