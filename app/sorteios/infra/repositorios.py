"""Repositórios: todo o SQL do app fica aqui.

Cada função recebe a conexão da transação em andamento (padrão unit of work),
assim um serviço compõe várias operações numa única transação atômica.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..dominio.modelos import AmigoGrupo, AmigoParticipante, Anulado, Ganhador, Lista, Participante, Sorteio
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
                   (SELECT COUNT(*) FROM participante p
                     WHERE p.lista_id = l.id
                       AND EXISTS (SELECT 1 FROM ganhador g JOIN sorteio s ON s.id = g.sorteio_id
                                    WHERE g.participante_codigo = p.codigo AND s.sem_repetir = 1)) AS ganhadores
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
    def inserir(con: Con, nome: str, descricao: str, premios: str = "") -> int:
        t = agora()
        cur = con.execute(
            "INSERT INTO lista (nome, descricao, premios, criada_em, atualizada_em) VALUES (?, ?, ?, ?, ?)",
            (nome, descricao, premios, t, t),
        )
        return int(cur.lastrowid)

    @staticmethod
    def atualizar(con: Con, lista_id: int, nome: str, descricao: str) -> None:
        con.execute(
            "UPDATE lista SET nome = ?, descricao = ?, atualizada_em = ? WHERE id = ?",
            (nome, descricao, agora(), lista_id),
        )

    @staticmethod
    def definir_premios(con: Con, lista_id: int, premios: str) -> None:
        con.execute("UPDATE lista SET premios = ?, atualizada_em = ? WHERE id = ?", (premios, agora(), lista_id))

    @staticmethod
    def premios_entregues(con: Con, lista_id: int) -> list[sqlite3.Row]:
        """Prêmios que já saíram nos sorteios desta lista, do mais antigo para o mais novo."""
        return con.execute(
            """SELECT g.premio, g.nome FROM ganhador g JOIN sorteio s ON s.id = g.sorteio_id
                WHERE s.lista_id = ? AND g.premio <> '' ORDER BY s.id, g.ordem""",
            (lista_id,),
        ).fetchall()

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
                            WHERE g.participante_codigo = p.codigo AND s.sem_repetir = 1) AS ja_ganhou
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
                                WHERE g.participante_codigo = p.codigo AND s.sem_repetir = 1)"""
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
            """INSERT INTO ganhador (sorteio_id, ordem, participante_id, numero, nome, detalhe, premio, participante_codigo)
               VALUES (?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT codigo FROM participante WHERE id = ?), ''))""",
            [(sorteio_id, g.ordem, g.participante_id, g.numero, g.nome, g.detalhe, g.premio, g.participante_id)
             for g in s.ganhadores],
        )
        for a in s.anulados:
            Sorteios.anular(con, sorteio_id, a)
        return sorteio_id

    @staticmethod
    def anular(con: Con, sorteio_id: int, a: Anulado) -> None:
        con.execute(
            """INSERT INTO anulado (sorteio_id, seq, ordem, numero, nome, detalhe, premio, semente, anulado_em)
               VALUES (?, (SELECT COUNT(*) + 1 FROM anulado WHERE sorteio_id = ?), ?, ?, ?, ?, ?, ?, ?)""",
            (sorteio_id, sorteio_id, a.ordem, a.numero, a.nome, a.detalhe, a.premio, a.semente, a.anulado_em),
        )

    @staticmethod
    def trocar_ganhador(con: Con, sorteio_id: int, g: Ganhador) -> None:
        con.execute(
            """UPDATE ganhador SET participante_id = ?, numero = ?, nome = ?, detalhe = ?,
                      participante_codigo = COALESCE((SELECT codigo FROM participante WHERE id = ?), '')
                WHERE sorteio_id = ? AND ordem = ?""",
            (g.participante_id, g.numero, g.nome, g.detalhe, g.participante_id, sorteio_id, g.ordem),
        )

    @staticmethod
    def _montar(con: Con, linhas: list[sqlite3.Row]) -> list[Sorteio]:
        resultado = []
        for r in linhas:
            d = dict(r)
            d.pop("elegiveis_json", None)
            d["sem_repetir"] = bool(d["sem_repetir"])
            gs = con.execute(
                # o id sai do código: fica vazio se a pessoa foi excluída, mesmo que o id antigo já seja de outra
                """SELECT ordem, (SELECT p.id FROM participante p WHERE p.codigo = g.participante_codigo) AS participante_id,
                          numero, nome, detalhe, premio
                     FROM ganhador g WHERE sorteio_id = ? ORDER BY ordem""",
                (d["id"],),
            ).fetchall()
            anulados = con.execute(
                """SELECT ordem, numero, nome, detalhe, premio, semente, anulado_em
                     FROM anulado WHERE sorteio_id = ? ORDER BY seq""",
                (d["id"],),
            ).fetchall()
            resultado.append(Sorteio(**d, ganhadores=[Ganhador(**dict(g)) for g in gs],
                                     anulados=[Anulado(**dict(a)) for a in anulados]))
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


