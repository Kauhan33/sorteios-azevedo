"""Acesso ao SQLite: conexão por operação, WAL e migrações versionadas.

O pywebview chama a API em threads diferentes; por isso cada operação abre
sua própria conexão (barato no SQLite) e as escritas passam por um lock.
"""
from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

MIGRACOES: list[str] = [
    # v1 — estrutura inicial
    """
    CREATE TABLE lista (
        id            INTEGER PRIMARY KEY,
        nome          TEXT NOT NULL,
        descricao     TEXT NOT NULL DEFAULT '',
        criada_em     TEXT NOT NULL,
        atualizada_em TEXT NOT NULL
    );
    CREATE UNIQUE INDEX ux_lista_nome ON lista (nome COLLATE NOCASE);

    CREATE TABLE participante (
        id        INTEGER PRIMARY KEY,
        lista_id  INTEGER NOT NULL REFERENCES lista (id) ON DELETE CASCADE,
        numero    INTEGER NOT NULL,
        nome      TEXT NOT NULL,
        detalhe   TEXT NOT NULL DEFAULT '',
        criado_em TEXT NOT NULL,
        UNIQUE (lista_id, numero)
    );

    CREATE TABLE sorteio (
        id              INTEGER PRIMARY KEY,
        lista_id        INTEGER REFERENCES lista (id) ON DELETE SET NULL,
        lista_nome      TEXT NOT NULL,
        titulo          TEXT NOT NULL DEFAULT '',
        tema            TEXT NOT NULL,
        quantidade      INTEGER NOT NULL,
        sem_repetir     INTEGER NOT NULL,
        semente         TEXT NOT NULL,
        impressao       TEXT NOT NULL,
        elegiveis_json  TEXT NOT NULL,
        total_elegiveis INTEGER NOT NULL,
        realizado_em    TEXT NOT NULL
    );
    CREATE INDEX ix_sorteio_lista ON sorteio (lista_id);

    CREATE TABLE ganhador (
        sorteio_id      INTEGER NOT NULL REFERENCES sorteio (id) ON DELETE CASCADE,
        ordem           INTEGER NOT NULL,
        participante_id INTEGER,
        numero          INTEGER NOT NULL,
        nome            TEXT NOT NULL,
        detalhe         TEXT NOT NULL DEFAULT '',
        PRIMARY KEY (sorteio_id, ordem)
    );
    CREATE INDEX ix_ganhador_participante ON ganhador (participante_id);

    CREATE TABLE ajuste (
        chave TEXT PRIMARY KEY,
        valor TEXT NOT NULL
    );
    """,
]


def agora() -> str:
    return datetime.now().isoformat(timespec="seconds")


class Banco:
    def __init__(self, caminho: Path | str) -> None:
        self.caminho = str(caminho)
        self._lock = threading.RLock()
        self._migrar()

    def _abrir(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.caminho, timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        return con

    @contextmanager
    def leitura(self) -> Iterator[sqlite3.Connection]:
        con = self._abrir()
        try:
            yield con
        finally:
            con.close()

    @contextmanager
    def transacao(self) -> Iterator[sqlite3.Connection]:
        """Escrita atômica: commit no fim, rollback em qualquer erro."""
        with self._lock:
            con = self._abrir()
            try:
                con.execute("BEGIN IMMEDIATE")
                yield con
                con.commit()
            except BaseException:
                con.rollback()
                raise
            finally:
                con.close()

    def _migrar(self) -> None:
        con = self._abrir()
        try:
            con.execute("PRAGMA journal_mode = WAL")
            versao = con.execute("PRAGMA user_version").fetchone()[0]
            for numero, script in enumerate(MIGRACOES[versao:], start=versao + 1):
                con.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {numero};\nCOMMIT;")
        finally:
            con.close()
