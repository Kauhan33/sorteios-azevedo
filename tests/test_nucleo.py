import sys
from collections import Counter
from datetime import date
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

from sorteios.dominio.modelos import (  # noqa: E402
    AjustesTema, EdicaoParticipante, ErroNegocio, LoteParticipantes, NovaLista,
    NovoParticipante, PedidoSorteio, Renumeracao,
)
from sorteios.infra.banco import Banco  # noqa: E402
from sorteios.ponte.api import Api  # noqa: E402
from sorteios.servicos import motor, planilhas  # noqa: E402
from sorteios.servicos.listas import ServicoListas, interpretar_texto  # noqa: E402
from sorteios.servicos.sorteios import ServicoSorteios  # noqa: E402
from sorteios.servicos.temas import ServicoTemas  # noqa: E402


@pytest.fixture
def servicos(tmp_path):
    banco = Banco(tmp_path / "t.db")
    return ServicoListas(banco), ServicoSorteios(banco), ServicoTemas(RAIZ / "temas", banco)


def _lista(listas, n=10, nome="Natal"):
    lst = listas.criar(NovaLista(nome=nome))
    listas.adicionar_lote(LoteParticipantes(lista_id=lst.id, texto="\n".join(f"Pessoa {i}; Setor {i % 3}" for i in range(1, n + 1))))
    return lst


# ------------------------------------------------------------------ motor
def test_motor_deterministico_e_sem_repeticao():
    itens = list(range(100))
    s = motor.nova_semente()
    a = motor.escolher(itens, s, 10)
    assert a == motor.escolher(itens, s, 10)
    assert len(set(a)) == 10


def test_motor_uniforme():
    cont = Counter(motor.escolher(list(range(5)), motor.nova_semente(), 1)[0] for _ in range(5000))
    assert all(800 < v < 1200 for v in cont.values()), cont


def test_motor_limites():
    with pytest.raises(ValueError):
        motor.escolher([1, 2], motor.nova_semente(), 3)


# ------------------------------------------------------------------ listas
def test_interpretar_texto():
    r = interpretar_texto("Maria\n12 - João; Fiscal\n7;Ana;DP\n\n  \n3M Ltda")
    assert [(e.numero, e.nome, e.detalhe) for e in r] == [
        (None, "Maria", ""), (12, "João", "Fiscal"), (7, "Ana", "DP"), (None, "3M Ltda", "")]


def test_lote_numera_e_relata(servicos):
    listas, _, _ = servicos
    lst = listas.criar(NovaLista(nome="Teste"))
    rel = listas.adicionar_lote(LoteParticipantes(lista_id=lst.id, texto="2 Ana\nBia\nCaio\n2 Duda\nBia"))
    assert rel.adicionados == 4 and len(rel.ignorados) == 1 and rel.nomes_repetidos == ["Bia"]
    pessoas = listas.obter(lst.id).participantes
    # o número informado fica; os outros são os livres seguintes, em ordem misturada
    assert next(p for p in pessoas if p.nome == "Ana").numero == 2
    assert sorted(p.numero for p in pessoas) == [2, 3, 4, 5]


def test_nome_de_lista_unico(servicos):
    listas, _, _ = servicos
    listas.criar(NovaLista(nome="Dezembro"))
    with pytest.raises(ErroNegocio):
        listas.criar(NovaLista(nome="dezembro"))


def test_numero_duplicado_bloqueado(servicos):
    listas, _, _ = servicos
    lst = _lista(listas, 3)
    with pytest.raises(ErroNegocio):
        listas.adicionar(NovoParticipante(lista_id=lst.id, nome="X", numero=2))
    p = listas.obter(lst.id).participantes[0]
    with pytest.raises(ErroNegocio):
        listas.editar_participante(EdicaoParticipante(id=p.id, nome=p.nome, numero=3))


def test_renumerar(servicos):
    listas, _, _ = servicos
    lst = listas.criar(NovaLista(nome="R"))
    listas.adicionar_lote(LoteParticipantes(lista_id=lst.id, texto="50 Zeca\n9 Ana\n20 Bia"))
    r = listas.renumerar(Renumeracao(lista_id=lst.id, ordem="alfabetica"))
    assert [(p.numero, p.nome) for p in r.participantes] == [(1, "Ana"), (2, "Bia"), (3, "Zeca")]


