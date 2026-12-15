"""O cache da janela só é descartado quando a interface (ou a versão) muda."""
from __future__ import annotations

import os
from pathlib import Path

from sorteios.desktop import cache_webview as cw


def _ui(tmp_path: Path) -> Path:
    ui = tmp_path / "ui"
    (ui / "css").mkdir(parents=True)
    (ui / "index.html").write_text("<html></html>", encoding="utf-8")
    (ui / "css" / "base.css").write_text("body{}", encoding="utf-8")
    return ui


def _cache_com_lixo(tmp_path: Path) -> Path:
    cache = tmp_path / "local" / "webview"
    (cache / "Default").mkdir(parents=True)
    (cache / "Default" / "velho.bin").write_bytes(b"x" * 10)
    return cache


def test_primeira_abertura_limpa_e_grava_assinatura(tmp_path):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)
    assert cw.renovar_se_mudou(cache, ui, "1.0.0") is True
    assert cache.is_dir() and not any(cache.iterdir())
    assert (cache.parent / "webview.assinatura").exists()


def test_sem_mudanca_preserva_o_cache(tmp_path):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)
    cw.renovar_se_mudou(cache, ui, "1.0.0")
    (cache / "novo.bin").write_bytes(b"y")
    assert cw.renovar_se_mudou(cache, ui, "1.0.0") is False
    assert (cache / "novo.bin").exists()


def test_arquivo_da_interface_alterado_limpa(tmp_path):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)
    cw.renovar_se_mudou(cache, ui, "1.0.0")
    (cache / "novo.bin").write_bytes(b"y")
    css = ui / "css" / "base.css"
    css.write_text("body{color:red}", encoding="utf-8")
    assert cw.renovar_se_mudou(cache, ui, "1.0.0") is True
    assert not (cache / "novo.bin").exists()


def test_data_do_arquivo_mudou_limpa(tmp_path):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)
    cw.renovar_se_mudou(cache, ui, "1.0.0")
    css = ui / "css" / "base.css"
    st = css.stat()
    os.utime(css, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    assert cw.renovar_se_mudou(cache, ui, "1.0.0") is True


def test_nova_versao_limpa(tmp_path):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)
    cw.renovar_se_mudou(cache, ui, "1.0.0")
    assert cw.renovar_se_mudou(cache, ui, "1.1.0") is True


def test_arquivo_novo_na_interface_limpa(tmp_path):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)
    cw.renovar_se_mudou(cache, ui, "1.0.0")
    (ui / "css" / "amigo.css").write_text("a{}", encoding="utf-8")
    assert cw.renovar_se_mudou(cache, ui, "1.0.0") is True


def test_falha_ao_limpar_nao_derruba_e_tenta_de_novo(tmp_path, monkeypatch):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)

    def trava(_):
        raise PermissionError("em uso")

    monkeypatch.setattr(cw.shutil, "rmtree", trava)
    assert cw.renovar_se_mudou(cache, ui, "1.0.0") is False
    assert not (cache.parent / "webview.assinatura").exists()  # sem assinatura: tenta de novo na próxima
    monkeypatch.undo()
    assert cw.renovar_se_mudou(cache, ui, "1.0.0") is True


def test_nao_mexe_fora_da_pasta_de_cache(tmp_path):
    ui, cache = _ui(tmp_path), _cache_com_lixo(tmp_path)
    vizinho = cache.parent / "dados"
    vizinho.mkdir()
    (vizinho / "sorteios.db").write_bytes(b"banco")
    cw.renovar_se_mudou(cache, ui, "1.0.0")
    assert (vizinho / "sorteios.db").read_bytes() == b"banco"
