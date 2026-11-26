"""Repositórios: todo o SQL do app fica aqui.

Cada função recebe a conexão da transação em andamento (padrão unit of work),
assim um serviço compõe várias operações numa única transação atômica.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..dominio.modelos import Ganhador, Lista, Participante, Sorteio
from .banco import agora

Con = sqlite3.Connection


# ------------------------------------------------------------------ listas
class Listas:
    @staticmethod
    def todas(con: Con) -> list[Lista]:
        linhas = con.execute(
            """
            SELECT l.*,
                   (SELECT COUNT(*) FROM participante p WHERE p.lista_id = l.id) AS total,
                   (SELECT COUNT(DISTINCT g.participante_id)
                      FROM ganhador g JOIN sorteio s ON s.id = g.sorteio_id
                     WHERE s.lista_id = l.id AND s.sem_repetir = 1) AS ganhadores
              FROM lista l
             ORDER BY l.atualizada_em DESC
            """
        ).fetchall()
        return [Lista(**dict(r)) for r in linhas]

    @staticmethod
    def por_id(con: Con, lista_id: int) -> Lista | None:
        r = con.execute("SELECT * FROM lista WHERE id = ?", (lista_id,)).fetchone()
        return Lista(**dict(r)) if r else None

    @staticmethod
    def por_nome(con: Con, nome: str) -> Lista | None:
        r = con.execute("SELECT * FROM lista WHERE nome = ? COLLATE NOCASE", (nome,)).fetchone()
        return Lista(**dict(r)) if r else None

    @staticmethod
    def inserir(con: Con, nome: str, descricao: str) -> int:
        t = agora()
        cur = con.execute(
            "INSERT INTO lista (nome, descricao, criada_em, atualizada_em) VALUES (?, ?, ?, ?)",
            (nome, descricao, t, t),
        )
        return int(cur.lastrowid)

    @staticmethod
    def atualizar(con: Con, lista_id: int, nome: str, descricao: str) -> None:
        con.execute(
            "UPDATE lista SET nome = ?, descricao = ?, atualizada_em = ? WHERE id = ?",
            (nome, descricao, agora(), lista_id),
        )

    @staticmethod
    def tocar(con: Con, lista_id: int) -> None:
        con.execute("UPDATE lista SET atualizada_em = ? WHERE id = ?", (agora(), lista_id))

    @staticmethod
    def excluir(con: Con, lista_id: int) -> None:
        con.execute("DELETE FROM lista WHERE id = ?", (lista_id,))


# ------------------------------------------------------------ participantes
class Participantes:
    @staticmethod
    def da_lista(con: Con, lista_id: int) -> list[Participante]:
        linhas = con.execute(
            """
            SELECT p.id, p.lista_id, p.numero, p.nome, p.detalhe,
                   EXISTS (SELECT 1 FROM ganhador g JOIN sorteio s ON s.id = g.sorteio_id
                            WHERE g.participante_id = p.id AND s.sem_repetir = 1) AS ja_ganhou
              FROM participante p
             WHERE p.lista_id = ?
             ORDER BY p.numero
            """,
            (lista_id,),
        ).fetchall()
        return [Participante(**{**dict(r), "ja_ganhou": bool(r["ja_ganhou"])}) for r in linhas]

    @staticmethod
    def por_id(con: Con, participante_id: int) -> Participante | None:
        r = con.execute(
            "SELECT id, lista_id, numero, nome, detalhe FROM participante WHERE id = ?",
            (participante_id,),
        ).fetchone()
        return Participante(**dict(r)) if r else None

    @staticmethod
    def proximo_numero(con: Con, lista_id: int) -> int:
        return int(
            con.execute(
                "SELECT COALESCE(MAX(numero), 0) + 1 FROM participante WHERE lista_id = ?", (lista_id,)
            ).fetchone()[0]
        )

    @staticmethod
    def numero_em_uso(con: Con, lista_id: int, numero: int, exceto_id: int | None = None) -> bool:
        return (
            con.execute(
                "SELECT 1 FROM participante WHERE lista_id = ? AND numero = ? AND id IS NOT ?",
                (lista_id, numero, exceto_id),
            ).fetchone()
            is not None
        )

    @staticmethod
    def inserir(con: Con, lista_id: int, numero: int, nome: str, detalhe: str) -> int:
        cur = con.execute(
            "INSERT INTO participante (lista_id, numero, nome, detalhe, criado_em) VALUES (?, ?, ?, ?, ?)",
            (lista_id, numero, nome, detalhe, agora()),
        )
        return int(cur.lastrowid)

    @staticmethod
    def atualizar(con: Con, participante_id: int, numero: int, nome: str, detalhe: str) -> None:
        con.execute(
            "UPDATE participante SET numero = ?, nome = ?, detalhe = ? WHERE id = ?",
            (numero, nome, detalhe, participante_id),
        )

    @staticmethod
    def excluir(con: Con, participante_id: int) -> None:
        con.execute("DELETE FROM participante WHERE id = ?", (participante_id,))

    @staticmethod
    def renumerar(con: Con, ids_em_ordem: list[int]) -> None:
        # Dois passos para não violar UNIQUE(lista_id, numero) no meio do caminho.
        con.executemany("UPDATE participante SET numero = -? WHERE id = ?", [(i + 1, pid) for i, pid in enumerate(ids_em_ordem)])
        con.executemany("UPDATE participante SET numero = ? WHERE id = ?", [(i + 1, pid) for i, pid in enumerate(ids_em_ordem)])

    @staticmethod
    def elegiveis(con: Con, lista_id: int, sem_repetir: bool) -> list[Participante]:
        filtro = (
            """AND NOT EXISTS (SELECT 1 FROM ganhador g JOIN sorteio s ON s.id = g.sorteio_id
                                WHERE g.participante_id = p.id AND s.sem_repetir = 1)"""
            if sem_repetir
            else ""
        )
        linhas = con.execute(
            f"""SELECT p.id, p.lista_id, p.numero, p.nome, p.detalhe
                  FROM participante p WHERE p.lista_id = ? {filtro}
                 ORDER BY p.numero""",
            (lista_id,),
        ).fetchall()
        return [Participante(**dict(r)) for r in linhas]


# ----------------------------------------------------------------- sorteios
class Sorteios:
    @staticmethod
    def inserir(con: Con, s: Sorteio, elegiveis: list[dict[str, Any]]) -> int:
        cur = con.execute(
            """INSERT INTO sorteio (lista_id, lista_nome, titulo, tema, quantidade, sem_repetir,
                                   semente, impressao, elegiveis_json, total_elegiveis, realizado_em)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                s.lista_id, s.lista_nome, s.titulo, s.tema, s.quantidade, int(s.sem_repetir),
                s.semente, s.impressao, json.dumps(elegiveis, ensure_ascii=False), s.total_elegiveis,
                s.realizado_em,
            ),
        )
        sorteio_id = int(cur.lastrowid)
        con.executemany(
            "INSERT INTO ganhador (sorteio_id, ordem, participante_id, numero, nome, detalhe) VALUES (?, ?, ?, ?, ?, ?)",
            [(sorteio_id, g.ordem, g.participante_id, g.numero, g.nome, g.detalhe) for g in s.ganhadores],
        )
        return sorteio_id

    @staticmethod
    def _montar(con: Con, linhas: list[sqlite3.Row]) -> list[Sorteio]:
        resultado = []
        for r in linhas:
            d = dict(r)
            d.pop("elegiveis_json", None)
            d["sem_repetir"] = bool(d["sem_repetir"])
            gs = con.execute(
                "SELECT ordem, participante_id, numero, nome, detalhe FROM ganhador WHERE sorteio_id = ? ORDER BY ordem",
                (d["id"],),
            ).fetchall()
            resultado.append(Sorteio(**d, ganhadores=[Ganhador(**dict(g)) for g in gs]))
        return resultado

    @staticmethod
    def historico(con: Con, limite: int = 500) -> list[Sorteio]:
        linhas = con.execute("SELECT * FROM sorteio ORDER BY id DESC LIMIT ?", (limite,)).fetchall()
        return Sorteios._montar(con, linhas)

    @staticmethod
    def por_id(con: Con, sorteio_id: int) -> tuple[Sorteio, list[dict[str, Any]]] | None:
        r = con.execute("SELECT * FROM sorteio WHERE id = ?", (sorteio_id,)).fetchone()
        if not r:
            return None
        return Sorteios._montar(con, [r])[0], json.loads(r["elegiveis_json"])

    @staticmethod
    def contagem(con: Con) -> dict[str, int]:
        r = con.execute(
            """SELECT (SELECT COUNT(*) FROM lista) AS listas,
                      (SELECT COUNT(*) FROM participante) AS participantes,
                      (SELECT COUNT(*) FROM sorteio) AS sorteios,
                      (SELECT COUNT(*) FROM ganhador) AS premiados"""
        ).fetchone()
        return dict(r)


# ------------------------------------------------------------------ ajustes
class Ajustes:
    @staticmethod
    def ler(con: Con) -> dict[str, Any]:
        return {r["chave"]: json.loads(r["valor"]) for r in con.execute("SELECT chave, valor FROM ajuste")}

    @staticmethod
    def gravar(con: Con, valores: dict[str, Any]) -> None:
        con.executemany(
            "INSERT INTO ajuste (chave, valor) VALUES (?, ?) ON CONFLICT(chave) DO UPDATE SET valor = excluded.valor",
            [(k, json.dumps(v, ensure_ascii=False)) for k, v in valores.items()],
        )
