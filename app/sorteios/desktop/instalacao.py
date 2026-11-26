"""Instalação por usuário (sem administrador), atalhos e desinstalação.

Usado pelo instalador (instalador/instalador.py) e pelo próprio app
(``Sorteios Azevedo.exe --desinstalar``, chamado por "Aplicativos instalados").

- Programa:  %LOCALAPPDATA%\\Programs\\Sorteios Azevedo
- Dados:     %LOCALAPPDATA%\\SorteiosAzevedo   (nunca apagados pela desinstalação)
- Registro:  HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\SorteiosAzevedo
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import winreg
from pathlib import Path

NOME = "Sorteios Azevedo"
EXE = f"{NOME}.exe"
PASTA_PROGRAMA = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Programs" / NOME
PASTA_DADOS = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SorteiosAzevedo"
CHAVE_DESINSTALAR = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\SorteiosAzevedo"
SEM_JANELA = 0x08000000  # CREATE_NO_WINDOW


def pasta_especial(nome: str) -> Path:
    """Desktop / Programs (menu Iniciar) do usuário, respeitando redirecionamentos e acentos."""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         f"[Console]::OutputEncoding=[Text.Encoding]::UTF8; [Environment]::GetFolderPath('{nome}')"],
        capture_output=True, text=True, encoding="utf-8", creationflags=SEM_JANELA, check=True,
    )
    return Path(r.stdout.strip())


def atalhos() -> dict[str, Path]:
    return {
        "menu": pasta_especial("Programs") / f"{NOME}.lnk",
        "area": pasta_especial("Desktop") / f"{NOME}.lnk",
    }


def criar_atalho(destino: Path, alvo: Path, icone: Path, argumentos: str = "") -> None:
    script = (
        "$ws = New-Object -ComObject WScript.Shell;"
        "$a = $ws.CreateShortcut($env:SA_DESTINO);"
        "$a.TargetPath = $env:SA_ALVO; $a.Arguments = $env:SA_ARGS;"
        "$a.WorkingDirectory = Split-Path $env:SA_ALVO;"
        "$a.IconLocation = $env:SA_ICONE + ',0';"
        "$a.Description = 'Sorteios Azevedo - Azevedo Contábil'; $a.Save()"
    )
    env = {**os.environ, "SA_DESTINO": str(destino), "SA_ALVO": str(alvo), "SA_ICONE": str(icone), "SA_ARGS": argumentos}
    destino.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["powershell", "-NoProfile", "-Command", script], env=env, creationflags=SEM_JANELA, check=True)


def registrar(versao: str, tamanho_kb: int) -> None:
    exe = PASTA_PROGRAMA / EXE
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CHAVE_DESINSTALAR) as k:
        for nome, valor in {
            "DisplayName": NOME,
            "DisplayVersion": versao,
            "Publisher": "Azevedo Contábil",
            "DisplayIcon": f"{exe},0",
            "InstallLocation": str(PASTA_PROGRAMA),
            "UninstallString": f'"{exe}" --desinstalar',
        }.items():
            winreg.SetValueEx(k, nome, 0, winreg.REG_SZ, valor)
        winreg.SetValueEx(k, "EstimatedSize", 0, winreg.REG_DWORD, tamanho_kb)
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


def versao_instalada() -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, CHAVE_DESINSTALAR) as k:
            return winreg.QueryValueEx(k, "DisplayVersion")[0]
    except OSError:
        return None


def app_aberto() -> bool:
    """O app cria o mutex Local\\SorteiosAzevedo enquanto está aberto."""
    h = ctypes.windll.kernel32.OpenMutexW(0x00100000, False, "Local\\SorteiosAzevedo")  # SYNCHRONIZE
    if h:
        ctypes.windll.kernel32.CloseHandle(h)
        return True
    return False


def webview2_instalado() -> bool:
    guid = r"{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    caminhos = [
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{guid}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\Microsoft\EdgeUpdate\Clients\{guid}"),
    ]
    for raiz, caminho in caminhos:
        try:
            with winreg.OpenKey(raiz, caminho) as k:
                if winreg.QueryValueEx(k, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


# ---------------------------------------------------------------- desinstalar
def desinstalar() -> int:
    """Chamado por 'Sorteios Azevedo.exe --desinstalar'. Mantém os dados."""
    MB_YESNO, MB_ICONQUESTION, IDYES = 0x4, 0x20, 6
    texto = (
        "Remover o Sorteios Azevedo deste computador?\n\n"
        "As listas, o histórico de sorteios e os temas continuam guardados em:\n"
        f"{PASTA_DADOS}\n\n(se reinstalar, tudo volta como estava)."
    )
    if ctypes.windll.user32.MessageBoxW(None, texto, NOME, MB_YESNO | MB_ICONQUESTION) != IDYES:
        return 0
    if app_aberto():
        ctypes.windll.user32.MessageBoxW(None, "Feche o Sorteios Azevedo antes de desinstalar.", NOME, 0x30)
        return 1
    for atalho in atalhos().values():
        atalho.unlink(missing_ok=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CHAVE_DESINSTALAR)
    except OSError:
        pass
    ctypes.windll.user32.MessageBoxW(None, "O Sorteios Azevedo foi removido.", NOME, 0x40)
    # O .exe em uso não pode se apagar: um cmd separado tenta remover a pasta do programa
    # a cada segundo (até 60 s), até este processo terminar e liberar os arquivos.
    pasta = Path(sys.executable).parent
    if pasta.resolve() == PASTA_PROGRAMA.resolve():
        subprocess.Popen(
            f'cmd /c for /l %i in (1,1,60) do (ping 127.0.0.1 -n 2 > nul & rmdir /s /q "{pasta}" 2> nul'
            f' & if not exist "{pasta}" exit)',
            # Só CREATE_NO_WINDOW: com DETACHED_PROCESS o cmd fica sem console e o ping falha.
            creationflags=SEM_JANELA | 0x00000200,  # + CREATE_NEW_PROCESS_GROUP
            cwd=os.environ.get("TEMP", "C:\\"),
        )
    return 0
