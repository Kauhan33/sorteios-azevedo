"""O "já sorteado" é da pessoa (código próprio): não passa para quem ficar com o mesmo número ou id."""
from __future__ import annotations

import sqlite3

from sorteios.dominio.modelos import LoteParticipantes, NovaLista, PedidoSorteio, Renumeracao
from sorteios.infra import banco as modulo_banco
from sorteios.infra.banco import Banco
from sorteios.servicos.listas import ServicoListas
from sorteios.servicos.sorteios import ServicoSorteios


def _criar(listas, nome, texto):
    lista = listas.criar(NovaLista(nome=nome))
    listas.adicionar_lote(LoteParticipantes(lista_id=lista.id, texto=texto))
    return listas.obter(lista.id)


def _sortear(banco, lista, quantidade):
    return ServicoSorteios(banco).sortear(PedidoSorteio(lista_id=lista.id, quantidade=quantidade), "azevedo")


def test_lista_nova_depois_de_excluir_outra_nao_vem_sorteada(tmp_path):
    banco = Banco(tmp_path / "t.db")
    listas = ServicoListas(banco)
    antiga = _criar(listas, "Antiga", "Ana\nBia\nCaio")
    sorteio = _sortear(banco, antiga, 3)
    listas.excluir(antiga.id)

    nova = _criar(listas, "Nova", "Davi\nEva\nFabio")
    assert {p.id for p in nova.participantes} == {p.id for p in antiga.participantes}  # os ids voltaram
    assert nova.ganhadores == 0 and not any(p.ja_ganhou for p in nova.participantes)
    assert len(_sortear(banco, nova, 3).ganhadores) == 3  # ninguém fica de fora
    assert ServicoSorteios(banco).verificar(sorteio.id)["valido"]  # o histórico continua conferindo


def test_pessoa_nova_na_mesma_lista_nao_herda_o_premio(tmp_path):
    banco = Banco(tmp_path / "t.db")
    listas = ServicoListas(banco)
    lista = _criar(listas, "L", "Ana\nBia")
    _sortear(banco, lista, 2)
    ultimo = max(lista.participantes, key=lambda p: p.id)  # o SQLite devolve o maior id a quem entrar depois
    listas.remover_participante(ultimo.id)
    listas.adicionar_lote(LoteParticipantes(lista_id=lista.id, texto="Carla"))

    atual = listas.obter(lista.id)
    carla = next(p for p in atual.participantes if p.nome == "Carla")
    assert carla.id == ultimo.id
    assert not carla.ja_ganhou and atual.ganhadores == 1


def test_banco_que_ja_tem_o_problema_e_consertado_ao_abrir(tmp_path):
    caminho = tmp_path / "velho.db"
    con = sqlite3.connect(caminho)
    for numero, script in enumerate(modulo_banco.MIGRACOES[:2], start=1):
        con.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {numero};\nCOMMIT;")
    con.executescript("""
        INSERT INTO lista VALUES (1, 'teste', '', '2026-12-16T10:00:00', '2026-12-16T10:00:00');
        INSERT INTO participante VALUES (1, 1, 1, 'Recepção', '', '2026-12-16T10:00:00');
        INSERT INTO participante VALUES (2, 1, 2, 'Fulano corrigido', '', '2026-11-01T10:00:00');
        INSERT INTO participante VALUES (3, 1, 7, 'Beltrana', '', '2026-12-16T10:00:00');
        -- 1: sorteio de uma lista já excluída; 2: sorteio desta lista, com o nome ajustado depois;
        -- 3: desta lista, vinda de outro computador (criada depois do sorteio, mesmo nome).
        INSERT INTO sorteio VALUES (1, NULL, 'x', '', 'azevedo', 1, 1, 's', 'i', '[]', 1, '2026-12-02T09:00:00');
        INSERT INTO sorteio VALUES (2, 1, 'teste', '', 'azevedo', 2, 1, 's', 'i', '[]', 2, '2026-12-02T09:00:00');
        INSERT INTO ganhador VALUES (1, 1, 1, 1, 'Ganhador antigo', '');
        INSERT INTO ganhador VALUES (2, 1, 2, 2, 'Fulano', '');
        INSERT INTO ganhador VALUES (2, 2, 3, 3, 'Beltrana', '');
    """)
    con.commit()
    con.close()

    banco = Banco(caminho)
    historico = sorted(ServicoSorteios(banco).historico(), key=lambda s: s.id)
    ligados = [(g.nome, g.participante_id) for s in historico for g in s.ganhadores]
    assert ligados == [("Ganhador antigo", None), ("Fulano", 2), ("Beltrana", 3)]
    assert [p.ja_ganhou for p in ServicoListas(banco).obter(1).participantes] == [False, True, True]


def test_o_premio_acompanha_a_pessoa_e_nao_o_numero(tmp_path):
    banco = Banco(tmp_path / "n.db")
    listas = ServicoListas(banco)
    lista = _criar(listas, "L", "Ana\nBia\nCaio\nDavi\nEva")
    ganhador = _sortear(banco, lista, 1).ganhadores[0]
    for ordem in ("aleatoria", "alfabetica", "aleatoria", "aleatoria"):
        listas.renumerar(Renumeracao(lista_id=lista.id, ordem=ordem))
        atual = listas.obter(lista.id)
        assert [p.nome for p in atual.participantes if p.ja_ganhou] == [ganhador.nome]
    assert [l.ganhadores for l in listas.listar()] == [1]

    # outra pessoa assume o número de quem ganhou e saiu da lista
    atual = listas.obter(lista.id)
    quem = next(p for p in atual.participantes if p.ja_ganhou)
    listas.remover_participante(quem.id)
    listas.adicionar_lote(LoteParticipantes(lista_id=lista.id, texto=f"{quem.numero};Fabio"))
    fim = listas.obter(lista.id)
    assert next(p for p in fim.participantes if p.numero == quem.numero).nome == "Fabio"
    assert not any(p.ja_ganhou for p in fim.participantes) and fim.ganhadores == 0


def test_cada_pessoa_tem_um_codigo_que_nunca_se_repete(tmp_path):
    banco = Banco(tmp_path / "c.db")
    listas = ServicoListas(banco)
    codigos = set()
    for rodada in range(3):
        lista = _criar(listas, f"L{rodada}", "Ana\nBia")
        with banco.leitura() as con:
            novos = [r[0] for r in con.execute("SELECT codigo FROM participante")]
        assert len(novos) == 2 and all(len(c) == 32 for c in novos) and not codigos & set(novos)
        codigos.update(novos)
        listas.excluir(lista.id)
