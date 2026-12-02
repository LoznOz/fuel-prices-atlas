"""Windows-only private, exclusive capture preparation BEFORE credential input.

Pins all existing ancestors and the new directory against rename/deletion, rejects
reparse points/Git ancestry, and checks protected owner+SYSTEM DACL on the target.
No subprocess, shell, secret input or network use.
"""
import ctypes as ct
from ctypes import wintypes as wt
import json
import os
import msvcrt
from pathlib import Path

class StorageError(Exception): pass

def fail(): raise StorageError('private_destination_rejected')

def reject_git(path):
    try: (path/'.git').lstat()
    except FileNotFoundError: pass
    except OSError: fail()
    else: fail()
    if (path/'HEAD').is_file() and (path/'objects').is_dir() and (path/'refs').is_dir(): fail()

class ACL(ct.Structure):
    _fields_=[('revision',wt.BYTE),('reserved',wt.BYTE),('size',wt.WORD),('count',wt.WORD),('reserved2',wt.WORD)]
class SA(ct.Structure):
    _fields_=[('length',wt.DWORD),('descriptor',ct.c_void_p),('inherit',wt.BOOL)]
class UnicodeString(ct.Structure):
    _fields_=[('length',wt.WORD),('maximum',wt.WORD),('buffer',wt.LPWSTR)]
class ObjectAttributes(ct.Structure):
    _fields_=[('length',wt.DWORD),('root',wt.HANDLE),('name',ct.POINTER(UnicodeString)),
        ('attributes',wt.DWORD),('descriptor',ct.c_void_p),('quality',ct.c_void_p)]
class IOStatus(ct.Structure):
    _fields_=[('status',ct.c_void_p),('information',ct.c_size_t)]

