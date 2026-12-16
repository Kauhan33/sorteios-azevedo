"""Ao importar (planilha ou colar), os números saem misturados em vez de acompanhar a ordem dos nomes."""
from __future__ import annotations

from sorteios.dominio.modelos import LoteParticipantes, NovaLista, NovoParticipante
from sorteios.infra.banco import Banco
from sorteios.servicos import planilhas
from sorteios.servicos.listas import ServicoListas

NOMES = [f"Pessoa {i:02d}" for i in range(1, 41)]


def _lista(tmp_path):
    listas = ServicoListas(Banco(tmp_path / "t.db"))
    return listas, listas.criar(NovaLista(nome="L")).id


def _numeros_por_nome(listas, lista_id) -> list[int]:
    return [p.numero for p in sorted(listas.obter(lista_id).participantes, key=lambda p: p.nome)]


def test_colar_em_ordem_alfabetica_sai_misturado(tmp_path):
    listas, lid = _lista(tmp_path)
    r = listas.adicionar_lote(LoteParticipantes(lista_id=lid, texto="\n".join(NOMES)))
    numeros = _numeros_por_nome(listas, lid)
    assert r.adicionados == 40 and sorted(numeros) == list(range(1, 41))
    assert numeros != list(range(1, 41))


def test_planilha_so_com_nomes_sai_misturada(tmp_path):
    listas, lid = _lista(tmp_path)
    arq = tmp_path / "nomes.csv"
    arq.write_text("Nome\n" + "\n".join(NOMES), encoding="utf-8")
    listas.adicionar_entradas(lid, planilhas.ler_participantes(arq))
    numeros = _numeros_por_nome(listas, lid)
    assert sorted(numeros) == list(range(1, 41)) and numeros != list(range(1, 41))


def test_quem_ja_estava_na_lista_nao_muda(tmp_path):
    listas, lid = _lista(tmp_path)
    listas.adicionar(NovoParticipante(lista_id=lid, nome="Lucas"))
    listas.adicionar_lote(LoteParticipantes(lista_id=lid, texto="\n".join(NOMES)))
    pessoas = listas.obter(lid).participantes
    assert next(p for p in pessoas if p.nome == "Lucas").numero == 1
    assert sorted(p.numero for p in pessoas) == list(range(1, 42))


def test_numero_informado_e_respeitado_e_nao_e_roubado(tmp_path):
    listas, lid = _lista(tmp_path)
    r = listas.adicionar_lote(LoteParticipantes(lista_id=lid, texto="Ana\n1;Bia\nCaio\n10;Davi\nEva\n10;Fabio"))
    numeros = {p.nome: p.numero for p in listas.obter(lid).participantes}
    assert (numeros["Bia"], numeros["Davi"]) == (1, 10)
    assert r.adicionados == 5 and len(set(numeros.values())) == 5 and "Fabio" not in numeros
    assert [i["motivo"] for i in r.ignorados] == ["número 10 já em uso"]
