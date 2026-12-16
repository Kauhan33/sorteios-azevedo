"""Comprovante do resultado de um sorteio em PDF."""
from __future__ import annotations

from pathlib import Path

import pytest

from sorteios.dominio.modelos import LoteParticipantes, NovaLista, PedidoSorteio
from sorteios.infra.banco import Banco
from sorteios.servicos import pdf_lista, pdf_resultado as pdf
from sorteios.servicos.listas import ServicoListas
from sorteios.servicos.sorteios import ServicoSorteios

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture()
def feito(tmp_path):
    banco = Banco(tmp_path / "t.db")
    listas, sorteios = ServicoListas(banco), ServicoSorteios(banco)
    lista = listas.criar(NovaLista(nome="Fim de ano"))
    listas.adicionar_lote(LoteParticipantes(lista_id=lista.id, texto="1;Zeca\n2;Ana;TI\n3;Bia\n4;<b>x</b>"))
    s = sorteios.sortear(PedidoSorteio(lista_id=lista.id, titulo="Cesta de Natal", quantidade=2), "natal")
    return sorteios.elegiveis_de(s.id), sorteios


def test_comprovante_leva_o_resultado_e_os_dados_de_conferencia(feito):
    (sorteio, elegiveis), sorteios = feito
    pagina = pdf.montar_html(sorteio, elegiveis, sorteios.verificar(sorteio.id)["valido"], b"PNG")
    for trecho in ("Cesta de Natal", "Comprovante do resultado", "Fim de ano", "1º sorteado", "2º sorteado",
                   "<small>Concorrentes</small><b>4</b>", "✓ Conferido", sorteio.semente, sorteio.impressao,
                   pdf.data_hora(sorteio.realizado_em)):
        assert trecho in pagina, trecho
    for g in sorteio.ganhadores:
        assert f'<span class="n">{g.numero}</span>' in pagina
    assert "Quem concorreu" not in pagina and "<b>x</b>" not in pagina


def test_lista_de_concorrentes_e_opcional_e_alfabetica(feito):
    (sorteio, elegiveis), _ = feito
    pagina = pdf.montar_html(sorteio, elegiveis, True, None, incluir_concorrentes=True)
    tabela = pagina.split("Quem concorreu")[1].split("<tbody>")[1].split("</tbody>")[0]
    assert tabela.count("<tr>") == 4 and tabela.index("Ana") < tabela.index("Bia") < tabela.index("Zeca")
    assert "&lt;b&gt;x&lt;/b&gt;" in pagina


def test_resultado_que_nao_confere_e_avisado(feito):
    (sorteio, elegiveis), _ = feito
    pagina = pdf.montar_html(sorteio, elegiveis, False, None)
    assert "Procure o TI" in pagina and "✓ Conferido" not in pagina


@pytest.mark.skipif(not pdf_lista.achar_edge(), reason="Microsoft Edge não instalado")
def test_gera_o_pdf_com_o_edge(feito, tmp_path):
    (sorteio, elegiveis), _ = feito
    logo = (RAIZ / "app" / "ui" / "assets" / "logo-branca.png").read_bytes()
    destino = pdf_lista.html_para_pdf(pdf.montar_html(sorteio, elegiveis, True, logo, True), tmp_path / "r.pdf")
    assert destino.read_bytes()[:4] == b"%PDF"