class Windows:
    def __init__(self):
        if os.name!='nt': fail()
        self.k=ct.WinDLL('kernel32',use_last_error=True);self.a=ct.WinDLL('advapi32',use_last_error=True)
        self.nt=ct.WinDLL('ntdll')
        self.nt.NtCreateFile.argtypes=[ct.POINTER(wt.HANDLE),wt.DWORD,ct.POINTER(ObjectAttributes),ct.POINTER(IOStatus),
            ct.c_void_p,wt.DWORD,wt.DWORD,wt.DWORD,wt.DWORD,ct.c_void_p,wt.DWORD]
        self.nt.NtCreateFile.restype=ct.c_long
        signatures=[(self.k,'CreateFileW',[wt.LPCWSTR,wt.DWORD,wt.DWORD,ct.c_void_p,wt.DWORD,wt.DWORD,wt.HANDLE],wt.HANDLE),
            (self.k,'CloseHandle',[wt.HANDLE],wt.BOOL),(self.k,'GetFileAttributesW',[wt.LPCWSTR],wt.DWORD),
            (self.k,'CreateDirectoryW',[wt.LPCWSTR,ct.POINTER(SA)],wt.BOOL),
            (self.k,'LocalFree',[ct.c_void_p],ct.c_void_p),
            (self.k,'GetFinalPathNameByHandleW',[wt.HANDLE,wt.LPWSTR,wt.DWORD,wt.DWORD],wt.DWORD),
            (self.a,'OpenProcessToken',[wt.HANDLE,wt.DWORD,ct.POINTER(wt.HANDLE)],wt.BOOL),
            (self.a,'GetTokenInformation',[wt.HANDLE,wt.DWORD,ct.c_void_p,wt.DWORD,ct.POINTER(wt.DWORD)],wt.BOOL),
            (self.a,'ConvertSidToStringSidW',[ct.c_void_p,ct.POINTER(wt.LPWSTR)],wt.BOOL),
            (self.a,'ConvertStringSecurityDescriptorToSecurityDescriptorW',[wt.LPCWSTR,wt.DWORD,ct.POINTER(ct.c_void_p),ct.c_void_p],wt.BOOL),
            (self.a,'GetNamedSecurityInfoW',[wt.LPWSTR,wt.DWORD,wt.DWORD,ct.POINTER(ct.c_void_p),ct.c_void_p,ct.POINTER(ct.c_void_p),ct.c_void_p,ct.POINTER(ct.c_void_p)],wt.DWORD),
            (self.a,'GetSecurityDescriptorControl',[ct.c_void_p,ct.POINTER(wt.WORD),ct.POINTER(wt.DWORD)],wt.BOOL),
            (self.a,'GetAce',[ct.c_void_p,wt.DWORD,ct.POINTER(ct.c_void_p)],wt.BOOL)]
        for dll,name,args,result in signatures:
            fn=getattr(dll,name);fn.argtypes=args;fn.restype=result
        self.sid=self.current_sid()

    def sid_text(self,pointer):
        output=wt.LPWSTR()
        if not self.a.ConvertSidToStringSidW(pointer,ct.byref(output)): fail()
        try: return output.value
        finally: self.k.LocalFree(ct.cast(output,ct.c_void_p))

    def current_sid(self):
        token=wt.HANDLE();size=wt.DWORD()
        if not self.a.OpenProcessToken(wt.HANDLE(-1),8,ct.byref(token)): fail()
        try:
            self.a.GetTokenInformation(token,1,None,0,ct.byref(size))
            if not 1<=size.value<=65536: fail()
            buffer=ct.create_string_buffer(size.value)
            if not self.a.GetTokenInformation(token,1,buffer,size,ct.byref(size)): fail()
            return self.sid_text(ct.cast(buffer,ct.POINTER(ct.c_void_p))[0])
        finally: self.k.CloseHandle(token)

    def attributes(self,path):
        value=self.k.GetFileAttributesW(str(path))
        if value==0xffffffff or value&0x400: fail() # Any symlink/junction/reparse point.
        return value

    def pin(self,path):
        self.attributes(path)
        handle=self.k.CreateFileW(str(path),0x20080,3,None,3,0x02200000,None)
        if handle in (None,ct.c_void_p(-1).value): fail()
        try: self.verify_handle_path(handle,path)
        except BaseException:
            self.k.CloseHandle(handle);raise
        return handle

    def verify_handle_path(self,handle,path):
        output=ct.create_unicode_buffer(32768)
        count=self.k.GetFinalPathNameByHandleW(handle,output,len(output),0)
        if not count or count>=len(output): fail()
        actual=output.value.removeprefix('\\\\?\\')
        if os.path.normcase(actual)!=os.path.normcase(str(path)):
            fail()

    def relative_file(self,directory_handle,path,name,create):
        buffer=ct.create_unicode_buffer(name)
        length=len(name.encode('utf-16-le'))
        text=UnicodeString(length,length+2,ct.cast(buffer,wt.LPWSTR))
        attributes=ObjectAttributes(ct.sizeof(ObjectAttributes),directory_handle,ct.pointer(text),0x40,None,None)
        result=wt.HANDLE();status=IOStatus()
        code=self.nt.NtCreateFile(ct.byref(result),0x12019f if create else 0x120089,
            ct.byref(attributes),ct.byref(status),None,0x80,1,2 if create else 1,0x200060,None,0)
        if ct.c_uint32(code).value==0xc0000035: raise FileExistsError('exclusive_capture_file_exists')
        if code<0: fail()
        try:
            self.verify_handle_path(result,path/name)
            # The final component cannot redirect to a junction/symlink. Existing
            # reparse files were opened as the reparse point itself, never followed.
            self.attributes(path/name)
            fd=msvcrt.open_osfhandle(result.value,os.O_BINARY|(os.O_RDWR if create else os.O_RDONLY))
            return os.fdopen(fd,'w+b' if create else 'rb')
        except BaseException:
            self.k.CloseHandle(result);raise

    def create(self,path):
        descriptor=ct.c_void_p()
        sddl='O:'+self.sid+'D:P(A;OICI;FA;;;'+self.sid+')(A;OICI;FA;;;SY)'
        if not self.a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl,1,ct.byref(descriptor),None): fail()
        try:
            sa=SA(ct.sizeof(SA),descriptor,False)
            if not self.k.CreateDirectoryW(str(path),ct.byref(sa)): fail()
        finally: self.k.LocalFree(descriptor)

    def verify_acl(self,path,protected=True,ancestor=False):
        owner=ct.c_void_p();dacl=ct.c_void_p();descriptor=ct.c_void_p()
        code=self.a.GetNamedSecurityInfoW(str(path),1,5,ct.byref(owner),None,ct.byref(dacl),None,ct.byref(descriptor))
        if code or not descriptor: fail()
        try:
            trusted=lambda sid:sid in (self.sid,'S-1-5-18','S-1-5-32-544') or sid.startswith('S-1-5-80-')
            if not owner or not dacl: fail()
            owner_sid=self.sid_text(owner)
            if (ancestor and not trusted(owner_sid)) or (not ancestor and owner_sid!=self.sid): fail()
            control=wt.WORD();revision=wt.DWORD()
            if not self.a.GetSecurityDescriptorControl(descriptor,ct.byref(control),ct.byref(revision)) or (protected and not control.value&0x1000): fail()
            acl=ct.cast(dacl,ct.POINTER(ACL)).contents
            if not 1<=acl.count<=(128 if ancestor else 8): fail()
            owner_full=ancestor
            for index in range(acl.count):
                ace=ct.c_void_p()
                if not self.a.GetAce(dacl,index,ct.byref(ace)): fail()
                ace_type=ct.c_ubyte.from_address(ace.value).value
                if ancestor and ace_type==1: continue # A deny does not grant replacement access.
                if ace_type!=0: fail() # Unknown/conditional/object ACEs fail closed.
                sid=self.sid_text(ct.c_void_p(ace.value+8))
                mask=ct.c_uint32.from_address(ace.value+4).value
                if ancestor:
                    flags=ct.c_ubyte.from_address(ace.value+1).value
                    # Ignore inherit-only ACEs: our new capture has a protected
                    # explicit DACL, not those inherited child permissions.
                    owner_alias=sid in ('S-1-3-0','S-1-3-4') # CREATOR OWNER / OWNER RIGHTS; owner already trusted.
                    if not flags&8 and not trusted(sid) and not owner_alias and mask&0x500d0150: fail()
                    continue
                if sid not in (self.sid,'S-1-5-18'): fail()
                if sid==self.sid and mask&0x1f01ff==0x1f01ff: owner_full=True
            if not owner_full: fail()
        finally: self.k.LocalFree(descriptor)

