"""A Windows generic credential scoped to one gateway and CA configuration."""
import ctypes
from ctypes import wintypes as w
import hashlib
import os

AVAILABLE = os.name == "nt"


class StoreError(Exception):
    pass


class Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", w.DWORD), ("Type", w.DWORD), ("TargetName", w.LPWSTR),
        ("Comment", w.LPWSTR), ("LastWritten", w.FILETIME),
        ("CredentialBlobSize", w.DWORD), ("CredentialBlob", ctypes.c_void_p),
        ("Persist", w.DWORD), ("AttributeCount", w.DWORD),
        ("Attributes", ctypes.c_void_p), ("TargetAlias", w.LPWSTR), ("UserName", w.LPWSTR)
    ]


def target(config):
    key = config["url"]+"\n"+config["ca"]
    return "WorkspaceHub/Gateway/"+hashlib.sha256(key.encode()).hexdigest()


def access(config, token=None):
    """None reads, empty deletes, otherwise write. Never log credential values."""
    if not AVAILABLE:
        raise StoreError("Windows 자격 증명 관리자를 사용할 수 없어.")
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    name = target(config)
    if token is None:
        ptr = ctypes.POINTER(Credential)()
        api.CredReadW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD,ctypes.POINTER(type(ptr))]
        if api.CredReadW(name,1,0,ctypes.byref(ptr)):
            try:
                c = ptr.contents
                return ctypes.string_at(c.CredentialBlob,c.CredentialBlobSize).decode("utf8")
            finally:
                api.CredFree.argtypes = [ctypes.c_void_p]
                api.CredFree.restype = None
                api.CredFree(ptr)
    elif token:
        data = token.encode("utf8")
        if len(data)>2560:
            raise StoreError("API 키가 Windows 저장 한도인 2560바이트를 넘어.")
        buf = ctypes.create_string_buffer(data)
        credential = Credential(Type=1,TargetName=name,UserName="Workspace Hub",
                                CredentialBlobSize=len(data),CredentialBlob=ctypes.addressof(buf),Persist=2)
        api.CredWriteW.argtypes = [ctypes.POINTER(Credential),w.DWORD]
        if api.CredWriteW(ctypes.byref(credential),0):
            return token
    else:
        api.CredDeleteW.argtypes = [w.LPCWSTR,w.DWORD,w.DWORD]
        if api.CredDeleteW(name,1,0):
            return ""
    if ctypes.get_last_error()==1168 and not token:
        return ""
    raise StoreError("Windows 자격 증명 관리자에 접근할 수 없어. 사내 정책과 사용자 계정을 확인해.")
