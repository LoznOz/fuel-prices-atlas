"""Dev36 deny-by-default guard adapted only for real Core loopback activity."""
import ipaddress
from pathlib import Path
import socket
import subprocess
import sys
import shutil

def verification_process(event,args):
    """Trusted test tooling needs Python/Git; runtime never receives this grant.

    The enclosing unprivileged network namespace, clean HOME/environment and
    socket/privacy guards remain active. Shells and generic process APIs stay denied.
    """
    if event!='subprocess.Popen' or not args:return False
    executable=args[0]
    if not isinstance(executable,(str,bytes)):return False
    resolved=shutil.which(executable) if not Path(executable).is_absolute() else executable
    if not resolved:return False
    allowed={Path(sys.executable).resolve(),Path('/usr/bin/git').resolve()}
    return Path(resolved).resolve() in allowed

def loopback(address):
    if not isinstance(address,tuple) or not address:return False
    host=address[0]
    if host=='localhost':return True
    try:return ipaddress.ip_address(host).is_loopback
    except ValueError:return False

def local_unix(address,home):
    return (isinstance(address,str) and bool(address) and Path(address).is_absolute()
        and Path(address).resolve().is_relative_to(Path(home).resolve()))

def install(home,*,verification=False):
    from native_lookup import configure,permitted
    configure();subprocess._USE_POSIX_SPAWN=False
    home=Path(home).resolve()
    def audit(event,args):
        if event in ('socket.connect','socket.bind','socket.sendto'):
            address=args[-1]
            sock=args[0]
            if sock.family==socket.AF_UNIX:
                if local_unix(address,home):return
            elif loopback(address):return
            raise RuntimeError('offline_external_socket_denied')
        if event in ('socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr'):
            if args and loopback((args[0],0)):return
            raise RuntimeError('offline_external_dns_denied')
        if event in ('subprocess.Popen','os.system','os.exec','os.posix_spawn'):
            if permitted(event,args):return
            if verification and verification_process(event,args):return
            raise RuntimeError('offline_child_process_denied')
        if event=='open' and isinstance(args[0],(str,bytes)):
            path=str(args[0]).replace('\\','/').lower()
            if path.startswith(('/config/','/config.')) or any(s in path for s in
                ('/fpa_capture_','/fpa_private_evidence/','/zcapture/','/fuelcheck-operation-local/')):
                raise RuntimeError('private_original_access_denied')
    sys.addaudithook(audit)