# ---------------------------------------------------------------- sorteios
def test_sorteio_sem_repetir_e_verificacao(servicos):
    listas, sorteios, _ = servicos
    lst = _lista(listas, 5)
    vistos = set()
    for _ in range(5):
        s = sorteios.sortear(PedidoSorteio(lista_id=lst.id, titulo="Cesta"), tema="azevedo")
        vistos.add(s.ganhadores[0].numero)
        assert sorteios.verificar(s.id)["valido"]
    assert vistos == {1, 2, 3, 4, 5}
    with pytest.raises(ErroNegocio):
        sorteios.sortear(PedidoSorteio(lista_id=lst.id), tema="azevedo")
    # Com repetição liberada, volta a sortear
    assert sorteios.sortear(PedidoSorteio(lista_id=lst.id, sem_repetir=False), tema="azevedo").ganhadores


def test_sorteio_varios_ganhadores(servicos):
    listas, sorteios, _ = servicos
    lst = _lista(listas, 30)
    s = sorteios.sortear(PedidoSorteio(lista_id=lst.id, quantidade=5), tema="azevedo")
    assert [g.ordem for g in s.ganhadores] == [1, 2, 3, 4, 5]
    assert len({g.numero for g in s.ganhadores}) == 5
    assert listas.obter(lst.id).ganhadores == 5
    with pytest.raises(ErroNegocio):
        sorteios.sortear(PedidoSorteio(lista_id=lst.id, quantidade=26), tema="azevedo")


def test_historico_sobrevive_exclusao_da_lista(servicos):
    listas, sorteios, _ = servicos
    lst = _lista(listas, 3)
    s = sorteios.sortear(PedidoSorteio(lista_id=lst.id), tema="azevedo")
    listas.excluir(lst.id)
    h = sorteios.historico()
    assert h[0].id == s.id and h[0].lista_nome == "Natal" and h[0].lista_id is None
    assert sorteios.verificar(s.id)["valido"]


# ------------------------------------------------------------- planilhas
def test_planilha_ida_e_volta(servicos, tmp_path):
    listas, sorteios, _ = servicos
    lst = _lista(listas, 4)
    sorteios.sortear(PedidoSorteio(lista_id=lst.id), tema="azevedo")
    arq = planilhas.exportar_lista(listas.obter(lst.id), tmp_path / "l.xlsx")
    planilhas.exportar_historico(sorteios.historico(), tmp_path / "h.xlsx")
    # Arquivo exportado tem título nas 1ª linhas; um CSV simples com cabeçalho:
    csv = tmp_path / "p.csv"
    csv.write_text("Nº;Nome;Setor\n10;Ana;Fiscal\n11;Bia;DP\n;Caio;\n", encoding="cp1252")
    entradas = planilhas.ler_participantes(csv)
    assert [(e.numero, e.nome, e.detalhe) for e in entradas] == [(10, "Ana", "Fiscal"), (11, "Bia", "DP"), (None, "Caio", "")]
    assert arq.exists()


# ------------------------------------------------------------------ temas
def test_temas(servicos):
    _, _, temas = servicos
    assert {"azevedo", "natal"} <= {t["id"] for t in temas.listar()}
    # sem nada salvo: Natal só em dezembro
    assert temas.id_vigente(date(2026, 12, 20)) == "natal" and temas.id_vigente(date(2027, 1, 5)) == "azevedo"
    assert temas.carregar("azevedo")["cores"]["primaria"] == "#7A1232"
    assert temas.carregar("natal")["palco"]["particulas"]["tipo"] == "neve"
    with pytest.raises(ErroNegocio):
        temas.carregar("../dados")
    temas.salvar_ajustes(AjustesTema(tema_ativo="azevedo", temas_por_mes={"12": "inexistente"}, contagem_segundos=7))
    assert temas.ajustes()["contagem_segundos"] == 7 and temas.ajustes()["temas_por_mes"] == {}
    assert temas.id_vigente(date(2026, 12, 20)) == "azevedo"  # quem tirou o Natal do calendário continua sem


# --------------------------------------------------------------------- api
def test_api_envelope(servicos, tmp_path):
    listas, sorteios, temas = servicos
    api = Api(None, listas, sorteios, temas)
    assert api.lista_criar({"nome": ""}) == {"ok": False, "erro": "Nome: preencha este campo."}
    r = api.lista_criar({"nome": "  Festa  "})
    assert r["ok"] and r["dados"]["nome"] == "Festa"
    assert api.lista(99999)["ok"] is False
    assert api.iniciar()["ok"]
