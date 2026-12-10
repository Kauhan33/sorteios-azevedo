"""Guarda a senha do e-mail no Gerenciador de Credenciais do Windows.

A senha fica cifrada pelo Windows, só para o usuário atual: não vai para o banco
do app, para a pasta de dados nem para o backup. (Em desenvolvimento a pasta do
projeto é espelhada para o servidor; por isso a senha nunca é gravada nela.)
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Protocol

_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2
_ERRO_NAO_ENCONTRADO = 1168


class Segredos(Protocol):
    def ler(self, nome: str) -> str | None: ...
    def gravar(self, nome: str, valor: str) -> None: ...
    def apagar(self, nome: str) -> None: ...


class _CREDENCIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class CofreWindows:
    """Implementação com a API CredRead/CredWrite do advapi32."""

    PREFIXO = "SorteiosAzevedo/"

    def __init__(self) -> None:
        self._adv = ctypes.WinDLL("advapi32", use_last_error=True)
        self._adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENCIAL))]
        self._adv.CredReadW.restype = wintypes.BOOL
        self._adv.CredWriteW.argtypes = [ctypes.POINTER(_CREDENCIAL), wintypes.DWORD]
        self._adv.CredWriteW.restype = wintypes.BOOL
        self._adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self._adv.CredDeleteW.restype = wintypes.BOOL
        self._adv.CredFree.argtypes = [ctypes.c_void_p]

    def ler(self, nome: str) -> str | None:
        ponteiro = ctypes.POINTER(_CREDENCIAL)()
        if not self._adv.CredReadW(self.PREFIXO + nome, _CRED_TYPE_GENERIC, 0, ctypes.byref(ponteiro)):
            if ctypes.get_last_error() == _ERRO_NAO_ENCONTRADO:
                return None
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            c = ponteiro.contents
            return bytes(c.CredentialBlob[: c.CredentialBlobSize]).decode("utf-16-le")
        finally:
            self._adv.CredFree(ponteiro)

    def gravar(self, nome: str, valor: str) -> None:
        bruto = valor.encode("utf-16-le")
        if len(bruto) > 2560:
            raise ValueError("segredo grande demais")
        blob = (ctypes.c_ubyte * len(bruto)).from_buffer_copy(bruto)
        cred = _CREDENCIAL()
        cred.Type = _CRED_TYPE_GENERIC
        cred.TargetName = self.PREFIXO + nome
        cred.CredentialBlobSize = len(bruto)
        cred.CredentialBlob = ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte))
        cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = "SorteiosAzevedo"
        if not self._adv.CredWriteW(ctypes.byref(cred), 0):
            raise ctypes.WinError(ctypes.get_last_error())

    def apagar(self, nome: str) -> None:
        if not self._adv.CredDeleteW(self.PREFIXO + nome, _CRED_TYPE_GENERIC, 0):
            if ctypes.get_last_error() != _ERRO_NAO_ENCONTRADO:
                raise ctypes.WinError(ctypes.get_last_error())


class CofreEmMemoria:
    """Substituto sem persistência (testes e servidor de desenvolvimento): nada vai para o Windows."""

    def __init__(self) -> None:
        self._valores: dict[str, str] = {}

    def ler(self, nome: str) -> str | None:
        return self._valores.get(nome)

    def gravar(self, nome: str, valor: str) -> None:
        self._valores[nome] = valor

    def apagar(self, nome: str) -> None:
        self._valores.pop(nome, None)
