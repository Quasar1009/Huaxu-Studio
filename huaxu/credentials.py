import ctypes as c
import hmac
import secrets
from ctypes import wintypes as win
from pathlib import Path
import threading

from .files import atomic


class Blob(c.Structure):
    _fields_ = [("size", win.DWORD), ("data", c.c_void_p)]


def dpapi(data, encrypt):
    buffer = c.create_string_buffer(data)
    source = Blob(len(data), c.addressof(buffer))
    target = Blob()
    crypt = c.WinDLL("crypt32", use_last_error=True)
    func = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    func.argtypes = (c.POINTER(Blob), c.c_void_p, c.c_void_p, c.c_void_p,
                     c.c_void_p, win.DWORD, c.POINTER(Blob))
    func.restype = win.BOOL
    # CRYPTPROTECT_UI_FORBIDDEN. No machine-wide flag.
    if not func(c.byref(source), None, None, None, None, 1, c.byref(target)):
        raise ValueError("无法使用当前 Windows 账户保护或读取密钥，请重新配置")
    try:
        return c.string_at(target.data,target.size)
    finally:
        c.windll.kernel32.LocalFree(c.c_void_p(target.data))


class Vault:
    def __init__(self, root):
        self.path = Path(root)/"account.bin"
        self.lock = threading.RLock()

    def reference(self):
        with self.lock:
            try:
                return self.path.read_bytes()[:32].decode("ascii")
            except (OSError,UnicodeError):
                return ""

    def save(self, key):
        if not key or not key.isascii() or not key.isprintable() or " " in key:
            raise ValueError("请检查密钥格式")
        with self.lock:
            ref = self.reference()
            if ref:
                try:
                    if self.read(ref) == key:
                        return ref
                except ValueError:
                    pass
            # A per-installation secret lets the same account resume its old GET
            # requests after switching keys. No previous API keys are stored.
            salt = self.path.with_name("profile.bin")
            if not salt.exists():
                atomic(salt,dpapi(secrets.token_bytes(32),True))
            ref = hmac.digest(dpapi(salt.read_bytes(),False),key.encode(),"sha256").hex()[:32]
            data = dpapi(key.encode(),True)
            if dpapi(data,False) != key.encode():
                raise ValueError("密钥保存验证失败")
            atomic(self.path,ref.encode()+data)
            return ref

    def read(self, ref):
        with self.lock:
            if not ref or ref != self.reference():
                raise ValueError("原密钥不可用，请核对原配置和任务，避免重复生成。")
            return dpapi(self.path.read_bytes()[32:],False).decode()

    def clear(self):
        with self.lock:
            self.path.unlink(missing_ok=True)
