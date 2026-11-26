"""Caminhos e configurações do aplicativo.

A pasta de dados pode ser trocada pela variável de ambiente SORTEIOS_DADOS
(útil para testes ou para levar o app para outro computador).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
PASTA_APP = RAIZ / "app"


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
        for pasta in (self.dados, self.logs, self.exportacoes, self.cache_webview):
            pasta.mkdir(parents=True, exist_ok=True)
        return self


def carregar() -> Configuracao:
    dados = Path(os.environ.get("SORTEIOS_DADOS", RAIZ / "dados"))
    # Cache do WebView2 fica fora da pasta do projeto (não vai para o backup).
    local = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SorteiosAzevedo" / "webview"
    return Configuracao(
        dados=dados,
        temas=RAIZ / "temas",
        ui=PASTA_APP / "ui",
        icone=PASTA_APP / "assets" / "icone.ico",
        cache_webview=local,
    ).preparar()
