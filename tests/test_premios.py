"""Prêmios cadastrados na lista e entregues nos sorteios."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from openpyxl import load_workbook
from pydantic import ValidationError

from sorteios.dominio.modelos import ErroNegocio, LoteParticipantes, NovaLista, PedidoSorteio, PremiosLista
from sorteios.infra import banco as infra_banco
from sorteios.infra.banco import Banco
from sorteios.servicos import pdf_lista, pdf_resultado, planilhas, transferencia
from sorteios.servicos.listas import ServicoListas
from sorteios.servicos.sorteios import ServicoSorteios


@pytest.fixture()
def cenario(tmp_path):
    banco = Banco(tmp_path / "t.db")
    listas, sorteios = ServicoListas(banco), ServicoSorteios(banco)
    lista = listas.criar(NovaLista(nome="Fim de ano"))
    listas.adicionar_lote(LoteParticipantes(lista_id=lista.id, texto="Ana\nBia\nCaio\nDuda\nEnzo"))
    return banco, listas, sorteios, lista.id


def definir(listas, lista_id, texto):
    return listas.definir_premios(PremiosLista(lista_id=lista_id, premios=texto))


def test_guarda_um_por_linha_sem_linhas_vazias(cenario):
    _, listas, _, lid = cenario
    lista = definir(listas, lid, "  Smart TV  \n\n Cesta \n")
    assert lista.premios == "Smart TV\nCesta"
    assert [p["premio"] for p in lista.premios_situacao] == ["Smart TV", "Cesta"]
    assert listas.listar()[0].premios == "Smart TV\nCesta"
    assert definir(listas, lid, "   ").premios_situacao == []
    with pytest.raises(ValidationError):
        PremiosLista(lista_id=lid, premios="x" * 121)


def test_cada_ganhador_leva_um_premio_na_ordem(cenario):
    _, listas, sorteios, lid = cenario
    s = sorteios.sortear(PedidoSorteio(lista_id=lid, quantidade=1, premios=["TV", "Cesta", "Vale"]), "azevedo")
    assert s.quantidade == 3 and s.titulo == ""
    assert [g.premio for g in s.ganhadores] == ["TV", "Cesta", "Vale"]
    assert [g.premio for g in sorteios.historico()[0].ganhadores] == ["TV", "Cesta", "Vale"]
    assert sorteios.verificar(s.id)["valido"]


def test_um_premio_so_vira_o_titulo_e_sem_premios_fica_como_antes(cenario):
    _, _, sorteios, lid = cenario
    assert sorteios.sortear(PedidoSorteio(lista_id=lid, premios=["TV"]), "azevedo").titulo == "TV"
    s = sorteios.sortear(PedidoSorteio(lista_id=lid, titulo="Brinde", quantidade=2), "azevedo")
    assert s.titulo == "Brinde" and [g.premio for g in s.ganhadores] == ["", ""]


def test_mais_premios_que_pessoas_nao_sorteia(cenario):
    _, _, sorteios, lid = cenario
    with pytest.raises(ErroNegocio, match="não dá para sortear 6"):
        sorteios.sortear(PedidoSorteio(lista_id=lid, premios=[f"P{i}" for i in range(6)]), "azevedo")


def test_a_lista_mostra_o_que_ja_saiu_mesmo_com_premios_repetidos(cenario):
    _, listas, sorteios, lid = cenario
    definir(listas, lid, "Brinde\nBrinde\nTV")
    s = sorteios.sortear(PedidoSorteio(lista_id=lid, premios=["Brinde"]), "azevedo")
    situacao = listas.obter(lid).premios_situacao
    assert [p["ganhador"] for p in situacao] == [s.ganhadores[0].nome, None, None]


def test_premios_vao_junto_na_copia_no_arquivo_e_nos_relatorios(cenario, tmp_path):
    banco, listas, sorteios, lid = cenario
    definir(listas, lid, "TV\nCesta")
    s = sorteios.sortear(PedidoSorteio(lista_id=lid, premios=["TV", "Cesta"]), "azevedo")
    assert listas.duplicar(lid).premios == "TV\nCesta"

    servico = transferencia.ServicoTransferencia(banco)
    arquivo = transferencia.gravar(tmp_path / "l.slista", servico.exportar_lista(lid))
    outro = Banco(tmp_path / "outro.db")
    novo = transferencia.ServicoTransferencia(outro).importar_lista(arquivo)
    assert ServicoListas(outro).obter(novo["id"]).premios == "TV\nCesta"
    assert [g.premio for g in ServicoSorteios(outro).historico()[0].ganhadores] == ["TV", "Cesta"]

    planilha = planilhas.exportar_historico(sorteios.historico(), tmp_path / "h.xlsx")
    celulas = [c.value for linha in load_workbook(planilha).active.iter_rows() for c in linha]
    assert "TV" in celulas and "Cesta" in celulas
    _, elegiveis = sorteios.elegiveis_de(s.id)
    assert "<strong>Cesta</strong>" in pdf_resultado.montar_html(sorteios.historico()[0], elegiveis, True, None)
    # o PDF dos números usa o que está cadastrado na lista
    assert pdf_lista.opcoes_salvas(banco, listas.obter(lid))["premios"] == "TV\nCesta"


def test_banco_da_versao_anterior_ganha_as_colunas_sem_perder_nada(tmp_path):
    caminho = tmp_path / "antigo.db"
    con = sqlite3.connect(caminho)
    for n, script in enumerate(infra_banco.MIGRACOES[:3], start=1):
        con.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {n};\nCOMMIT;")
    con.execute("INSERT INTO lista (nome, descricao, criada_em, atualizada_em) VALUES ('Velha', '', 'x', 'x')")
    con.commit()
    con.close()
    lista = ServicoListas(Banco(caminho)).listar()[0]
    assert lista.nome == "Velha" and lista.premios == ""