class Prepared:
    def __init__(self,path):
        self.api=Windows();self.handles=[];self.closed=False
        try:
            if type(path) not in (str,Path) and not isinstance(path,Path): fail()
            path=Path(path)
            if not path.is_absolute() or str(path).startswith('\\\\') or '..' in path.parts: fail()
            if any(p.endswith((' ','.')) or ':' in p or p.split('.')[0].upper() in ('CON','PRN','AUX','NUL')
                for p in path.parts[1:]): fail()
            path=Path(os.path.abspath(path));self.directory=path
            if path.exists() or path.is_symlink() or not path.parent.is_dir(): fail()
            for parent in reversed(path.parents):
                reject_git(parent)
                self.handles.append((self.api.pin(parent),parent))
            self.api.create(path);self.handles.append((self.api.pin(path),path));self.check()
            payload=b'{"private_preflight":"owner-system-dacl; exclusive-read-write-verified","version":1}\n'
            self.write('preflight.json',payload)
            try: self.write('preflight.json',payload)
            except FileExistsError: pass
            else: fail()
            if self.read('preflight.json')!=payload: fail()
        except BaseException:
            self.close();raise

    def check(self):
        if self.closed: fail()
        for handle,path in self.handles: self.api.verify_handle_path(handle,path)
        for parent in [*reversed(self.directory.parents),self.directory]: self.api.attributes(parent)
        for parent in self.directory.parents: self.api.verify_acl(parent,protected=False,ancestor=True)
        self.api.verify_acl(self.directory)
        for parent in self.directory.parents: reject_git(parent)

    def write(self,name,payload):
        self.check()
        if type(name) is not str or Path(name).name!=name or ':' in name or '\\' in name or '/' in name: fail()
        with self.api.relative_file(self.handles[-1][0],self.directory,name,True) as file:
            self.api.verify_acl(self.directory/name,protected=False)
            file.write(payload);file.flush();os.fsync(file.fileno())
        self.check()

    def read(self,name):
        if type(name) is not str or Path(name).name!=name or ':' in name or '\\' in name or '/' in name: fail()
        self.check();path=self.directory/name;self.api.attributes(path)
        self.api.verify_acl(path,protected=False)
        with self.api.relative_file(self.handles[-1][0],self.directory,name,False) as file: payload=file.read(33554433)
        if len(payload)>33554432: fail()
        self.check();return payload

    def close(self):
        if self.closed: return
        self.closed=True
        for handle,path in reversed(self.handles): self.api.k.CloseHandle(handle)
        self.handles=[]
