"""Cifra de credenciais.

No Windows usa DPAPI (escopo do usuário). Em outros sistemas usa base64 com
prefixo explícito, aceitável apenas para desenvolvimento/CI.
"""

from __future__ import annotations

import base64
import ctypes
import sys
from ctypes import wintypes

PREFIX_DPAPI = "dpapi:"
PREFIX_B64 = "b64:"
CRYPTPROTECT_UI_FORBIDDEN = 0x01


class SecretError(RuntimeError):
    pass


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _to_blob(data: bytes) -> tuple[_DataBlob, ctypes.Array[ctypes.c_char]]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def _from_blob(blob: _DataBlob) -> bytes:
    return ctypes.string_at(blob.pbData, blob.cbData)


def _dpapi_protect(text: str) -> str:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    data_in, keep_in = _to_blob(text.encode("utf-8"))
    data_out = _DataBlob()
    ok = crypt32.CryptProtectData(
        ctypes.byref(data_in),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if not ok:
        raise SecretError(f"CryptProtectData falhou: {ctypes.GetLastError()}")
    try:
        return PREFIX_DPAPI + base64.b64encode(_from_blob(data_out)).decode("ascii")
    finally:
        kernel32.LocalFree(data_out.pbData)
        del keep_in


def _dpapi_unprotect(payload: str) -> str:
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    raw = base64.b64decode(payload)
    data_in, keep_in = _to_blob(raw)
    data_out = _DataBlob()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(data_in),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(data_out),
    )
    if not ok:
        raise SecretError(f"CryptUnprotectData falhou: {ctypes.GetLastError()}")
    try:
        return _from_blob(data_out).decode("utf-8")
    finally:
        kernel32.LocalFree(data_out.pbData)
        del keep_in


def protect(text: str) -> str:
    if not text:
        raise SecretError("texto vazio")
    if sys.platform == "win32":
        return _dpapi_protect(text)
    return PREFIX_B64 + base64.b64encode(text.encode("utf-8")).decode("ascii")


def unprotect(payload: str) -> str:
    if payload.startswith(PREFIX_DPAPI):
        if sys.platform != "win32":
            raise SecretError("credencial DPAPI só abre no Windows")
        return _dpapi_unprotect(payload[len(PREFIX_DPAPI) :])
    if payload.startswith(PREFIX_B64):
        return base64.b64decode(payload[len(PREFIX_B64) :]).decode("utf-8")
    raise SecretError("formato de credencial desconhecido")