# ------------------------------------------------------------ amigo secreto
_COLUNAS_AMIGO = "id, grupo_id, nome, setor, email, email_enviado_em, email_erro"


class AmigoGrupos:
    @staticmethod
    def _grupo(r: sqlite3.Row) -> AmigoGrupo:
        d = {k: r[k] for k in ("id", "nome", "descricao", "mensagem", "criado_em", "atualizado_em", "sorteado_em",
                               "total", "sem_email", "enviados")}
        return AmigoGrupo(**d, evitar_troca_direta=bool(r["evitar_troca_direta"]))

    _SELECT = """
        SELECT g.id, g.nome, g.descricao, g.mensagem, g.evitar_troca_direta, g.criado_em, g.atualizado_em, g.sorteado_em,
               (SELECT COUNT(*) FROM amigo_participante p WHERE p.grupo_id = g.id) AS total,
               (SELECT COUNT(*) FROM amigo_participante p WHERE p.grupo_id = g.id AND p.email = '') AS sem_email,
               (SELECT COUNT(*) FROM amigo_participante p WHERE p.grupo_id = g.id AND p.email_enviado_em IS NOT NULL) AS enviados
          FROM amigo_grupo g"""

    @staticmethod
    def todos(con: Con) -> list[AmigoGrupo]:
        linhas = con.execute(f"{AmigoGrupos._SELECT} ORDER BY g.atualizado_em DESC").fetchall()
        return [AmigoGrupos._grupo(r) for r in linhas]

    @staticmethod
    def por_id(con: Con, grupo_id: int) -> AmigoGrupo | None:
        r = con.execute(f"{AmigoGrupos._SELECT} WHERE g.id = ?", (grupo_id,)).fetchone()
        return AmigoGrupos._grupo(r) if r else None

    @staticmethod
    def inserir(con: Con, nome: str, descricao: str, mensagem: str, evitar_troca_direta: bool) -> int:
        t = agora()
        cur = con.execute(
            """INSERT INTO amigo_grupo (nome, descricao, mensagem, evitar_troca_direta, criado_em, atualizado_em)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (nome, descricao, mensagem, int(evitar_troca_direta), t, t),
        )
        return int(cur.lastrowid)

    @staticmethod
    def atualizar(con: Con, grupo_id: int, nome: str, descricao: str, mensagem: str, evitar_troca_direta: bool) -> None:
        con.execute(
            """UPDATE amigo_grupo SET nome = ?, descricao = ?, mensagem = ?, evitar_troca_direta = ?, atualizado_em = ?
                WHERE id = ?""",
            (nome, descricao, mensagem, int(evitar_troca_direta), agora(), grupo_id),
        )

    @staticmethod
    def tocar(con: Con, grupo_id: int) -> None:
        con.execute("UPDATE amigo_grupo SET atualizado_em = ? WHERE id = ?", (agora(), grupo_id))

    @staticmethod
    def excluir(con: Con, grupo_id: int) -> None:
        con.execute("DELETE FROM amigo_grupo WHERE id = ?", (grupo_id,))

    @staticmethod
    def auditoria(con: Con, grupo_id: int) -> tuple[str | None, str | None]:
        r = con.execute("SELECT semente, impressao FROM amigo_grupo WHERE id = ?", (grupo_id,)).fetchone()
        return (r["semente"], r["impressao"]) if r else (None, None)

    @staticmethod
    def gravar_sorteio(con: Con, grupo_id: int, semente: str, impressao: str, evitar_troca_direta: bool) -> None:
        t = agora()
        con.execute(
            """UPDATE amigo_grupo SET sorteado_em = ?, semente = ?, impressao = ?, evitar_troca_direta = ?, atualizado_em = ?
                WHERE id = ?""",
            (t, semente, impressao, int(evitar_troca_direta), t, grupo_id),
        )

    @staticmethod
    def limpar_sorteio(con: Con, grupo_id: int) -> None:
        con.execute(
            "UPDATE amigo_grupo SET sorteado_em = NULL, semente = NULL, impressao = NULL, atualizado_em = ? WHERE id = ?",
            (agora(), grupo_id),
        )
        con.execute(
            """UPDATE amigo_participante SET tirou_id = NULL, email_enviado_em = NULL, email_erro = ''
                WHERE grupo_id = ?""",
            (grupo_id,),
        )


class AmigoParticipantes:
    @staticmethod
    def do_grupo(con: Con, grupo_id: int) -> list[AmigoParticipante]:
        linhas = con.execute(
            f"SELECT {_COLUNAS_AMIGO} FROM amigo_participante WHERE grupo_id = ? ORDER BY nome COLLATE NOCASE, id",
            (grupo_id,),
        ).fetchall()
        return [AmigoParticipante(**dict(r)) for r in linhas]

    @staticmethod
    def por_id(con: Con, participante_id: int) -> AmigoParticipante | None:
        r = con.execute(f"SELECT {_COLUNAS_AMIGO} FROM amigo_participante WHERE id = ?", (participante_id,)).fetchone()
        return AmigoParticipante(**dict(r)) if r else None

    @staticmethod
    def inserir(con: Con, grupo_id: int, nome: str, setor: str, email: str) -> int:
        cur = con.execute(
            "INSERT INTO amigo_participante (grupo_id, nome, setor, email, criado_em) VALUES (?, ?, ?, ?, ?)",
            (grupo_id, nome, setor, email, agora()),
        )
        return int(cur.lastrowid)

    @staticmethod
    def atualizar(con: Con, participante_id: int, nome: str, setor: str, email: str, email_mudou: bool) -> None:
        # Mudou o e-mail: o envio anterior não vale mais para o novo endereço.
        con.execute(
            """UPDATE amigo_participante
                  SET nome = ?, setor = ?, email = ?,
                      email_enviado_em = CASE WHEN ? THEN NULL ELSE email_enviado_em END,
                      email_erro = CASE WHEN ? THEN '' ELSE email_erro END
                WHERE id = ?""",
            (nome, setor, email, int(email_mudou), int(email_mudou), participante_id),
        )

    @staticmethod
    def excluir(con: Con, participante_id: int) -> None:
        con.execute("DELETE FROM amigo_participante WHERE id = ?", (participante_id,))

    @staticmethod
    def ids_ordenados(con: Con, grupo_id: int) -> list[tuple[int, str]]:
        """(id, nome) em ordem de cadastro: base estável do sorteio e da verificação."""
        linhas = con.execute("SELECT id, nome FROM amigo_participante WHERE grupo_id = ? ORDER BY id", (grupo_id,)).fetchall()
        return [(r["id"], r["nome"]) for r in linhas]

    @staticmethod
    def gravar_pares(con: Con, pares: list[tuple[int, int]]) -> None:
        """pares = [(quem_tirou, quem_foi_tirado)]"""
        con.executemany("UPDATE amigo_participante SET tirou_id = ? WHERE id = ?", [(alvo, doador) for doador, alvo in pares])

    @staticmethod
    def pares(con: Con, grupo_id: int) -> dict[int, int | None]:
        linhas = con.execute("SELECT id, tirou_id FROM amigo_participante WHERE grupo_id = ?", (grupo_id,)).fetchall()
        return {r["id"]: r["tirou_id"] for r in linhas}

    @staticmethod
    def marcar_envio(con: Con, participante_id: int, erro: str | None) -> None:
        if erro is None:
            con.execute(
                "UPDATE amigo_participante SET email_enviado_em = ?, email_erro = '' WHERE id = ?", (agora(), participante_id)
            )
        else:
            con.execute("UPDATE amigo_participante SET email_erro = ? WHERE id = ?", (erro[:300], participante_id))
