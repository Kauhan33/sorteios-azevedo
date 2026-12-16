"""Temas mensais.

Cada tema é uma pasta em ``temas/<id>/`` com um ``tema.json``. Imagens do
tema (fundo, logo) ficam na mesma pasta e são citadas como ``"arquivo:x.png"``;
viram data URLs ao serem enviadas para a interface.

O tema em uso é: o tema marcado para o mês atual (se houver) → senão o
tema ativo escolhido nos ajustes → senão "azevedo". Enquanto ninguém salvar
os ajustes, dezembro já vem marcado com o tema de Natal.
"""
from __future__ import annotations

import base64
import json
import logging
import mimetypes
from datetime import date
from pathlib import Path
from typing import Any

from ..dominio.modelos import AjustesTema, ErroNegocio
from ..infra.banco import Banco
from ..infra.repositorios import Ajustes

log = logging.getLogger(__name__)
PADRAO = "azevedo"
AJUSTES_PADRAO = AjustesTema(tema_ativo=PADRAO, temas_por_mes={"12": "natal"}).model_dump()


class ServicoTemas:
    def __init__(self, pasta: Path, banco: Banco) -> None:
        self.pasta = pasta
        self.banco = banco

    def _ler(self, pasta_tema: Path) -> dict[str, Any] | None:
        arq = pasta_tema / "tema.json"
        try:
            tema = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            log.warning("Tema inválido em %s: %s", pasta_tema, e)
            return None
        tema["id"] = pasta_tema.name
        return tema

    def listar(self) -> list[dict[str, Any]]:
        temas = [t for p in sorted(self.pasta.iterdir()) if p.is_dir() and (t := self._ler(p))]
        return [{"id": t["id"], "nome": t.get("nome", t["id"]), "descricao": t.get("descricao", ""),
                 "amostra": t.get("cores", {})} for t in temas]

    def carregar(self, tema_id: str) -> dict[str, Any]:
        pasta = (self.pasta / tema_id).resolve()
        if self.pasta.resolve() not in pasta.parents or not pasta.is_dir():
            raise ErroNegocio(f"Tema “{tema_id}” não encontrado.")
        tema = self._ler(pasta)
        if not tema:
            raise ErroNegocio(f"Tema “{tema_id}” com arquivo inválido.")
        return self._embutir_arquivos(tema, pasta)

    def _embutir_arquivos(self, valor: Any, pasta: Path) -> Any:
        if isinstance(valor, dict):
            return {k: self._embutir_arquivos(v, pasta) for k, v in valor.items()}
        if isinstance(valor, list):
            return [self._embutir_arquivos(v, pasta) for v in valor]
        if isinstance(valor, str) and valor.startswith("arquivo:"):
            arq = (pasta / valor.removeprefix("arquivo:")).resolve()
            if pasta not in arq.parents or not arq.is_file():
                log.warning("Arquivo de tema ausente: %s", arq)
                return None
            tipo = mimetypes.guess_type(arq.name)[0] or "application/octet-stream"
            return f"data:{tipo};base64,{base64.b64encode(arq.read_bytes()).decode()}"
        return valor

    # ---------------------------------------------------------------- ajustes
    def ajustes(self) -> dict[str, Any]:
        with self.banco.leitura() as con:
            gravados = Ajustes.ler(con)
        return {**AJUSTES_PADRAO, **{k: v for k, v in gravados.items() if k in AJUSTES_PADRAO}}

    def salvar_ajustes(self, dados: AjustesTema) -> dict[str, Any]:
        existentes = {t["id"] for t in self.listar()}
        if dados.tema_ativo not in existentes:
            raise ErroNegocio("Tema escolhido não existe.")
        meses = {m: t for m, t in dados.temas_por_mes.items() if t and t in existentes and m.isdigit() and 1 <= int(m) <= 12}
        with self.banco.transacao() as con:
            Ajustes.gravar(con, {**dados.model_dump(), "temas_por_mes": meses})
        return self.ajustes()

    def id_vigente(self, hoje: date | None = None) -> str:
        aj = self.ajustes()
        mes = str((hoje or date.today()).month)
        existentes = {t["id"] for t in self.listar()}
        for candidato in (aj["temas_por_mes"].get(mes), aj["tema_ativo"], PADRAO):
            if candidato in existentes:
                return candidato
        raise ErroNegocio("Nenhum tema disponível na pasta temas/.")

    def vigente(self) -> dict[str, Any]:
        return self.carregar(self.id_vigente())
