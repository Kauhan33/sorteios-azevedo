"""Caminhos e configurações do aplicativo.

Dois modos:
- Desenvolvimento (rodando o código): dados em ``<projeto>/dados`` e temas em ``<projeto>/temas``.
- Instalado (executável gerado pelo PyInstaller): o programa fica na pasta de instalação
  (só leitura na prática) e tudo que muda fica em ``%LOCALAPPDATA%\\SorteiosAzevedo``:
  ``dados`` (banco, logs, exportações) e ``temas`` (os temas oficiais são copiados para lá a
  cada abertura; temas novos criados pelo usuário ficam ao lado e não são tocados).

A pasta de dados pode ser trocada pela variável de ambiente SORTEIOS_DADOS.
"""
from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

CONGELADO = bool(getattr(sys, "frozen", False))
LOCAL = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SorteiosAzevedo"

if CONGELADO:
    BASE = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    RAIZ = Path(sys.executable).parent
else:
    RAIZ = Path(__file__).resolve().parents[2]
    BASE = RAIZ / "app"
PASTA_APP = BASE


@dataclass(frozen=True, slots=True)
class Configuracao:
    dados: Path
    temas: Path
    ui: Path
    icone: Path
    cache_webview: Path

    @property
    def banco(self) -> Path:
        return self.dados / "sorteios.db"

    @property
    def logs(self) -> Path:
        return self.dados / "logs"

    @property
    def exportacoes(self) -> Path:
        return self.dados / "exportacoes"

    def preparar(self) -> "Configuracao":
        for pasta in (self.dados, self.logs, self.exportacoes, self.cache_webview, self.temas):
            pasta.mkdir(parents=True, exist_ok=True)
        return self


def _sincronizar_temas_oficiais(origem: Path, destino: Path) -> None:
    """Copia os temas que vêm com o programa (sobrescreve só esses)."""
    if not origem.is_dir():
        return
    for tema in origem.iterdir():
        if tema.is_dir():
            shutil.copytree(tema, destino / tema.name, dirs_exist_ok=True)


def carregar() -> Configuracao:
    if CONGELADO:
        dados = Path(os.environ.get("SORTEIOS_DADOS", LOCAL / "dados"))
        temas = LOCAL / "temas"
        cfg = Configuracao(
            dados=dados,
            temas=temas,
            ui=BASE / "ui",
            icone=BASE / "assets" / "icone.ico",
            cache_webview=LOCAL / "webview",
        ).preparar()
        _sincronizar_temas_oficiais(BASE / "temas", temas)
        return cfg

    dados = Path(os.environ.get("SORTEIOS_DADOS", RAIZ / "dados"))
    return Configuracao(
        dados=dados,
        temas=RAIZ / "temas",
        ui=PASTA_APP / "ui",
        icone=PASTA_APP / "assets" / "icone.ico",
        # Cache do WebView2 fica fora da pasta do projeto (não vai para o backup).
        cache_webview=LOCAL / "webview",
    ).preparar()
