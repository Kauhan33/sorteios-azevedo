"""PDF da lista de participantes (números em ordem alfabética), com a marca da Azevedo."""
from __future__ import annotations

import base64
from pathlib import Path

import pytest
from pydantic import ValidationError

from sorteios.dominio.modelos import ErroNegocio, LoteParticipantes, NovaLista, PedidoPdfLista, PedidoSorteio
from sorteios.infra.banco import Banco
from sorteios.servicos import pdf_lista as pdf
from sorteios.servicos.listas import ServicoListas
from sorteios.servicos.sorteios import ServicoSorteios
from sorteios.servicos.temas import ServicoTemas

RAIZ = Path(__file__).resolve().parents[1]
NOMES = "7;Zuleica Souza;Fiscal\n3;álvaro Lima;TI\n12;Ana Paula;DP\n1;Érica Nunes;Contábil\n5;Bruno Reis;Fiscal"


@pytest.fixture()
def ambiente(tmp_path):
    banco = Banco(tmp_path / "t.db")
    listas = ServicoListas(banco)
    lst = listas.criar(NovaLista(nome="Confraternização"))
    listas.adicionar_lote(LoteParticipantes(lista_id=lst.id, texto=NOMES))
    return banco, listas, listas.obter(lst.id)


def _op(lista, **kw):
    return PedidoPdfLista(lista_id=lista.id, **{"titulo": "Sorteio de Natal", **kw})


def _ordem(pagina: str) -> list[str]:
    corpo = pagina.split("<tbody>")[1].split("</tbody>")[0]
    return [linha.split("<td>")[1].split("</td>")[0] for linha in corpo.split("<tr>")[1:]]


def test_nomes_em_ordem_alfabetica_ignorando_acento_e_maiuscula(ambiente):
    *_, lista = ambiente
    pagina = pdf.montar_html(lista, _op(lista), None)
    assert _ordem(pagina) == ["álvaro Lima", "Ana Paula", "Bruno Reis", "Érica Nunes", "Zuleica Souza"]
    assert '<td class="num">3</td><td>álvaro Lima</td>' in pagina  # cada nome com o seu número


def test_leva_todas_as_informacoes(ambiente):
    *_, lista = ambiente
    pagina = pdf.montar_html(lista, _op(lista, premios="Smart TV\n\n  Cesta de Natal  ", data="2026-12-18", horario="17:30",
                                        local="Auditório", recado="Cheguem cedo.\nTem café."), b"PNG", agora_txt="16/12/2026 às 10:00")
    for trecho in ("Sorteio de Natal", "O que será sorteado", "<li>Smart TV</li>", "<li>Cesta de Natal</li>",
                   "18/12/2026 (sexta-feira)", "17:30", "Auditório", "Cheguem cedo.<br>Tem café.", "Como funciona o sorteio",
                   "Gerado em 16/12/2026 às 10:00", "Setor / detalhe", base64.b64encode(b"PNG").decode(),
                   "<small>Participantes</small><b>5</b>", "<small>Prêmios</small><b>2</b>"):
        assert trecho in pagina, trecho


def test_campos_em_branco_nao_aparecem(ambiente):
    *_, lista = ambiente
    pagina = pdf.montar_html(lista, _op(lista, explicar=False, mostrar_detalhe=False), None)
    for ausente in ("O que será sorteado", "Data do sorteio", "Horário", "<small>Local", 'class="recado"',
                    "Como funciona", "Setor / detalhe", "Fiscal", "<img"):
        assert ausente not in pagina, ausente


def test_texto_do_usuario_nao_vira_codigo(ambiente):
    banco, listas, lista = ambiente
    listas.adicionar_lote(LoteParticipantes(lista_id=lista.id, texto="<script>alert(1)</script>"))
    pagina = pdf.montar_html(listas.obter(lista.id), _op(lista, titulo="<b>x</b>", premios="<img src=x>", local="a & b"), None)
    assert "<script>" not in pagina and "<img src=x>" not in pagina and "<b>x</b>" not in pagina
    assert "&lt;script&gt;" in pagina and "a &amp; b" in pagina


def test_deixar_de_fora_quem_ja_ganhou(ambiente):
    banco, listas, lista = ambiente
    s = ServicoSorteios(banco).sortear(PedidoSorteio(lista_id=lista.id, quantidade=2), "azevedo")
    atual = listas.obter(lista.id)
    ganhou = {g.nome for g in s.ganhadores}
    assert len(_ordem(pdf.montar_html(atual, _op(atual), None))) == 5
    restantes = _ordem(pdf.montar_html(atual, _op(atual, sem_ganhadores=True), None))
    assert len(restantes) == 3 and not ganhou & set(restantes)


def test_lista_sem_ninguem(tmp_path):
    listas = ServicoListas(Banco(tmp_path / "v.db"))
    lista = listas.obter(listas.criar(NovaLista(nome="Vazia")).id)
    with pytest.raises(ErroNegocio, match="Não há ninguém"):
        pdf.montar_html(lista, _op(lista), None)


@pytest.mark.parametrize("campo,valor", [("data", "18/12/2026"), ("data", "2026-02-30"), ("horario", "25:00"), ("titulo", "  ")])
def test_campos_invalidos(campo, valor):
    with pytest.raises(ValidationError):
        PedidoPdfLista(**{"lista_id": 1, "titulo": "x", campo: valor})


def test_lembra_o_que_foi_usado_sem_baguncar_os_ajustes(ambiente):
    banco, _, lista = ambiente
    temas = ServicoTemas(RAIZ / "temas", banco)
    antes = temas.ajustes()
    padrao = pdf.opcoes_salvas(banco, lista)
    assert padrao["titulo"] == "Confraternização" and padrao["mostrar_detalhe"] is True and padrao["premios"] == ""
    pdf.lembrar(banco, _op(lista, premios="Moto", data="2026-12-18", explicar=False))
    depois = pdf.opcoes_salvas(banco, lista)
    assert (depois["titulo"], depois["premios"], depois["data"], depois["explicar"]) == ("Sorteio de Natal", "Moto", "2026-12-18", False)
    assert temas.ajustes() == antes


@pytest.mark.skipif(not pdf.achar_edge(), reason="Microsoft Edge não instalado")
def test_gera_pdf_de_verdade_com_o_edge(ambiente, tmp_path):
    *_, lista = ambiente
    logo = (RAIZ / "app" / "ui" / "assets" / "logo-branca.png").read_bytes()
    destino = pdf.html_para_pdf(pdf.montar_html(lista, _op(lista, premios="Smart TV"), logo), tmp_path / "Números - ç.pdf")
    dados = destino.read_bytes()
    assert dados[:4] == b"%PDF" and len(dados) > 10_000


def test_sem_edge_explica(tmp_path, monkeypatch):
    monkeypatch.setattr(pdf, "achar_edge", lambda: None)
    with pytest.raises(ErroNegocio, match="Microsoft Edge"):
        pdf.html_para_pdf("<p>x</p>", tmp_path / "x.pdf")
