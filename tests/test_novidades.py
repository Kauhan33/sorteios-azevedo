"""Aviso do que mudou depois de atualizar."""
from __future__ import annotations

import pytest

from sorteios import __version__
from sorteios.dominio.modelos import NovaLista
from sorteios.infra.banco import Banco
from sorteios.servicos import novidades
from sorteios.servicos.listas import ServicoListas


@pytest.fixture()
def banco(tmp_path):
    return Banco(tmp_path / "t.db")


@pytest.fixture()
def versoes(monkeypatch):
    monkeypatch.setattr(novidades, "NOVIDADES", {"1.4.0": ["quatro"], "1.5.0": ["cinco"], "1.10.0": ["dez"]})


def test_instalacao_nova_nao_mostra_nada(banco, versoes):
    assert novidades.pendentes(banco, "1.4.0") is None
    ServicoListas(banco).criar(NovaLista(nome="x"))
    assert novidades.pendentes(banco, "1.4.0") is None  # já ficou marcada como vista


def test_quem_ja_usava_ve_uma_vez(banco, versoes):
    ServicoListas(banco).criar(NovaLista(nome="x"))
    assert novidades.pendentes(banco, "1.4.0") == {"versao": "1.4.0", "itens": ["quatro"]}
    assert novidades.pendentes(banco, "1.4.0") is not None  # enquanto não fechar o aviso, ele volta
    novidades.marcar_vistas(banco, "1.4.0")
    assert novidades.pendentes(banco, "1.4.0") is None


def test_quem_vem_de_antes_do_aviso_recebe_todas_ate_a_atual(banco, versoes):
    ServicoListas(banco).criar(NovaLista(nome="x"))
    assert novidades.pendentes(banco, "1.5.0")["itens"] == ["cinco", "quatro"]


def test_pulando_versoes_mostra_todas_da_mais_nova_para_a_mais_antiga(banco, versoes):
    novidades.marcar_vistas(banco, "1.4.0")
    assert novidades.pendentes(banco, "1.10.0")["itens"] == ["dez", "cinco"]


def test_voltar_de_versao_nao_mostra_nada(banco, versoes):
    novidades.marcar_vistas(banco, "1.10.0")
    assert novidades.pendentes(banco, "1.4.0") is None


def test_a_versao_atual_tem_novidades_escritas():
    assert novidades.NOVIDADES.get(__version__), "acrescente a versão em servicos/novidades.py antes de publicar"
