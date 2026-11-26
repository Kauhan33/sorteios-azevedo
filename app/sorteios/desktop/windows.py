"""Integrações com o Windows: instância única, ícone na barra de tarefas e avisos."""
from __future__ import annotations

import ctypes
import sys

_ERRO_JA_EXISTE = 183
_mutex = None


def identidade_na_barra(app_id: str = "AzevedoContabil.Sorteios") -> None:
    """Faz o Windows tratar o app como programa próprio (ícone e agrupamento
    na barra de tarefas), e não como 'python.exe'."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
        except (AttributeError, OSError):
            pass


def instancia_unica(nome: str = "Local\\SorteiosAzevedo") -> bool:
    """True se esta é a única instância aberta."""
    global _mutex
    if sys.platform != "win32":
        return True
    _mutex = ctypes.windll.kernel32.CreateMutexW(None, False, nome)
    return ctypes.windll.kernel32.GetLastError() != _ERRO_JA_EXISTE


def trazer_para_frente(titulo: str) -> None:
    if sys.platform != "win32":
        return
    hwnd = ctypes.windll.user32.FindWindowW(None, titulo)
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        ctypes.windll.user32.SetForegroundWindow(hwnd)


def area_util() -> tuple[int, int, int, int]:
    """Área útil da tela principal (sem a barra de tarefas), em pixels lógicos:
    (x, y, largura, altura). Janela sem borda não "maximiza" sozinha direito,
    então o app se posiciona nesta área."""
    if sys.platform != "win32":
        return 0, 0, 1366, 768
    import ctypes.wintypes as wt

    r = wt.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0)  # SPI_GETWORKAREA
    try:
        escala = ctypes.windll.user32.GetDpiForSystem() / 96 or 1
    except AttributeError:
        escala = 1
    return (round(r.left / escala), round(r.top / escala),
            round((r.right - r.left) / escala), round((r.bottom - r.top) / escala))


def encaixar_na_area(janela) -> bool:
    """Ajusta a janela exatamente à área útil da tela onde ela está (sem a
    barra de tarefas). O pywebview desconta uma borda que a janela sem
    moldura não tem; aqui usamos a API do Windows direto, em pixels físicos."""
    if sys.platform != "win32":
        return False
    import ctypes.wintypes as wt

    try:
        hwnd = int(janela.native.Handle.ToInt64())
    except Exception:  # noqa: BLE001 - janela ainda não criada
        return False

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]

    u32 = ctypes.windll.user32
    u32.MonitorFromWindow.restype = wt.HANDLE
    monitor = u32.MonitorFromWindow(wt.HWND(hwnd), 2)  # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    if not u32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return False
    r = info.rcWork
    u32.SetWindowPos(wt.HWND(hwnd), None, r.left, r.top, r.right - r.left, r.bottom - r.top, 0x0004 | 0x0010)
    return True


def aviso(titulo: str, texto: str) -> None:
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, texto, titulo, 0x40)
    else:
        print(f"{titulo}: {texto}")
