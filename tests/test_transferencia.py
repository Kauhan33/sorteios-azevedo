"""Levar uma lista / um grupo de amigo secreto de um computador para outro (arquivo exportado e importado)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from sorteios.dominio.modelos import ErroNegocio, LoteAmigos, LoteParticipantes, NovaLista, NovoGrupoAmigo, PedidoSorteio
from sorteios.infra.banco import Banco
from sorteios.servicos import transferencia as tr
from sorteios.servicos.amigo import ServicoAmigo
from sorteios.servicos.listas import ServicoListas
from sorteios.servicos.sorteios import ServicoSorteios
from sorteios.servicos.transferencia import ServicoTransferencia


class Maquina:
    """Um 'computador': banco próprio com todos os serviços."""

    def __init__(self, pasta: Path) -> None:
        pasta.mkdir(parents=True, exist_ok=True)
        self.banco = Banco(pasta / "sorteios.db")
        self.listas = ServicoListas(self.banco)
        self.sorteios = ServicoSorteios(self.banco)
        self.amigo = ServicoAmigo(self.banco)
        self.tr = ServicoTransferencia(self.banco)


@pytest.fixture()
def a(tmp_path):
    return Maquina(tmp_path / "a")


@pytest.fixture()
def b(tmp_path):
    return Maquina(tmp_path / "b")


def _lista_com_sorteios(m: Maquina, n: int = 12):
    lst = m.listas.criar(NovaLista(nome="Natal", descricao="Equipe toda"))
    m.listas.adicionar_lote(LoteParticipantes(lista_id=lst.id, texto="\n".join(f"Pessoa {i}; Setor {i % 3}" for i in range(1, n + 1))))
    s1 = m.sorteios.sortear(PedidoSorteio(lista_id=lst.id, titulo="Vale-presente", quantidade=2, sem_repetir=True), "azevedo")
    s2 = m.sorteios.sortear(PedidoSorteio(lista_id=lst.id, titulo="Kit café", quantidade=1, sem_repetir=True), "azevedo")
    return lst, [s1, s2]


def _arquivo(tmp_path: Path, pacote: dict, nome: str = "x.slista") -> Path:
    return tr.gravar(tmp_path / nome, pacote)


# --------------------------------------------------------------------- listas
def test_lista_vai_com_participantes_e_historico_e_o_sorteio_continua_verificavel(a, b, tmp_path):
    lst, sorteios = _lista_com_sorteios(a)
    arq = _arquivo(tmp_path, a.tr.exportar_lista(lst.id))
    r = b.tr.importar_lista(arq)

    assert r["nome"] == "Natal" and not r["renomeada"] and r["participantes"] == 12 and r["sorteios"] == 2
    nova = b.listas.obter(r["id"])
    assert [(p.numero, p.nome, p.detalhe) for p in nova.participantes] == [(p.numero, p.nome, p.detalhe) for p in a.listas.obter(lst.id).participantes]
    assert nova.descricao == "Equipe toda"
    hist = b.sorteios.historico()
    assert sorted(s.titulo for s in hist) == ["Kit café", "Vale-presente"]
    for s in hist:
        v = b.sorteios.verificar(s.id)
        assert v["valido"], v  # semente + lista gravadas continuam provando o resultado
    # mesmos ganhadores nas duas máquinas
    nomes_a = {s.titulo: [g.nome for g in s.ganhadores] for s in a.sorteios.historico()}
    nomes_b = {s.titulo: [g.nome for g in s.ganhadores] for s in hist}
    assert nomes_a == nomes_b


def test_ganhadores_importados_apontam_para_os_participantes_novos(a, b, tmp_path):
    """Sem repetir: quem já ganhou na máquina antiga continua fora do próximo sorteio na nova."""
    lst, _ = _lista_com_sorteios(a, n=6)
    r = b.tr.importar_lista(_arquivo(tmp_path, a.tr.exportar_lista(lst.id)))
    ja_ganharam = {g.nome for s in b.sorteios.historico() for g in s.ganhadores}
    assert len(ja_ganharam) == 3
    for _ in range(3):  # sobram exatamente 3 pessoas elegíveis
        novo = b.sorteios.sortear(PedidoSorteio(lista_id=r["id"], quantidade=1, sem_repetir=True), "azevedo")
        assert novo.ganhadores[0].nome not in ja_ganharam
        ja_ganharam.add(novo.ganhadores[0].nome)
    with pytest.raises(ErroNegocio):
        b.sorteios.sortear(PedidoSorteio(lista_id=r["id"], quantidade=1, sem_repetir=True), "azevedo")


def test_lista_sem_historico(a, b, tmp_path):
    lst, _ = _lista_com_sorteios(a)
    r = b.tr.importar_lista(_arquivo(tmp_path, a.tr.exportar_lista(lst.id, incluir_sorteios=False)))
    assert r["sorteios"] == 0 and b.sorteios.historico() == []
    assert len(b.listas.obter(r["id"]).participantes) == 12


def test_nome_repetido_ganha_sufixo_e_nada_e_sobrescrito(a, tmp_path):
    lst, _ = _lista_com_sorteios(a, n=5)
    arq = _arquivo(tmp_path, a.tr.exportar_lista(lst.id))
    r1 = a.tr.importar_lista(arq)
    r2 = a.tr.importar_lista(arq)
    assert (r1["nome"], r1["renomeada"]) == ("Natal (importada)", True)
    assert r2["nome"] == "Natal (importada 2)"
    assert len(a.listas.listar()) == 3
    assert len(a.listas.obter(lst.id).participantes) == 5  # original intacto


def test_exportar_nao_altera_nada(a):
    lst, _ = _lista_com_sorteios(a, n=5)
    antes = (len(a.listas.listar()), len(a.sorteios.historico()))
    a.tr.exportar_lista(lst.id)
    assert (len(a.listas.listar()), len(a.sorteios.historico())) == antes


def test_importacao_com_erro_no_meio_nao_deixa_lista_pela_metade(a, b, tmp_path):
    lst, _ = _lista_com_sorteios(a, n=5)
    pacote = a.tr.exportar_lista(lst.id)
    pacote["dados"]["sorteios"][0]["ganhadores"][0]["ordem"] = 99
    pacote["dados"]["sorteios"][1]["ganhadores"].append(dict(pacote["dados"]["sorteios"][1]["ganhadores"][0]))  # PK duplicada
    pacote["sha256"] = tr._soma(pacote["dados"])
    with pytest.raises(Exception):
        b.tr.importar_lista(_arquivo(tmp_path, pacote))
    assert b.listas.listar() == [] and b.sorteios.historico() == []


# ----------------------------------------------------------- validação do arquivo
def test_arquivo_alterado_e_recusado(a, b, tmp_path):
    lst, _ = _lista_com_sorteios(a, n=5)
    pacote = a.tr.exportar_lista(lst.id)
    pacote["dados"]["participantes"][0]["nome"] = "Outra Pessoa"  # mexeu sem refazer a soma
    with pytest.raises(ErroNegocio, match="corrompido ou foi alterado"):
        b.tr.importar_lista(_arquivo(tmp_path, pacote))


@pytest.mark.parametrize("conteudo,trecho", [
    ("isto não é json", "Não consegui ler"),
    ('{"a": 1}', "não é uma exportação"),
    ('[1, 2]', "não é uma exportação"),
    ("", "Não consegui ler"),
])
def test_arquivos_que_nao_sao_exportacao(b, tmp_path, conteudo, trecho):
    p = tmp_path / "lixo.slista"
    p.write_text(conteudo, encoding="utf-8")
    with pytest.raises(ErroNegocio, match=trecho):
        b.tr.importar_lista(p)


def test_arquivo_binario_e_recusado(b, tmp_path):
    p = tmp_path / "bin.slista"
    p.write_bytes(bytes(range(256)) * 10)
    with pytest.raises(ErroNegocio):
        b.tr.importar_lista(p)


def test_tipo_errado_explica_o_que_e(a, b, tmp_path):
    lst, _ = _lista_com_sorteios(a, n=5)
    arq = _arquivo(tmp_path, a.tr.exportar_lista(lst.id))
    with pytest.raises(ErroNegocio, match="contém uma lista.*amigo secreto"):
        b.tr.importar_grupo(arq)


def test_versao_mais_nova_do_arquivo(a, b, tmp_path):
    lst, _ = _lista_com_sorteios(a, n=5)
    pacote = a.tr.exportar_lista(lst.id)
    pacote["versao"] = 99
    with pytest.raises(ErroNegocio, match="versão mais nova"):
        b.tr.importar_lista(_arquivo(tmp_path, pacote))


def test_dados_invalidos_mesmo_com_soma_correta(a, b, tmp_path):
    lst, _ = _lista_com_sorteios(a, n=5)
    pacote = a.tr.exportar_lista(lst.id)
    pacote["dados"]["participantes"][1]["numero"] = pacote["dados"]["participantes"][0]["numero"]
    pacote["sha256"] = tr._soma(pacote["dados"])
    with pytest.raises(ErroNegocio, match="inválidos"):
        b.tr.importar_lista(_arquivo(tmp_path, pacote))


def test_arquivo_enorme_e_recusado(b, tmp_path, monkeypatch):
    monkeypatch.setattr(tr, "TAMANHO_MAXIMO", 100)
    p = tmp_path / "grande.slista"
    p.write_text("x" * 500, encoding="utf-8")
    with pytest.raises(ErroNegocio, match="grande demais"):
        b.tr.importar_lista(p)


# ---------------------------------------------------------------- amigo secreto
def _grupo_sorteado(m: Maquina, n: int = 9, evitar: bool = True):
    g = m.amigo.criar(NovoGrupoAmigo(nome="Natal 2026", descricao="Escritório", mensagem="Valor: R$ 50", evitar_troca_direta=evitar))
    m.amigo.adicionar_lote(LoteAmigos(grupo_id=g.id, texto="\n".join(f"Pessoa {i}; Setor {i % 3}; p{i}@exemplo.test" for i in range(1, n + 1))))
    m.amigo.sortear(g.id)
    return g


def _quem_tirou(m: Maquina, grupo_id: int) -> dict[str, str]:
    g = m.amigo.obter(grupo_id)
    return {p.nome: m.amigo.revelar(p.id)["amigo"]["nome"] for p in g.participantes}


def test_grupo_vai_com_resultado_e_ninguem_muda_de_amigo(a, b, tmp_path):
    g = _grupo_sorteado(a)
    a.amigo.marcar_envio(a.amigo.obter(g.id).participantes[0].id, None)  # um e-mail já enviado
    r = b.tr.importar_grupo(_arquivo(tmp_path, a.tr.exportar_grupo(g.id), "g.samigo"))

    assert r["com_resultado"] and r["participantes"] == 9 and r["nome"] == "Natal 2026"
    assert _quem_tirou(b, r["id"]) == _quem_tirou(a, g.id)
    novo = b.amigo.obter(r["id"])
    assert novo.sorteado_em and novo.mensagem == "Valor: R$ 50" and novo.evitar_troca_direta
    assert novo.enviados == 1  # o histórico de envio acompanha
    assert b.amigo.verificar(r["id"])["integro"] is True


def test_grupo_sem_resultado_chega_nao_sorteado(a, b, tmp_path):
    g = _grupo_sorteado(a)
    pacote = a.tr.exportar_grupo(g.id, incluir_resultado=False)
    texto = json.dumps(pacote)
    assert "semente" not in texto and "tirou" not in texto  # nada do resultado vaza no arquivo
    r = b.tr.importar_grupo(_arquivo(tmp_path, pacote, "g.samigo"))
    novo = b.amigo.obter(r["id"])
    assert not r["com_resultado"] and novo.sorteado_em is None and novo.total == 9
    b.amigo.sortear(r["id"])  # dá para sortear do zero na outra máquina


def test_grupo_ainda_nao_sorteado(a, b, tmp_path):
    g = a.amigo.criar(NovoGrupoAmigo(nome="Prévia"))
    a.amigo.adicionar_lote(LoteAmigos(grupo_id=g.id, texto="Ana; Fiscal; ana@exemplo.test\nBia\nCaio"))
    r = b.tr.importar_grupo(_arquivo(tmp_path, a.tr.exportar_grupo(g.id), "g.samigo"))
    assert not r["com_resultado"] and b.amigo.obter(r["id"]).total == 3


def test_resultado_adulterado_com_soma_refeita_e_recusado(a, b, tmp_path):
    """Quem refaz a soma consegue passar pelo checksum, mas os pares não batem com a semente."""
    g = _grupo_sorteado(a)
    pacote = a.tr.exportar_grupo(g.id)
    ps = pacote["dados"]["participantes"]
    ps[0]["tirou"], ps[1]["tirou"] = ps[1]["tirou"], ps[0]["tirou"]
    pacote["sha256"] = tr._soma(pacote["dados"])
    with pytest.raises(ErroNegocio):
        b.tr.importar_grupo(_arquivo(tmp_path, pacote, "g.samigo"))
    assert b.amigo.grupos() == []


def test_resultado_com_alguem_tirando_a_si_mesmo_e_recusado(a, b, tmp_path):
    g = _grupo_sorteado(a)
    pacote = a.tr.exportar_grupo(g.id)
    ps = pacote["dados"]["participantes"]
    ps[0]["tirou"] = 0
    pacote["sha256"] = tr._soma(pacote["dados"])
    with pytest.raises(ErroNegocio, match="inválido"):
        b.tr.importar_grupo(_arquivo(tmp_path, pacote, "g.samigo"))


def test_email_invalido_no_arquivo_e_recusado(a, b, tmp_path):
    g = _grupo_sorteado(a)
    pacote = a.tr.exportar_grupo(g.id)
    pacote["dados"]["participantes"][0]["email"] = "sem-arroba"
    pacote["sha256"] = tr._soma(pacote["dados"])
    with pytest.raises(ErroNegocio, match="inválidos"):
        b.tr.importar_grupo(_arquivo(tmp_path, pacote, "g.samigo"))


def test_nome_de_grupo_repetido_ganha_sufixo(a, tmp_path):
    g = _grupo_sorteado(a)
    arq = _arquivo(tmp_path, a.tr.exportar_grupo(g.id), "g.samigo")
    r = a.tr.importar_grupo(arq)
    assert r["nome"] == "Natal 2026 (importada)" and r["renomeado"]
    assert len(a.amigo.grupos()) == 2
    assert _quem_tirou(a, r["id"]) == _quem_tirou(a, g.id)


def test_grupo_sem_evitar_troca_direta_mantem_a_regra(a, b, tmp_path):
    g = _grupo_sorteado(a, evitar=False)
    r = b.tr.importar_grupo(_arquivo(tmp_path, a.tr.exportar_grupo(g.id), "g.samigo"))
    assert b.amigo.obter(r["id"]).evitar_troca_direta is False
    assert b.amigo.verificar(r["id"])["integro"] is True


def test_arquivo_do_amigo_nao_tem_senha_nem_config_de_email(a):
    g = _grupo_sorteado(a)
    texto = json.dumps(a.tr.exportar_grupo(g.id)).lower()
    for proibido in ("senha", "smtp", "password", "servidor"):
        assert proibido not in texto


def test_nome_do_arquivo_sugerido():
    n = tr.nome_arquivo('Natal: "2026"/Equipe', tr.EXT_LISTA)
    assert n.endswith(".slista") and not any(c in n for c in '\\/:*?"<>|')


# ------------------------------------------------------------------ pacote em massa
def _duas_listas_e_dois_grupos(m: Maquina):
    l1, _ = _lista_com_sorteios(m, n=8)
    l2 = m.listas.criar(NovaLista(nome="Sorteio de páscoa"))
    m.listas.adicionar_lote(LoteParticipantes(lista_id=l2.id, texto="Ana\nBia\nCaio"))
    g1 = _grupo_sorteado(m, n=7)
    g2 = m.amigo.criar(NovoGrupoAmigo(nome="Aniversariantes"))
    m.amigo.adicionar_lote(LoteAmigos(grupo_id=g2.id, texto="Dora\nEli\nFabi"))
    return l1, l2, g1, g2


def test_resumo_para_escolher(a):
    l1, l2, g1, g2 = _duas_listas_e_dois_grupos(a)
    r = a.tr.resumo_para_exportar()
    assert [x["nome"] for x in r["listas"]] == ["Natal", "Sorteio de páscoa"]
    assert r["listas"][0]["participantes"] == 8 and r["listas"][0]["sorteios"] == 2
    assert {g["nome"]: (g["pessoas"], g["sorteado"]) for g in r["grupos"]} == {"Natal 2026": (7, True), "Aniversariantes": (3, False)}


def test_pacote_leva_so_o_que_foi_escolhido(a, b, tmp_path):
    l1, l2, g1, g2 = _duas_listas_e_dois_grupos(a)
    arq = _tmp_pacote(tmp_path, a.tr.exportar_pacote([l1.id], [g1.id]))
    r = b.tr.importar_pacote(arq)
    assert [x["nome"] for x in r["listas"]] == ["Natal"] and [x["nome"] for x in r["grupos"]] == ["Natal 2026"]
    assert [x.nome for x in b.listas.listar()] == ["Natal"]
    assert len(b.amigo.grupos()) == 1
    assert len(b.sorteios.historico()) == 2
    assert _quem_tirou(b, r["grupos"][0]["id"]) == _quem_tirou(a, g1.id)
    assert b.amigo.verificar(r["grupos"][0]["id"])["integro"] is True


def _tmp_pacote(tmp_path, pacote):
    return _arquivo(tmp_path, pacote, "tudo.spacote")


def test_pacote_completo_com_opcoes_desligadas(a, b, tmp_path):
    l1, l2, g1, g2 = _duas_listas_e_dois_grupos(a)
    pacote = a.tr.exportar_pacote([l1.id, l2.id], [g1.id, g2.id], incluir_sorteios=False, incluir_resultado=False)
    texto = json.dumps(pacote)
    assert "semente" not in texto and "tirou" not in texto and a.sorteios.historico()  # nada vaza; origem intacta
    r = b.tr.importar_pacote(_tmp_pacote(tmp_path, pacote))
    assert len(r["listas"]) == 2 and len(r["grupos"]) == 2
    assert b.sorteios.historico() == []
    assert all(not g["com_resultado"] for g in r["grupos"])


def test_pacote_importado_duas_vezes_renomeia_e_conta(a, tmp_path):
    l1, l2, g1, g2 = _duas_listas_e_dois_grupos(a)
    arq = _tmp_pacote(tmp_path, a.tr.exportar_pacote([l1.id, l2.id], [g1.id, g2.id]))
    r = a.tr.importar_pacote(arq)
    assert r["renomeados"] == 4
    assert len(a.listas.listar()) == 4 and len(a.amigo.grupos()) == 4


def test_pacote_vazio_e_recusado(a):
    with pytest.raises(ErroNegocio, match="pelo menos uma"):
        a.tr.exportar_pacote([], [])


def test_pacote_e_tudo_ou_nada(a, b, tmp_path):
    l1, l2, g1, g2 = _duas_listas_e_dois_grupos(a)
    pacote = a.tr.exportar_pacote([l1.id, l2.id], [g1.id])
    pacote["dados"]["amigos"][0]["participantes"][0]["tirou"] = 0  # resultado inválido no último item
    pacote["sha256"] = tr._soma(pacote["dados"])
    with pytest.raises(ErroNegocio):
        b.tr.importar_pacote(_tmp_pacote(tmp_path, pacote))
    assert b.listas.listar() == [] and b.amigo.grupos() == []  # nem as listas boas entraram


def test_pacote_adulterado_ou_vazio_no_arquivo(a, b, tmp_path):
    l1, *_ = _duas_listas_e_dois_grupos(a)
    pacote = a.tr.exportar_pacote([l1.id], [])
    pacote["dados"]["listas"][0]["nome"] = "Outro"
    with pytest.raises(ErroNegocio, match="corrompido ou foi alterado"):
        b.tr.importar_pacote(_tmp_pacote(tmp_path, pacote))
    vazio = tr._embrulhar("pacote", {"listas": [], "amigos": []})
    with pytest.raises(ErroNegocio, match="vazio"):
        b.tr.importar_pacote(_tmp_pacote(tmp_path, vazio))


def test_tipos_trocados_explicam(a, b, tmp_path):
    l1, *_ = _duas_listas_e_dois_grupos(a)
    arq_lista = _arquivo(tmp_path, a.tr.exportar_lista(l1.id))
    with pytest.raises(ErroNegocio, match="contém uma lista.*vários itens"):
        b.tr.importar_pacote(arq_lista)
    arq_pacote = _tmp_pacote(tmp_path, a.tr.exportar_pacote([l1.id], []))
    with pytest.raises(ErroNegocio, match="vários itens"):
        b.tr.importar_lista(arq_pacote)


def test_pacote_sem_senha_de_email(a):
    l1, l2, g1, g2 = _duas_listas_e_dois_grupos(a)
    texto = json.dumps(a.tr.exportar_pacote([l1.id], [g1.id])).lower()
    assert all(x not in texto for x in ("senha", "smtp", "password"))
