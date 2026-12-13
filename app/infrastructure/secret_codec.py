"""敏感配置落盘保护。

Windows 使用当前用户作用域的 DPAPI（``CryptProtectData``）：密文只有同一 Windows
用户能解开，复制 ``settings.json`` 到别的机器/账户也无法还原 API Key。非 Windows
或 DPAPI 不可用时退化为带前缀的 base64（只避免明文直观可见，不提供强保护）。
"""

from __future__ import annotations

import base64
import ctypes
import os
import sys
from ctypes import wintypes
from typing import Any

_DPAPI_PREFIX = "dpapi:v1:"
_PLAIN_PREFIX = "plain:v1:"
_CRYPTPROTECT_UI_FORBIDDEN = 0x01


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _blob(data: bytes) -> tuple[_DataBlob, Any]:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


class SecretCodec:
    """实现 ``SecretCodecPort``。"""

    def __init__(self) -> None:
        self._dpapi = None
        if os.name == "nt" and sys.platform == "win32":
            try:
                crypt32 = ctypes.WinDLL("crypt32.dll", use_last_error=True)
                kernel32 = ctypes.WinDLL("kernel32.dll", use_last_error=True)
                crypt32.CryptProtectData.argtypes = [
                    ctypes.POINTER(_DataBlob),
                    wintypes.LPCWSTR,
                    ctypes.POINTER(_DataBlob),
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    wintypes.DWORD,
                    ctypes.POINTER(_DataBlob),
                ]
                crypt32.CryptProtectData.restype = wintypes.BOOL
                crypt32.CryptUnprotectData.argtypes = [
                    ctypes.POINTER(_DataBlob),
                    ctypes.POINTER(wintypes.LPWSTR),
                    ctypes.POINTER(_DataBlob),
                    ctypes.c_void_p,
                    ctypes.c_void_p,
                    wintypes.DWORD,
                    ctypes.POINTER(_DataBlob),
                ]
                crypt32.CryptUnprotectData.restype = wintypes.BOOL
                kernel32.LocalFree.argtypes = [ctypes.c_void_p]
                kernel32.LocalFree.restype = ctypes.c_void_p
                self._dpapi = (crypt32, kernel32)
            except (OSError, AttributeError):
                self._dpapi = None

    def describe(self) -> dict[str, Any]:
        return {
            "available": self._dpapi is not None,
            "scheme": "windows-dpapi-user" if self._dpapi else "base64-fallback",
            "message": (
                "API Key 使用 Windows DPAPI 加密后保存在本机"
                if self._dpapi
                else "当前平台无 DPAPI，API Key 仅做 base64 编码保存"
            ),
        }

    def protect(self, value: str) -> str:
        text = value or ""
        if not text:
            return ""
        if self._dpapi is None:
            return _PLAIN_PREFIX + base64.b64encode(text.encode("utf-8")).decode("ascii")
        try:
            return _DPAPI_PREFIX + self._protect_dpapi(text.encode("utf-8"))
        except (OSError, ctypes.ArgumentError, ValueError):
            return _PLAIN_PREFIX + base64.b64encode(text.encode("utf-8")).decode("ascii")

    def unprotect(self, value: str) -> str:
        text = value or ""
        if not text:
            return ""
        if text.startswith(_DPAPI_PREFIX):
            try:
                return self._unprotect_dpapi(text[len(_DPAPI_PREFIX) :]).decode("utf-8")
            except (OSError, UnicodeDecodeError, ctypes.ArgumentError, ValueError):
                return ""
        if text.startswith(_PLAIN_PREFIX):
            try:
                return base64.b64decode(text[len(_PLAIN_PREFIX) :]).decode("utf-8")
            except (ValueError, UnicodeDecodeError):
                return ""
        # 兼容旧版本/手工写入的明文，读取后由上层重新加密保存。
        return text

    def _protect_dpapi(self, data: bytes) -> str:
        assert self._dpapi is not None
        crypt32, kernel32 = self._dpapi
        source, _source_buffer = _blob(data)
        target = _DataBlob()
        ok = crypt32.CryptProtectData(
            ctypes.byref(source),
            "XB-SVCB AI API Key",
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(target),
        )
        if not ok:
            raise OSError(ctypes.get_last_error(), "CryptProtectData 失败")
        try:
            raw = ctypes.string_at(target.pbData, target.cbData)
            return base64.b64encode(raw).decode("ascii")
        finally:
            kernel32.LocalFree(target.pbData)

    def _unprotect_dpapi(self, encoded: str) -> bytes:
        assert self._dpapi is not None
        crypt32, kernel32 = self._dpapi
        data = base64.b64decode(encoded)
        source, _source_buffer = _blob(data)
        target = _DataBlob()
        description = wintypes.LPWSTR()
        ok = crypt32.CryptUnprotectData(
            ctypes.byref(source),
            ctypes.byref(description),
            None,
            None,
            None,
            _CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(target),
        )
        if not ok:
            raise OSError(ctypes.get_last_error(), "CryptUnprotectData 失败")
        try:
            if description:
                kernel32.LocalFree(description)
            return ctypes.string_at(target.pbData, target.cbData)
        finally:
            kernel32.LocalFree(target.pbData)
