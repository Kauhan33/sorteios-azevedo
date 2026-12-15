"""Ponto de entrada do Sorteios Azevedo.

    .venv\\Scripts\\pythonw.exe app\\main.py           (uso normal, sem console)
    .venv\\Scripts\\python.exe  app\\main.py --debug   (abre as ferramentas do desenvolvedor)
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from sorteios import NOME_APP, __version__  # noqa: E402
from sorteios.config import RAIZ, carregar  # noqa: E402
from sorteios.desktop import cache_webview, windows  # noqa: E402


def configurar_log(pasta: Path, debug: bool) -> None:
    manipulador = RotatingFileHandler(pasta / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    manipulador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO, handlers=[manipulador])


def main() -> int:
    if "--desinstalar" in sys.argv:
        from sorteios.desktop.instalacao import desinstalar

        return desinstalar()

    debug = "--debug" in sys.argv
    cfg = carregar()
    configurar_log(cfg.logs, debug)
    log = logging.getLogger("sorteios")

    if not windows.instancia_unica():
        windows.trazer_para_frente(NOME_APP)
        return 0
    windows.identidade_na_barra()

    import webview

    from sorteios.desktop.atualizacao import criar as criar_atualizador
    from sorteios.infra.banco import Banco
    from sorteios.infra.segredos import CofreWindows
    from sorteios.ponte.api import Api
    from sorteios.servicos.amigo import ServicoAmigo
    from sorteios.servicos.correio import ServicoCorreio
    from sorteios.servicos.listas import ServicoListas
    from sorteios.servicos.sorteios import ServicoSorteios
    from sorteios.servicos.temas import ServicoTemas
    from sorteios.servicos.transferencia import ServicoTransferencia

    try:
        banco = Banco(cfg.banco)
        amigo = ServicoAmigo(banco)
        correio = ServicoCorreio(banco, amigo, CofreWindows(), logo=cfg.ui / "assets" / "logo-branca.png")
        api = Api(cfg, ServicoListas(banco), ServicoSorteios(banco), ServicoTemas(cfg.temas, banco), amigo, correio, criar_atualizador(RAIZ),
                  ServicoTransferencia(banco))
    except Exception as e:  # pragma: no cover - falha de arranque
        log.exception("Falha ao iniciar")
        windows.aviso(NOME_APP, f"Não foi possível iniciar o app:\n\n{e}")
        return 1

    cache_webview.renovar_se_mudou(cfg.cache_webview, cfg.ui, __version__)
    x, y, largura, altura = windows.area_util()
    janela = webview.create_window(
        NOME_APP,
        url=str(cfg.ui / "index.html"),
        js_api=api,
        x=x,
        y=y,
        width=largura,
        height=altura,
        min_size=(1100, 680),
        frameless=True,
        easy_drag=False,
        background_color="#0A0406",
        text_select=False,
    )
    api._vincular(janela, area=(x, y, largura, altura))
    janela.events.shown += lambda: windows.encaixar_na_area(janela)
    log.info("%s %s iniciado (dados em %s)", NOME_APP, __version__, cfg.dados)
    webview.start(
        gui="edgechromium",
        http_server=True,
        debug=debug,
        private_mode=False,
        storage_path=str(cfg.cache_webview),
        icon=str(cfg.icone),
    )
    log.info("App encerrado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
