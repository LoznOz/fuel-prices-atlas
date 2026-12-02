"""Test-only, exact stdlib libc-discovery command. Never a general process grant."""
from pathlib import Path
import ctypes.util, hashlib, os, socket, stat, subprocess, sys, sysconfig

_context = None
_count = 0

def request_matches(event, args, context):
    """Pure decision predicate, also exercised by independent negative controls."""
    return (event == 'subprocess.Popen' and type(args) is tuple and len(args) == 4
        and args[0] == '/sbin/ldconfig' and type(args[1]) is list
        and args[1] == ['/sbin/ldconfig', '-p'] and args[2] is None
        and type(args[3]) is dict and args[3] == {'LC_ALL': 'C', 'LANG': 'C'}
        and type(context) is dict
        and all(context.get(n) is True for n in ('linux', 'unprivileged', 'isolated', 'binary_trusted', 'stdlib_caller'))
        and context.get('library') == 'c')

UBUNTU_WRAPPER = '''#!/bin/sh
if test $# = 0 \\
 && test x"$LDCONFIG_NOTRIGGER" = x \\
 && test x"$DPKG_MAINTSCRIPT_PACKAGE" != x \\
 && dpkg-trigger --check-supported 2>/dev/null
then
 if dpkg-trigger --no-await ldconfig; then
  if test x"$LDCONFIG_TRIGGER_DEBUG" != x; then
   echo "ldconfig: wrapper deferring update (trigger activated)"
  fi
  exit 0
 fi
fi
exec /sbin/ldconfig.real "$@"'''

def ubuntu_wrapper_matches(raw):
    """Only Ubuntu's trigger wrapper; -p makes its first test false.

    Keep line boundaries and all executable tokens; permit indentation/comments.
    """
    try: text = raw.decode('ascii')
    except UnicodeError: return False
    if not text.startswith('#!/bin/sh\n'): return False
    def body(s):
        return [' '.join(line.split()) for line in s.splitlines() if line.strip() and not line.lstrip().startswith('#')]
    return body(text) == body(UBUNTU_WRAPPER)

def trusted_file(name, elf=True):
    path = Path(name).resolve(strict=True)
    for parent in [*reversed(path.parents), path]:
        info = parent.stat()
        if info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o7022:
            raise RuntimeError('native_lookup_untrusted_binary_ancestry')
        if any('acl' in n.lower() for n in os.listxattr(parent)):
            raise RuntimeError('native_lookup_binary_acl')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not info.st_mode & 0o111 or info.st_size > 8 * 1024 * 1024:
            raise RuntimeError('native_lookup_binary_invalid')
        raw = b''
        while block := os.read(fd, 65536): raw += block
        after = os.fstat(fd)
        if (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise RuntimeError('native_lookup_binary_changed')
        if elf and not raw.startswith(b'\x7fELF'): raise RuntimeError('native_lookup_binary_not_elf')
        return (dict(path=str(path), sha256=hashlib.sha256(raw).hexdigest(), uid=info.st_uid,
                    mode=oct(stat.S_IMODE(info.st_mode)), inode=[info.st_dev, info.st_ino]), raw)
    finally: os.close(fd)

def binary_identity():
    identity, raw = trusted_file('/sbin/ldconfig', elf=False)
    if raw.startswith(b'\x7fELF'): return identity
    if not ubuntu_wrapper_matches(raw):
        # Safe runner-system script only: useful diagnosis, never private state.
        print('Rejected system ldconfig wrapper:', repr(raw[:4096]), file=sys.stderr)
        raise RuntimeError('native_lookup_unrecognised_wrapper')
    identity['interpreter'] = trusted_file('/bin/sh')[0]
    identity['delegate'] = trusted_file('/sbin/ldconfig.real')[0]
    identity['kind'] = 'exact_ubuntu_trigger_wrapper_print_only'
    return identity

def configure():
    global _context
    if _context is not None: raise RuntimeError('native_lookup_configuration_reused')
    if not sys.platform.startswith('linux') or os.getuid() != os.geteuid() or os.geteuid() == 0:
        raise RuntimeError('native_lookup_requires_unprivileged_linux')
    if {n for _, n in socket.if_nameindex()} != {'lo'}:
        raise RuntimeError('native_lookup_requires_isolated_namespace')
    function = ctypes.util._findSoname_ldconfig
    expected = Path(sysconfig.get_path('stdlib')) / 'ctypes/util.py'
    if Path(function.__code__.co_filename).resolve() != expected.resolve():
        raise RuntimeError('native_lookup_untrusted_stdlib')
    _context = dict(code=function.__code__, binary=binary_identity(), netns=os.readlink('/proc/self/ns/net'))
    # Documented subprocess compatibility switch: retain one Popen audit boundary.
    # Do not grant the independent os.posix_spawn API any exception.
    subprocess._USE_POSIX_SPAWN = False

def permitted(event, args):
    global _count
    if _context is None or event != 'subprocess.Popen': return False
    caller = False; library = None; frame = sys._getframe(1)
    while frame:
        if frame.f_code is _context['code']:
            caller = True; library = frame.f_locals.get('name'); break
        frame = frame.f_back
    context = dict(linux=sys.platform.startswith('linux'), unprivileged=os.getuid() == os.geteuid() != 0,
        isolated=os.readlink('/proc/self/ns/net') == _context['netns'],
        binary_trusted=True, stdlib_caller=caller, library=library)
    if not request_matches(event, args, context): return False
    if binary_identity() != _context['binary']: raise RuntimeError('native_lookup_binary_identity_changed')
    _count += 1
    return True

def facts():
    return dict(allowed_native_libc_lookups=_count,
        posix_spawn_optimization_disabled=not subprocess._USE_POSIX_SPAWN,
        binary_sha256=_context['binary']['sha256'] if _context else None,
        policy='exact_root_owned_ldconfig_print_cache_from_stdlib_libc_lookup_only')
