"""Sortear de novo: troca só um ganhador, mantendo os outros e a possibilidade de conferir."""
from __future__ import annotations

import pytest
from openpyxl import load_workbook

from sorteios.dominio.modelos import ErroNegocio, LoteParticipantes, NovaLista, PedidoRefazer, PedidoSorteio
from sorteios.infra.banco import Banco
from sorteios.servicos import pdf_resultado, planilhas, transferencia
from sorteios.servicos.listas import ServicoListas
from sorteios.servicos.sorteios import ServicoSorteios


@pytest.fixture()
def cenario(tmp_path):
    banco = Banco(tmp_path / "t.db")
    listas, sorteios = ServicoListas(banco), ServicoSorteios(banco)
    lista = listas.criar(NovaLista(nome="Fim de ano"))
    listas.adicionar_lote(LoteParticipantes(lista_id=lista.id, texto="Ana\nBia\nCaio\nDuda\nEnzo\nFabi"))
    return banco, listas, sorteios, lista.id


def refazer(sorteios, s, ordem):
    atual = s.ganhadores[ordem - 1]
    return sorteios.refazer(PedidoRefazer(sorteio_id=s.id, ordem=ordem, numero=atual.numero))


def numeros(s):
    return [g.numero for g in s.ganhadores]


def test_troca_so_aquela_rodada_e_mantem_o_premio(cenario):
    _, listas, sorteios, lid = cenario
    s = sorteios.sortear(PedidoSorteio(lista_id=lid, premios=["TV", "Cesta", "Vale"]), "azevedo")
    novo = refazer(sorteios, s, 2)
    assert numeros(novo)[0] == numeros(s)[0] and numeros(novo)[2] == numeros(s)[2]
    assert numeros(novo)[1] not in numeros(s)
    assert [g.premio for g in novo.ganhadores] == ["TV", "Cesta", "Vale"]
    assert [(a.ordem, a.numero, a.premio) for a in novo.anulados] == [(2, numeros(s)[1], "Cesta")]
    assert sorteios.verificar(s.id)["valido"]
    # quem não levou volta a concorrer nos próximos; quem entrou no lugar passa a contar como ganhador
    ganhou = {p.numero for p in listas.obter(lid).participantes if p.ja_ganhou}
    assert ganhou == set(numeros(novo))


def test_varias_vezes_ninguem_repete_ate_acabar_a_lista(cenario):
    _, _, sorteios, lid = cenario
    s = sorteios.sortear(PedidoSorteio(lista_id=lid, quantidade=2), "azevedo")
    saidas = set()
    for ordem in (1, 2, 1, 1):
        saidas.add(s.ganhadores[ordem - 1].numero)
        s = refazer(sorteios, s, ordem)
        assert not saidas & set(numeros(s))
        assert sorteios.verificar(s.id)["valido"]
    assert len(s.anulados) == 4
    with pytest.raises(ErroNegocio, match="Não sobrou ninguém"):
        refazer(sorteios, s, 1)
    assert len(sorteios.historico()[0].anulados) == 4


def test_pedido_repetido_ou_antigo_nao_troca_de_novo(cenario):
    _, _, sorteios, lid = cenario
    s = sorteios.sortear(PedidoSorteio(lista_id=lid), "azevedo")
    refazer(sorteios, s, 1)
    with pytest.raises(ErroNegocio, match="já mudou"):
        refazer(sorteios, s, 1)
    assert len(sorteios.historico()[0].anulados) == 1


@pytest.mark.parametrize("sql", [
    "UPDATE ganhador SET nome = 'Outra pessoa'",
    "UPDATE anulado SET nome = 'Outra pessoa'",
    "DELETE FROM anulado",
])
def test_mexer_no_registro_aparece_na_verificacao(cenario, sql):
    banco, _, sorteios, lid = cenario
    s = sorteios.sortear(PedidoSorteio(lista_id=lid), "azevedo")
    refazer(sorteios, s, 1)
    with banco.transacao() as con:
        con.execute(sql)
    assert not sorteios.verificar(s.id)["valido"]


def test_vai_junto_na_copia_no_arquivo_e_nos_relatorios(cenario, tmp_path):
    banco, _, sorteios, lid = cenario
    s = sorteios.sortear(PedidoSorteio(lista_id=lid, quantidade=2), "azevedo")
    novo = refazer(sorteios, s, 1)
    saiu = novo.anulados[0]

    arquivo = transferencia.gravar(tmp_path / "l.slista", transferencia.ServicoTransferencia(banco).exportar_lista(lid))
    outro = Banco(tmp_path / "outro.db")
    transferencia.ServicoTransferencia(outro).importar_lista(arquivo)
    copiado = ServicoSorteios(outro).historico()[0]
    assert copiado.anulados == novo.anulados
    assert ServicoSorteios(outro).verificar(copiado.id)["valido"]

    planilha = planilhas.exportar_historico(sorteios.historico(), tmp_path / "h.xlsx")
    celulas = [c.value for linha in load_workbook(planilha).active.iter_rows() for c in linha]
    assert f"{saiu.nome} (nº {saiu.numero})" in celulas

    # o comprovante vai para os participantes: diz que houve novo sorteio, sem expor o nome de quem saiu
    _, elegiveis = sorteios.elegiveis_de(s.id)
    html = pdf_resultado.montar_html(sorteios.historico()[0], elegiveis, False, None)
    assert "Houve novo sorteio" in html and saiu.semente in html and saiu.nome not in html


def test_apagar_o_sorteio_apaga_o_registro_da_troca_mesmo_por_fora_do_app(cenario):
    banco, _, sorteios, lid = cenario
    s = sorteios.sortear(PedidoSorteio(lista_id=lid), "azevedo")
    refazer(sorteios, s, 1)
    with banco.transacao() as con:
        con.execute("DELETE FROM sorteio")
        assert con.execute("SELECT COUNT(*) FROM anulado").fetchone()[0] == 0
