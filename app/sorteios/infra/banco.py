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
    # v2 — amigo secreto
    """
    CREATE TABLE amigo_grupo (
        id                  INTEGER PRIMARY KEY,
        nome                TEXT NOT NULL,
        descricao           TEXT NOT NULL DEFAULT '',
        mensagem            TEXT NOT NULL DEFAULT '',
        evitar_troca_direta INTEGER NOT NULL DEFAULT 1,
        criado_em           TEXT NOT NULL,
        atualizado_em       TEXT NOT NULL,
        sorteado_em         TEXT,
        semente             TEXT,
        impressao           TEXT
    );
    CREATE UNIQUE INDEX ux_amigo_grupo_nome ON amigo_grupo (nome COLLATE NOCASE);

    CREATE TABLE amigo_participante (
        id               INTEGER PRIMARY KEY,
        grupo_id         INTEGER NOT NULL REFERENCES amigo_grupo (id) ON DELETE CASCADE,
        nome             TEXT NOT NULL,
        setor            TEXT NOT NULL DEFAULT '',
        email            TEXT NOT NULL DEFAULT '',
        tirou_id         INTEGER REFERENCES amigo_participante (id) ON DELETE SET NULL,
        email_enviado_em TEXT,
        email_erro       TEXT NOT NULL DEFAULT '',
        criado_em        TEXT NOT NULL
    );
    CREATE INDEX ix_amigo_participante_grupo ON amigo_participante (grupo_id);
    """,
    # v3 — cada pessoa ganha um código próprio, que nunca se repete, e é por ele que o "já sorteado" é marcado
    # (nunca pelo número, que pode passar para outra pessoa). Antes era pelo id, que o SQLite reaproveita depois
    # de uma exclusão: a pessoa nova herdava o prêmio de outra. O histórico não muda: ele guarda número e nome.
    """
    ALTER TABLE participante ADD COLUMN codigo TEXT NOT NULL DEFAULT '';
    UPDATE participante SET codigo = lower(hex(randomblob(16)));
    CREATE UNIQUE INDEX ux_participante_codigo ON participante (codigo);
    CREATE TRIGGER tg_participante_codigo AFTER INSERT ON participante WHEN NEW.codigo = '' BEGIN
        UPDATE participante SET codigo = lower(hex(randomblob(16))) WHERE id = NEW.id;
    END;

    ALTER TABLE ganhador ADD COLUMN participante_codigo TEXT NOT NULL DEFAULT '';
    -- só liga o que comprovadamente é a mesma pessoa: já existia na lista quando ganhou, ou tem o mesmo nome
    UPDATE ganhador SET participante_codigo = COALESCE((
           SELECT p.codigo FROM sorteio s JOIN participante p ON p.lista_id = s.lista_id
            WHERE s.id = ganhador.sorteio_id AND p.id = ganhador.participante_id
              AND (p.nome = ganhador.nome OR p.criado_em <= s.realizado_em)), '');
    CREATE INDEX ix_ganhador_codigo ON ganhador (participante_codigo);
    """,
    # v4 — prêmios podem ser cadastrados na lista (um por linha); cada ganhador guarda o prêmio que levou
    """
    ALTER TABLE lista ADD COLUMN premios TEXT NOT NULL DEFAULT '';
    ALTER TABLE ganhador ADD COLUMN premio TEXT NOT NULL DEFAULT '';
    """,
    # v5 — "sortear de novo": guarda quem saiu e a semente usada para escolher o substituto, na ordem em que aconteceu
    """
    CREATE TABLE anulado (
        sorteio_id INTEGER NOT NULL REFERENCES sorteio (id) ON DELETE CASCADE,
        seq        INTEGER NOT NULL,
        ordem      INTEGER NOT NULL,
        numero     INTEGER NOT NULL,
        nome       TEXT NOT NULL,
        detalhe    TEXT NOT NULL DEFAULT '',
        premio     TEXT NOT NULL DEFAULT '',
        semente    TEXT NOT NULL,
        anulado_em TEXT NOT NULL,
        PRIMARY KEY (sorteio_id, seq)
    );
    -- vale também para quem apaga o sorteio por fora, com as chaves estrangeiras desligadas
    CREATE TRIGGER tg_sorteio_apaga_anulados AFTER DELETE ON sorteio BEGIN
        DELETE FROM anulado WHERE sorteio_id = OLD.id;
    END;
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
