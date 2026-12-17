"""Levar uma lista (ou um grupo de amigo secreto) para outro computador: exportar e importar arquivos.

Cada arquivo é UM item (uma lista, com ou sem o histórico dos sorteios dela; ou um grupo de amigo secreto, com ou
sem o resultado). Formato: JSON em UTF-8 com cabeçalho e soma SHA-256 do conteúdo, para detectar arquivo cortado ou
alterado. A importação sempre CRIA um item novo (nunca sobrescreve): se o nome já existir, ganha o sufixo
"(importada)". A senha do e-mail nunca entra em arquivo nenhum.

Privacidade: o arquivo do amigo secreto com resultado contém quem tirou quem. Quem recebe o arquivo, vê.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .. import __version__
from ..dominio.modelos import (
    Anulado,
    ErroNegocio,
    Ganhador,
    Sorteio,
    email_valido,
    MAX_PREMIO,
    MAX_PREMIOS,
)
from ..infra.banco import Banco, agora
from ..infra.repositorios import AmigoGrupos, AmigoParticipantes, Listas, Participantes, Sorteios
from . import motor
from .amigo import MINIMO

FORMATO = "sorteios-azevedo"
VERSAO_ARQUIVO = 1
EXT_LISTA = ".slista"
EXT_AMIGO = ".samigo"
EXT_PACOTE = ".spacote"
TAMANHO_MAXIMO = 25 * 1024 * 1024
MAX_PESSOAS = 5000
MAX_SORTEIOS = 2000
MAX_ITENS_PACOTE = 500


# ----------------------------------------------------------------- modelos do arquivo
class _Base(BaseModel):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)


class _PartLista(_Base):
    id: int
    numero: int = Field(ge=1, le=10_000_000)
    nome: str = Field(min_length=1, max_length=120)
    detalhe: str = Field(default="", max_length=120)


class _Ganh(_Base):
    ordem: int = Field(ge=1)
    participante_id: int | None = None
    numero: int
    nome: str = Field(max_length=120)
    detalhe: str = Field(default="", max_length=120)
    premio: str = Field(default="", max_length=120)


class _Anulado(_Base):
    ordem: int = Field(ge=1)
    numero: int
    nome: str = Field(max_length=120)
    detalhe: str = Field(default="", max_length=120)
    premio: str = Field(default="", max_length=120)
    semente: str = Field(min_length=1, max_length=200)
    anulado_em: str = Field(max_length=40)


class _Elegivel(_Base):
    id: int | None = None
    numero: int
    nome: str = Field(max_length=120)
    detalhe: str = Field(default="", max_length=120)


class _SorteioLista(_Base):
    titulo: str = Field(default="", max_length=200)
    tema: str = Field(max_length=80)
    quantidade: int = Field(ge=1)
    sem_repetir: bool
    semente: str = Field(min_length=1, max_length=200)
    impressao: str = Field(min_length=1, max_length=200)
    total_elegiveis: int = Field(ge=0)
    realizado_em: str = Field(max_length=40)
    elegiveis: list[_Elegivel]
    ganhadores: list[_Ganh]
    anulados: list[_Anulado] = Field(default_factory=list, max_length=MAX_PESSOAS)


class _DadosLista(_Base):
    nome: str = Field(min_length=1, max_length=80)
    descricao: str = Field(default="", max_length=300)
    premios: str = Field(default="", max_length=MAX_PREMIOS * (MAX_PREMIO + 1))
    criada_em: str = Field(default="", max_length=40)
    participantes: list[_PartLista] = Field(max_length=MAX_PESSOAS)
    sorteios: list[_SorteioLista] = Field(default_factory=list, max_length=MAX_SORTEIOS)

    @field_validator("participantes")
    @classmethod
    def _numeros_unicos(cls, v: list[_PartLista]) -> list[_PartLista]:
        if len({p.numero for p in v}) != len(v):
            raise ValueError("há números repetidos entre os participantes")
        if len({p.id for p in v}) != len(v):
            raise ValueError("há participantes repetidos")
        return v


class _PartAmigo(_Base):
    nome: str = Field(min_length=1, max_length=120)
    setor: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)
    tirou: int | None = None  # posição (0, 1, 2…) de quem esta pessoa tirou, dentro da lista de participantes
    email_enviado_em: str | None = Field(default=None, max_length=40)
    email_erro: str = Field(default="", max_length=300)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        if v and not email_valido(v):
            raise ValueError("há um e-mail inválido")
        return v


class _SorteioAmigo(_Base):
    sorteado_em: str = Field(max_length=40)
    semente: str = Field(min_length=1, max_length=200)


class _DadosAmigo(_Base):
    nome: str = Field(min_length=1, max_length=80)
    descricao: str = Field(default="", max_length=300)
    mensagem: str = Field(default="", max_length=800)
    evitar_troca_direta: bool = True
    criado_em: str = Field(default="", max_length=40)
    participantes: list[_PartAmigo] = Field(max_length=MAX_PESSOAS)
    sorteio: _SorteioAmigo | None = None


class _DadosPacote(_Base):
    listas: list[_DadosLista] = Field(default_factory=list, max_length=MAX_ITENS_PACOTE)
    amigos: list[_DadosAmigo] = Field(default_factory=list, max_length=MAX_ITENS_PACOTE)

    @field_validator("amigos")
    @classmethod
    def _algo(cls, v: list[_DadosAmigo], info) -> list[_DadosAmigo]:
        if not v and not info.data.get("listas"):
            raise ValueError("o pacote está vazio")
        return v


_MODELOS = {"lista": _DadosLista, "amigo": _DadosAmigo, "pacote": _DadosPacote}
_ARTIGO = {"lista": "uma lista", "amigo": "um grupo de amigo secreto", "pacote": "um pacote com vários itens"}


# ----------------------------------------------------------------- arquivo
def _soma(dados: dict[str, Any]) -> str:
    canonico = json.dumps(dados, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


def _embrulhar(tipo: Literal["lista", "amigo", "pacote"], dados: dict[str, Any]) -> dict[str, Any]:
    return {
        "formato": FORMATO, "tipo": tipo, "versao": VERSAO_ARQUIVO, "app_versao": __version__,
        "exportado_em": agora(), "sha256": _soma(dados), "dados": dados,
    }


def gravar(caminho: Path, pacote: dict[str, Any]) -> Path:
    caminho.write_text(json.dumps(pacote, ensure_ascii=False, indent=1), encoding="utf-8")
    return caminho


def ler(caminho: Path | str, tipo: Literal["lista", "amigo", "pacote"]) -> BaseModel:
    """Lê e valida um arquivo exportado. Qualquer problema vira ErroNegocio com mensagem para o usuário."""
    p = Path(caminho)
    try:
        if p.stat().st_size > TAMANHO_MAXIMO:
            raise ErroNegocio("O arquivo é grande demais para ser uma exportação do Sorteios Azevedo.")
        bruto = json.loads(p.read_text(encoding="utf-8-sig"))
    except ErroNegocio:
        raise
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise ErroNegocio("Não consegui ler este arquivo. Ele não parece ser uma exportação do Sorteios Azevedo.") from None
    if not isinstance(bruto, dict) or bruto.get("formato") != FORMATO or not isinstance(bruto.get("dados"), dict):
        raise ErroNegocio("Este arquivo não é uma exportação do Sorteios Azevedo.")
    if bruto.get("tipo") != tipo:
        quem = _ARTIGO.get(bruto.get("tipo"), "outro tipo de dado")
        pedido = _ARTIGO[tipo]
        raise ErroNegocio(f"Este arquivo contém {quem}, mas aqui você está importando {pedido}.")
    if not isinstance(bruto.get("versao"), int) or bruto["versao"] > VERSAO_ARQUIVO:
        raise ErroNegocio("Este arquivo foi gerado por uma versão mais nova do app. Atualize o app e tente de novo.")
    if bruto.get("sha256") != _soma(bruto["dados"]):
        raise ErroNegocio("O arquivo está corrompido ou foi alterado depois de exportado. Exporte de novo na máquina de origem.")
    try:
        return _MODELOS[tipo].model_validate(bruto["dados"])
    except ValidationError as e:
        erro = e.errors()[0]
        onde = ".".join(str(x) for x in erro["loc"])
        raise ErroNegocio(f"O arquivo tem dados inválidos ({onde}: {erro['msg']}).") from None


# ----------------------------------------------------------------- serviço
def _nome_livre(con: sqlite3.Connection, tabela: str, nome: str, limite: int) -> str:
    def existe(n: str) -> bool:
        return con.execute(f"SELECT 1 FROM {tabela} WHERE nome = ? COLLATE NOCASE", (n,)).fetchone() is not None

    if not existe(nome):
        return nome
    for i in range(1, 1000):
        sufixo = " (importada)" if i == 1 else f" (importada {i})"
        candidato = nome[: limite - len(sufixo)].rstrip() + sufixo
        if not existe(candidato):
            return candidato
    raise ErroNegocio("Não consegui achar um nome livre para importar. Renomeie o item existente.")


class ServicoTransferencia:
    def __init__(self, banco: Banco) -> None:
        self.banco = banco

    # ---- lista
    def exportar_lista(self, lista_id: int, incluir_sorteios: bool = True) -> dict[str, Any]:
        with self.banco.leitura() as con:
            lista = Listas.por_id(con, lista_id)
            if not lista:
                raise ErroNegocio("Lista não encontrada.")
            pessoas = Participantes.da_lista(con, lista_id)
            sorteios: list[dict[str, Any]] = []
            if incluir_sorteios:
                ids = [r["id"] for r in con.execute("SELECT id FROM sorteio WHERE lista_id = ? ORDER BY id", (lista_id,))]
                for sid in ids:
                    s, elegiveis = Sorteios.por_id(con, sid)  # type: ignore[misc]
                    sorteios.append({
                        "titulo": s.titulo, "tema": s.tema, "quantidade": s.quantidade, "sem_repetir": s.sem_repetir,
                        "semente": s.semente, "impressao": s.impressao, "total_elegiveis": s.total_elegiveis,
                        "realizado_em": s.realizado_em, "elegiveis": elegiveis,
                        "ganhadores": [{"ordem": g.ordem, "participante_id": g.participante_id, "numero": g.numero,
                                        "nome": g.nome, "detalhe": g.detalhe, "premio": g.premio}
                                       for g in s.ganhadores],
                        "anulados": [asdict(a) for a in s.anulados],
                    })
        dados = {
            "nome": lista.nome, "descricao": lista.descricao, "premios": lista.premios, "criada_em": lista.criada_em,
            "participantes": [{"id": p.id, "numero": p.numero, "nome": p.nome, "detalhe": p.detalhe} for p in pessoas],
            "sorteios": sorteios,
        }
        return _embrulhar("lista", dados)

    def importar_lista(self, caminho: Path | str) -> dict[str, Any]:
        d: _DadosLista = ler(caminho, "lista")  # type: ignore[assignment]
        with self.banco.transacao() as con:
            return self._criar_lista(con, d)

    @staticmethod
    def _criar_lista(con: sqlite3.Connection, d: _DadosLista) -> dict[str, Any]:
        nome = _nome_livre(con, "lista", d.nome, 80)
        lista_id = Listas.inserir(con, nome, d.descricao, d.premios)
        novos: dict[int, int] = {}
        for p in sorted(d.participantes, key=lambda x: x.id):
            novos[p.id] = Participantes.inserir(con, lista_id, p.numero, p.nome, p.detalhe)
        for s in d.sorteios:
            registro = Sorteio(
                id=0, lista_id=lista_id, lista_nome=nome, titulo=s.titulo, tema=s.tema, quantidade=s.quantidade,
                sem_repetir=s.sem_repetir, semente=s.semente, impressao=s.impressao, total_elegiveis=s.total_elegiveis,
                realizado_em=s.realizado_em,
                ganhadores=[Ganhador(ordem=g.ordem, participante_id=novos.get(g.participante_id) if g.participante_id is not None else None,
                                     numero=g.numero, nome=g.nome, detalhe=g.detalhe, premio=g.premio) for g in s.ganhadores],
                anulados=[Anulado(**a.model_dump()) for a in s.anulados],
            )
            # O instantâneo dos elegíveis é guardado como veio: é ele que a verificação refaz.
            Sorteios.inserir(con, registro, [e.model_dump() for e in s.elegiveis])
        return {
            "id": lista_id, "nome": nome, "nome_original": d.nome, "renomeada": nome != d.nome,
            "participantes": len(d.participantes), "sorteios": len(d.sorteios),
        }

    # ---- amigo secreto
    def exportar_grupo(self, grupo_id: int, incluir_resultado: bool = True) -> dict[str, Any]:
        with self.banco.leitura() as con:
            g = AmigoGrupos.por_id(con, grupo_id)
            if not g:
                raise ErroNegocio("Grupo não encontrado.")
            semente, _ = AmigoGrupos.auditoria(con, grupo_id)
            linhas = con.execute(
                """SELECT id, nome, setor, email, tirou_id, email_enviado_em, email_erro
                     FROM amigo_participante WHERE grupo_id = ? ORDER BY id""", (grupo_id,)).fetchall()
        com_resultado = bool(incluir_resultado and g.sorteado_em and semente)
        posicao = {r["id"]: i for i, r in enumerate(linhas)}
        pessoas = []
        for r in linhas:
            item: dict[str, Any] = {"nome": r["nome"], "setor": r["setor"], "email": r["email"]}
            if com_resultado:
                item["tirou"] = posicao.get(r["tirou_id"])
                item["email_enviado_em"] = r["email_enviado_em"]
                item["email_erro"] = r["email_erro"]
            pessoas.append(item)
        dados = {
            "nome": g.nome, "descricao": g.descricao, "mensagem": g.mensagem,
            "evitar_troca_direta": g.evitar_troca_direta, "criado_em": g.criado_em, "participantes": pessoas,
            "sorteio": {"sorteado_em": g.sorteado_em, "semente": semente} if com_resultado else None,
        }
        return _embrulhar("amigo", dados)

    def importar_grupo(self, caminho: Path | str) -> dict[str, Any]:
        d: _DadosAmigo = ler(caminho, "amigo")  # type: ignore[assignment]
        pares = self._pares_validados(d)
        with self.banco.transacao() as con:
            return self._criar_grupo(con, d, pares)

    def _pares_validados(self, d: _DadosAmigo) -> list[int] | None:
        return self._validar_resultado(d, len(d.participantes)) if d.sorteio is not None else None

    @staticmethod
    def _criar_grupo(con: sqlite3.Connection, d: _DadosAmigo, pares: list[int] | None) -> dict[str, Any]:
        n = len(d.participantes)
        nome = _nome_livre(con, "amigo_grupo", d.nome, 80)
        gid = AmigoGrupos.inserir(con, nome, d.descricao, d.mensagem, d.evitar_troca_direta)
        ids = [AmigoParticipantes.inserir(con, gid, p.nome, p.setor, p.email) for p in d.participantes]
        if pares is not None and d.sorteio is not None:
            AmigoParticipantes.gravar_pares(con, [(ids[i], ids[pares[i]]) for i in range(n)])
            AmigoGrupos.gravar_sorteio(con, gid, d.sorteio.semente, motor.impressao_do_grupo(ids, d.evitar_troca_direta),
                                       d.evitar_troca_direta)
            con.execute("UPDATE amigo_grupo SET sorteado_em = ? WHERE id = ?", (d.sorteio.sorteado_em, gid))
            for pid, p in zip(ids, d.participantes):
                if p.email_enviado_em and p.email:
                    con.execute("UPDATE amigo_participante SET email_enviado_em = ? WHERE id = ?", (p.email_enviado_em, pid))
                elif p.email_erro:
                    con.execute("UPDATE amigo_participante SET email_erro = ? WHERE id = ?", (p.email_erro, pid))
        return {
            "id": gid, "nome": nome, "nome_original": d.nome, "renomeado": nome != d.nome,
            "participantes": n, "com_resultado": pares is not None,
        }

    # ---- pacote (vários itens de uma vez)
    def resumo_para_exportar(self) -> dict[str, Any]:
        """O que dá para escolher na exportação em massa."""
        with self.banco.leitura() as con:
            listas = [dict(r) for r in con.execute(
                """SELECT l.id, l.nome, (SELECT COUNT(*) FROM participante WHERE lista_id = l.id) AS participantes,
                          (SELECT COUNT(*) FROM sorteio WHERE lista_id = l.id) AS sorteios
                     FROM lista l ORDER BY l.nome COLLATE NOCASE""")]
            grupos = [dict(r) for r in con.execute(
                """SELECT g.id, g.nome, g.sorteado_em IS NOT NULL AS sorteado,
                          (SELECT COUNT(*) FROM amigo_participante WHERE grupo_id = g.id) AS pessoas
                     FROM amigo_grupo g ORDER BY g.nome COLLATE NOCASE""")]
        for g in grupos:
            g["sorteado"] = bool(g["sorteado"])
        return {"listas": listas, "grupos": grupos}

    def exportar_pacote(self, lista_ids: list[int], grupo_ids: list[int],
                        incluir_sorteios: bool = True, incluir_resultado: bool = True) -> dict[str, Any]:
        lista_ids = list(dict.fromkeys(lista_ids))
        grupo_ids = list(dict.fromkeys(grupo_ids))
        if not lista_ids and not grupo_ids:
            raise ErroNegocio("Escolha pelo menos uma lista ou um grupo para exportar.")
        if len(lista_ids) > MAX_ITENS_PACOTE or len(grupo_ids) > MAX_ITENS_PACOTE:
            raise ErroNegocio("Itens demais num único pacote.")
        dados = {
            "listas": [self.exportar_lista(i, incluir_sorteios)["dados"] for i in lista_ids],
            "amigos": [self.exportar_grupo(i, incluir_resultado)["dados"] for i in grupo_ids],
        }
        return _embrulhar("pacote", dados)

    def importar_pacote(self, caminho: Path | str) -> dict[str, Any]:
        """Tudo ou nada: se um item falhar, nenhum é importado."""
        d: _DadosPacote = ler(caminho, "pacote")  # type: ignore[assignment]
        pares = [self._pares_validados(g) for g in d.amigos]
        with self.banco.transacao() as con:
            listas = [self._criar_lista(con, x) for x in d.listas]
            grupos = [self._criar_grupo(con, g, p) for g, p in zip(d.amigos, pares)]
        return {
            "listas": listas, "grupos": grupos,
            "renomeados": sum(1 for x in listas if x["renomeada"]) + sum(1 for x in grupos if x["renomeado"]),
        }

    @staticmethod
    def _validar_resultado(d: _DadosAmigo, n: int) -> list[int]:
        """Confere se os pares do arquivo são um sorteio válido E saíram da semente (senão, foi adulterado)."""
        assert d.sorteio is not None
        if n < MINIMO:
            raise ErroNegocio("O resultado no arquivo é inválido (poucas pessoas).")
        pares = [p.tirou for p in d.participantes]
        if None in pares or sorted(pares) != list(range(n)) or any(pares[i] == i for i in range(n)):  # type: ignore[arg-type,type-var]
            raise ErroNegocio("O resultado no arquivo é inválido (alguém repetido, sem amigo ou tirou a si mesmo).")
        try:
            perm = motor.sortear_amigos(n, d.sorteio.semente, d.evitar_troca_direta)
        except Exception:
            raise ErroNegocio("A semente do sorteio no arquivo é inválida.") from None
        if list(perm) != pares:
            raise ErroNegocio("O resultado no arquivo não confere com a semente do sorteio: o arquivo foi alterado.")
        return [int(x) for x in pares]  # type: ignore[arg-type]


def nome_arquivo(base: str, ext: str) -> str:
    limpo = "".join(c for c in base if c not in '\\/:*?"<>|').strip() or "exportacao"
    return f"{limpo} - {datetime.now():%Y-%m-%d}{ext}"
