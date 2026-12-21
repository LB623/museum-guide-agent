"""本机用户的 Windows DPAPI 密钥存储。磁盘和临时文件中只写入密文。"""

import ctypes as ct
from ctypes import wintypes
from functools import cache
import os
from pathlib import Path
import sys
import tempfile


class KeyStoreError(Exception):
    """可安全显示给本地用户的错误，不能包含输入值或系统异常原文。"""


class _DataBlob(ct.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ct.c_void_p)]


_UI_FORBIDDEN = 0x01
_UNAVAILABLE = "当前环境无法使用 Windows DPAPI，不能存取本地加密密钥。可改用后端环境变量。"
_READ_ERROR = "无法读取加密密钥。请使用原 Windows 用户登录，或重新保存密钥。"
_WRITE_ERROR = "无法保存加密密钥，请检查 Windows 用户配置和目录权限。"


@cache
def _functions():
    if sys.platform != "win32":
        raise KeyStoreError(_UNAVAILABLE)
    try:
        # LOAD_LIBRARY_SEARCH_SYSTEM32。只加载系统 DLL。
        crypt = ct.WinDLL("crypt32.dll", winmode=0x800)
        free = ct.WinDLL("kernel32.dll", winmode=0x800).LocalFree
        free.argtypes = [ct.c_void_p]
        free.restype = ct.c_void_p
        blob = ct.POINTER(_DataBlob)
        protect, unprotect = crypt.CryptProtectData, crypt.CryptUnprotectData
        for fn, description in ((protect, wintypes.LPCWSTR), (unprotect, ct.POINTER(wintypes.LPWSTR))):
            fn.argtypes = [blob, description, blob, ct.c_void_p, ct.c_void_p, wintypes.DWORD, blob]
            fn.restype = wintypes.BOOL
        return protect, unprotect, free
    except (OSError, AttributeError):
        raise KeyStoreError(_UNAVAILABLE) from None


def _dpapi(service: str, value: bytes, *, decrypt: bool) -> bytes:
    protect, unprotect, free = _functions()
    fn = unprotect if decrypt else protect
    raw = ct.create_string_buffer(value)
    source = _DataBlob(len(value), ct.addressof(raw))
    # DPAPI 的附加熵用于绑定服务，避免误将一个服务的密文拿给另一个服务。
    label = ct.create_string_buffer(f"henan-gallery/{service}".encode("ascii"))
    entropy = _DataBlob(len(label) - 1, ct.addressof(label))
    result = _DataBlob()
    try:
        # 不设置 CRYPTPROTECT_LOCAL_MACHINE，使用当前用户范围。
        ok = fn(ct.byref(source), None, ct.byref(entropy), None, None, _UI_FORBIDDEN, ct.byref(result))
        if not ok or not result.pbData or not result.cbData:
            raise KeyStoreError(_READ_ERROR if decrypt else _WRITE_ERROR)
        return ct.string_at(result.pbData, result.cbData)
    finally:
        ct.memset(raw, 0, len(raw))
        if result.pbData:
            ct.memset(result.pbData, 0, result.cbData)
            free(result.pbData)


class KeyStore:
    def __init__(self, directory: Path):
        self.directory = Path(directory)

    def _path(self, service: str) -> Path:
        if service not in ("chat", "embedding"):
            raise KeyStoreError("不支持的模型服务。")
        return self.directory / f"{service}.dpapi"

    def get(self, service: str) -> str | None:
        path = self._path(service)
        try:
            with path.open("rb") as file:
                data = file.read(65537)
        except FileNotFoundError:
            return None
        except OSError:
            raise KeyStoreError(_READ_ERROR) from None
        if not data or len(data) > 65536:
            raise KeyStoreError(_READ_ERROR)
        try:
            return _dpapi(service, data, decrypt=True).decode("utf-8")
        except (OSError, UnicodeError, ct.ArgumentError):
            raise KeyStoreError(_READ_ERROR) from None

    def set(self, service: str, key: str) -> None:
        path = self._path(service)
        if not isinstance(key, str) or not key.strip() or len(key) > 4096 or not key.isprintable():
            raise KeyStoreError("请填写有效的 API 密钥。")
        temp = None
        try:
            encrypted = _dpapi(service, key.encode("utf-8"), decrypt=False)
            self.directory.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.directory, delete=False) as file:
                temp = Path(file.name)
                file.write(encrypted)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temp, path)
        except (OSError, UnicodeError, ct.ArgumentError):
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
            raise KeyStoreError(_WRITE_ERROR) from None

    def delete(self, service: str) -> None:
        try:
            self._path(service).unlink(missing_ok=True)
        except OSError:
            raise KeyStoreError("无法删除加密密钥，请检查目录权限。") from None
