"""Instalador do Sorteios Azevedo (vira "Instalar Sorteios Azevedo <versão>.exe").

Instala por usuário, sem pedir administrador:
- programa em %LOCALAPPDATA%\\Programs\\Sorteios Azevedo (substituído a cada atualização);
- dados em %LOCALAPPDATA%\\SorteiosAzevedo (nunca tocados pelo instalador);
- atalhos no menu Iniciar (e, se marcado, na Área de Trabalho);
- registro em "Aplicativos instalados", com desinstalação.

Gerado por ferramentas/gerar_instalador.py, que embute o app.zip e a tela.
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import sys
import threading
import time
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(RAIZ / "app"))

from sorteios.desktop import instalacao as inst  # noqa: E402

if getattr(sys, "frozen", False):
    RECURSOS = Path(sys._MEIPASS)  # type: ignore[attr-defined]
    PACOTE = RECURSOS
else:  # rodando do código-fonte (teste): usa o pacote gerado em build/payload
    RECURSOS = Path(__file__).resolve().parent
    PACOTE = RAIZ / "build" / "payload"

LINK_WEBVIEW2 = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"


def mensagem(texto: str, icone: int = 0x40, botoes: int = 0) -> int:
    return ctypes.windll.user32.MessageBoxW(None, texto, "Instalar Sorteios Azevedo", icone | botoes)


class Instalador:
    def __init__(self) -> None:
        self._janela = None
        self.versao = (PACOTE / "versao.txt").read_text(encoding="utf-8").strip()
        self._ocupado = threading.Lock()

    # ------------------------------------------------------------ interface
    def info(self) -> dict:
        return {
            "versao": self.versao,
            "instalada": inst.versao_instalada(),
            "destino": str(inst.PASTA_PROGRAMA),
            "dados": str(inst.PASTA_DADOS),
        }

    def minimizar(self) -> None:
        self._janela.minimize()

    def fechar(self) -> None:
        self._janela.destroy()

    def abrir(self) -> None:
        os.startfile(inst.PASTA_PROGRAMA / inst.EXE)  # noqa: S606
        self._janela.destroy()

    def instalar(self, atalho_area: bool) -> dict:
        if not self._ocupado.acquire(blocking=False):
            return {"ok": False, "erro": "A instalação já está em andamento."}
        try:
            self._instalar(bool(atalho_area))
            return {"ok": True}
        except PermissionError:
            return {"ok": False, "erro": "Algum arquivo do programa está em uso. Feche o Sorteios Azevedo e tente de novo."}
        except Exception as e:  # noqa: BLE001 - mostrado ao usuário
            return {"ok": False, "erro": f"Não foi possível instalar: {e}"}
        finally:
            self._ocupado.release()

    # -------------------------------------------------------------- etapas
    def _progresso(self, pct: int, msg: str) -> None:
        if self._janela is None:  # modo silencioso (atualização feita pelo próprio app)
            return
        self._janela.evaluate_js(f"progresso({pct}, {json.dumps(msg)})")

    def _instalar(self, atalho_area: bool) -> None:
        if inst.app_aberto():
            raise RuntimeError("o Sorteios Azevedo está aberto. Feche o app e clique de novo")

        destino = inst.PASTA_PROGRAMA
        self._progresso(4, "Preparando…")
        if destino.exists():
            # Versão anterior: só os arquivos do programa. Os dados ficam em outra pasta.
            shutil.rmtree(destino)
        destino.mkdir(parents=True)

        with zipfile.ZipFile(PACOTE / "app.zip") as z:
            itens = z.infolist()
            for i, item in enumerate(itens, 1):
                z.extract(item, destino)
                if i % 5 == 0 or i == len(itens):
                    self._progresso(5 + int(80 * i / len(itens)), f"Copiando arquivos ({i} de {len(itens)})")

        exe = destino / inst.EXE
        if not exe.is_file():
            raise RuntimeError("o pacote de instalação está incompleto")

        self._progresso(88, "Criando atalhos…")
        locais = inst.atalhos()
        inst.criar_atalho(locais["menu"], exe, exe)
        if atalho_area:
            inst.criar_atalho(locais["area"], exe, exe)

        self._progresso(96, "Registrando em Aplicativos instalados…")
        tamanho = sum(f.stat().st_size for f in destino.rglob("*") if f.is_file())
        inst.registrar(self.versao, tamanho // 1024)
        self._progresso(100, "Concluído.")


def _esperar_app_fechar(pid: int, limite_s: int = 60) -> bool:
    """Espera o app que pediu a atualização terminar (processo e trava de instância)."""
    if pid:
        h = ctypes.windll.kernel32.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE
        if h:
            ctypes.windll.kernel32.WaitForSingleObject(h, limite_s * 1000)
            ctypes.windll.kernel32.CloseHandle(h)
    fim = time.monotonic() + 20
    while inst.app_aberto():
        if time.monotonic() > fim:
            return False
        time.sleep(0.3)
    return True


def silencioso(pid: int) -> int:
    """Atualização feita pelo botão "Atualizar app": sem janela, mantém o atalho da Área de Trabalho e reabre o app."""
    if not _esperar_app_fechar(pid):
        mensagem("Não consegui atualizar: o Sorteios Azevedo continua aberto. Feche-o e rode de novo este arquivo:\n\n" + sys.executable, 0x10)
        return 1
    app = Instalador()
    try:
        app._instalar(inst.atalhos()["area"].exists())
    except PermissionError:
        mensagem("Não consegui atualizar: algum arquivo do programa está em uso. Feche o Sorteios Azevedo e rode de novo este arquivo:\n\n" + sys.executable, 0x10)
        return 1
    except Exception as e:  # noqa: BLE001 - mostrado ao usuário
        mensagem(f"Não consegui atualizar o Sorteios Azevedo: {e}\n\nRode de novo este arquivo:\n{sys.executable}", 0x10)
        return 1
    os.startfile(inst.PASTA_PROGRAMA / inst.EXE)  # noqa: S606
    return 0


def main() -> int:
    if "--silencioso" in sys.argv:
        pid = 0
        if "--aguardar-pid" in sys.argv:
            try:
                pid = int(sys.argv[sys.argv.index("--aguardar-pid") + 1])
            except (IndexError, ValueError):
                pid = 0
        return silencioso(pid)
    if not inst.webview2_instalado():
        r = mensagem(
            "Este computador não tem o Microsoft Edge WebView2, que o Sorteios Azevedo usa para desenhar as telas.\n\n"
            "Clique em OK para abrir a página de download da Microsoft (instale o \"Evergreen Bootstrapper\") "
            "e depois rode este instalador de novo.",
            icone=0x30, botoes=0x1,  # OK/Cancelar
        )
        if r == 1:
            os.startfile(LINK_WEBVIEW2)  # noqa: S606
        return 1

    import webview

    app = Instalador()
    app._janela = webview.create_window(
        "Instalar Sorteios Azevedo",
        url=str(RECURSOS / "tela.html"),
        js_api=app,
        width=540,
        height=660,
        resizable=False,
        frameless=True,
        easy_drag=False,
        background_color="#0A0406",
        text_select=False,
    )
    webview.start(gui="edgechromium", http_server=True, private_mode=True, icon=str(RECURSOS / "icone.ico"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
