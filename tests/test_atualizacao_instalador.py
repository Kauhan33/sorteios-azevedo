"""Atualização da versão instalada (.exe) pela última release do GitHub, e o modo silencioso do instalador."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from sorteios.desktop import atualizacao as at
from sorteios.desktop import atualizacao_instalador as ai
from sorteios.desktop.atualizacao import ErroAtualizacao

CONTEUDO = b"MZ" + b"instalador-de-mentira" * 1000


class Servidor:
    """Um 'GitHub' local: /api devolve a release, /dl/<nome> o arquivo."""

    def __init__(self) -> None:
        self.rotas: dict[str, tuple[int, bytes, dict[str, str]]] = {}
        dono = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                codigo, corpo, cab = dono.rotas.get(self.path, (404, b"{}", {}))
                self.send_response(codigo)
                for k, v in cab.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(corpo)))
                self.end_headers()
                self.wfile.write(corpo)

            def log_message(self, *a):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.base = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def release(self, tag="v1.2.0", arquivo=CONTEUDO, digest="auto", nome="Instalar.Sorteios.Azevedo.1.2.0.exe", body="- Novidade A\n- **Novidade B**\ntexto solto", tamanho=None):
        d = f"sha256:{hashlib.sha256(arquivo).hexdigest()}" if digest == "auto" else digest
        asset = {"name": nome, "size": len(arquivo) if tamanho is None else tamanho, "browser_download_url": f"{self.base}/dl/{nome}"}
        if d:
            asset["digest"] = d
        self.rotas["/api"] = (200, json.dumps({"tag_name": tag, "name": f"Versão {tag}", "body": body, "assets": [asset]}).encode(), {})
        self.rotas[f"/dl/{nome}"] = (200, arquivo, {})

    def fechar(self):
        self.http.shutdown()
        self.http.server_close()


@pytest.fixture()
def gh():
    s = Servidor()
    yield s
    s.fechar()


def _atz(gh, tmp_path, versao="1.1.0", **kw):
    return ai.AtualizadorInstalador(versao_atual=versao, pid=4321, pasta_temp=tmp_path / "tmp", url_api=f"{gh.base}/api", permitir_local=True, **kw)


# ------------------------------------------------------------------ versões
@pytest.mark.parametrize("texto,esperado", [("v1.2.3", (1, 2, 3)), ("1.10.0", (1, 10, 0)), ("", ()), ("sem número", ())])
def test_versao_tupla(texto, esperado):
    assert ai.versao_tupla(texto) == esperado


def test_versao_dez_e_maior_que_nove():
    assert ai.versao_tupla("1.10.0") > ai.versao_tupla("1.9.9")


# ---------------------------------------------------------------- verificar
def test_ja_na_ultima_versao(gh, tmp_path):
    gh.release(tag="v1.1.0")
    v = _atz(gh, tmp_path).verificar()
    assert v["suportado"] and v["atrasado"] == 0 and v["novidades"] == [] and v["modo"] == "instalador"


def test_versao_mais_nova_lista_novidades_e_tamanho(gh, tmp_path):
    gh.release()
    v = _atz(gh, tmp_path).verificar()
    assert v["atrasado"] == 1 and v["mais_recente"] == "1.2.0" and v["atual"]["commit"] == "1.1.0"
    assert v["novidades"] == ["Novidade A", "Novidade B"]
    assert "_release" not in v and v["tamanho_mb"] >= 0


def test_release_mais_antiga_nao_faz_downgrade(gh, tmp_path):
    gh.release(tag="v1.0.0")
    assert _atz(gh, tmp_path).verificar()["atrasado"] == 0


def test_sem_release_publicada(gh, tmp_path):
    with pytest.raises(ErroAtualizacao, match="Ainda não há"):
        _atz(gh, tmp_path).verificar()


def test_limite_de_consultas_do_github(gh, tmp_path):
    gh.rotas["/api"] = (403, b"{}", {})
    with pytest.raises(ErroAtualizacao, match="limitou"):
        _atz(gh, tmp_path).verificar()


def test_resposta_estranha(gh, tmp_path):
    gh.rotas["/api"] = (200, b"<html>", {})
    with pytest.raises(ErroAtualizacao, match="formato inesperado"):
        _atz(gh, tmp_path).verificar()


def test_sem_internet(tmp_path):
    atz = ai.AtualizadorInstalador(versao_atual="1.1.0", pasta_temp=tmp_path, url_api="http://127.0.0.1:9/api", permitir_local=True, timeout=2)
    with pytest.raises(ErroAtualizacao, match="Sem conexão"):
        atz.verificar()


def test_release_sem_instalador_anexado(gh, tmp_path):
    gh.release(nome="outra-coisa.zip")
    with pytest.raises(ErroAtualizacao, match="sem o instalador"):
        _atz(gh, tmp_path).verificar()


# ------------------------------------------------------------------ aplicar
def test_aplicar_baixa_confere_e_reinicia_pelo_instalador(gh, tmp_path, monkeypatch):
    gh.release()
    atz = _atz(gh, tmp_path)
    r = atz.aplicar()
    assert r == {"atualizou": True, "de": "1.1.0", "para": "1.2.0", "novidades": ["Novidade A", "Novidade B"], "reiniciar": True}
    arq = tmp_path / "tmp" / "Instalar.Sorteios.Azevedo.1.2.0.exe"
    assert arq.read_bytes() == CONTEUDO and not list((tmp_path / "tmp").glob("*.part"))

    chamado = {}
    monkeypatch.setattr(ai.subprocess, "Popen", lambda args, **kw: chamado.update(args=args, **kw))
    monkeypatch.setenv("_PYI_APPLICATION_HOME_DIR", "x")
    monkeypatch.setenv("_MEIPASS2", "y")
    atz.reiniciar()
    assert chamado["args"] == [str(arq), "--silencioso", "--aguardar-pid", "4321"]
    assert not any(k.startswith("_PYI") or k == "_MEIPASS2" for k in chamado["env"])  # nada do PyInstaller vaza


def test_aplicar_quando_ja_atualizado_nao_baixa(gh, tmp_path):
    gh.release(tag="v1.1.0")
    r = _atz(gh, tmp_path).aplicar()
    assert r["atualizou"] is False and r["reiniciar"] is False
    assert not (tmp_path / "tmp").exists()


def test_hash_diferente_descarta_o_arquivo(gh, tmp_path):
    gh.release(digest="sha256:" + "0" * 64)
    with pytest.raises(ErroAtualizacao, match="não confere"):
        _atz(gh, tmp_path).aplicar()
    assert list((tmp_path / "tmp").glob("*")) == []


def test_arquivo_adulterado_no_caminho(gh, tmp_path):
    gh.release()
    gh.rotas["/dl/Instalar.Sorteios.Azevedo.1.2.0.exe"] = (200, CONTEUDO[:-1] + b"X", {})  # mesmo tamanho, outro conteúdo
    with pytest.raises(ErroAtualizacao, match="não confere"):
        _atz(gh, tmp_path).aplicar()


def test_arquivo_incompleto(gh, tmp_path):
    gh.release()
    gh.rotas["/dl/Instalar.Sorteios.Azevedo.1.2.0.exe"] = (200, CONTEUDO[:100], {})
    with pytest.raises(ErroAtualizacao, match="não confere"):
        _atz(gh, tmp_path).aplicar()


def test_sem_hash_publicado_e_recusado(gh, tmp_path):
    gh.release(digest=None)
    with pytest.raises(ErroAtualizacao, match="SHA-256"):
        _atz(gh, tmp_path).aplicar()
    assert not (tmp_path / "tmp" / "Instalar.Sorteios.Azevedo.1.2.0.exe").exists()


def test_tamanho_absurdo_e_recusado(gh, tmp_path):
    gh.release(tamanho=ai.TAMANHO_MAXIMO + 1)
    with pytest.raises(ErroAtualizacao, match="tamanho inválido"):
        _atz(gh, tmp_path).aplicar()


def test_download_anterior_e_limpo(gh, tmp_path):
    gh.release()
    (tmp_path / "tmp").mkdir()
    (tmp_path / "tmp" / "Instalar.Sorteios.Azevedo.1.1.9.exe").write_bytes(b"velho")
    _atz(gh, tmp_path).aplicar()
    assert [p.name for p in (tmp_path / "tmp").glob("*")] == ["Instalar.Sorteios.Azevedo.1.2.0.exe"]


def test_reiniciar_sem_ter_baixado(gh, tmp_path):
    with pytest.raises(ErroAtualizacao, match="não está mais disponível"):
        _atz(gh, tmp_path).reiniciar()


# --------------------------------------------------------------- segurança
@pytest.mark.parametrize("url", [
    "http://github.com/x.exe",            # sem HTTPS
    "https://evil.example.com/x.exe",     # outro servidor
    "https://github.com.evil.com/x.exe",  # nome parecido
    "ftp://github.com/x.exe",
])
def test_so_baixa_por_https_do_github(tmp_path, url):
    atz = ai.AtualizadorInstalador(versao_atual="1.1.0", pasta_temp=tmp_path)
    with pytest.raises(ErroAtualizacao, match="não é do GitHub"):
        atz._validar_url(url)


@pytest.mark.parametrize("url", [
    "https://api.github.com/repos/a/b/releases/latest", "https://github.com/a/b/releases/download/v1/x.exe",
    "https://objects.githubusercontent.com/x", "https://release-assets.githubusercontent.com/x",
])
def test_enderecos_do_github_sao_aceitos(tmp_path, url):
    ai.AtualizadorInstalador(versao_atual="1.1.0", pasta_temp=tmp_path)._validar_url(url)


def test_redirecionamento_para_fora_do_github_e_barrado(gh, tmp_path):
    gh.release()
    gh.rotas["/dl/Instalar.Sorteios.Azevedo.1.2.0.exe"] = (302, b"", {"Location": "http://evil.example.com/x.exe"})
    with pytest.raises(ErroAtualizacao, match="não é do GitHub"):
        _atz(gh, tmp_path).aplicar()


def test_apis_reais_apontam_para_o_repositorio():
    assert ai.URL_API == "https://api.github.com/repos/Kauhan33/sorteios-azevedo/releases/latest"


# ------------------------------------------------------------------ fábrica
def test_fabrica_usa_git_na_pasta_e_release_no_exe(tmp_path, monkeypatch):
    assert isinstance(at.criar(tmp_path), at.Atualizador)
    monkeypatch.setattr(at, "CONGELADO", True)
    assert isinstance(at.criar(tmp_path), ai.AtualizadorInstalador)


# ------------------------------------------------- instalador em modo silencioso
@pytest.fixture()
def instalador(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("instalador_mod", Path(__file__).resolve().parents[1] / "instalador" / "instalador.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    pacote = tmp_path / "pacote"
    pacote.mkdir()
    (pacote / "versao.txt").write_text("1.2.0", encoding="utf-8")
    with zipfile.ZipFile(pacote / "app.zip", "w") as z:
        z.writestr("Sorteios Azevedo.exe", b"exe-novo")
        z.writestr("_internal/dado.txt", b"novo")
    programa = tmp_path / "Programs" / "Sorteios Azevedo"
    programa.mkdir(parents=True)
    (programa / "Sorteios Azevedo.exe").write_bytes(b"exe-velho")
    (programa / "arquivo-velho.txt").write_text("velho", encoding="utf-8")

    area = tmp_path / "Desktop" / "Sorteios Azevedo.lnk"
    menu = tmp_path / "Menu" / "Sorteios Azevedo.lnk"
    atalhos_criados, registro, abertos = [], [], []
    monkeypatch.setattr(mod, "PACOTE", pacote)
    monkeypatch.setattr(mod.inst, "PASTA_PROGRAMA", programa)
    monkeypatch.setattr(mod.inst, "atalhos", lambda: {"area": area, "menu": menu})
    monkeypatch.setattr(mod.inst, "criar_atalho", lambda destino, alvo, icone, argumentos="": atalhos_criados.append(destino))
    monkeypatch.setattr(mod.inst, "registrar", lambda versao, kb: registro.append(versao))
    monkeypatch.setattr(mod.inst, "app_aberto", lambda: False)
    monkeypatch.setattr(mod.os, "startfile", lambda p: abertos.append(Path(p)), raising=False)
    mod.mensagens = []
    monkeypatch.setattr(mod, "mensagem", lambda texto, icone=0x40, botoes=0: mod.mensagens.append(texto) or 1)
    mod.t = dict(programa=programa, area=area, menu=menu, atalhos=atalhos_criados, registro=registro, abertos=abertos)
    return mod


def test_silencioso_troca_o_programa_e_reabre(instalador):
    assert instalador.silencioso(0) == 0
    t = instalador.t
    assert (t["programa"] / "Sorteios Azevedo.exe").read_bytes() == b"exe-novo"
    assert not (t["programa"] / "arquivo-velho.txt").exists()
    assert t["registro"] == ["1.2.0"]
    assert t["atalhos"] == [t["menu"]]  # sem atalho na Área de Trabalho, não cria um
    assert t["abertos"] == [t["programa"] / "Sorteios Azevedo.exe"]
    assert instalador.mensagens == []


def test_silencioso_mantem_o_atalho_da_area_de_trabalho(instalador):
    t = instalador.t
    t["area"].parent.mkdir(parents=True)
    t["area"].write_text("lnk", encoding="utf-8")
    assert instalador.silencioso(0) == 0
    assert t["atalhos"] == [t["menu"], t["area"]]


def test_silencioso_com_app_ainda_aberto_avisa_e_nao_mexe(instalador, monkeypatch):
    monkeypatch.setattr(instalador, "_esperar_app_fechar", lambda pid: False)
    assert instalador.silencioso(123) == 1
    assert (instalador.t["programa"] / "arquivo-velho.txt").exists()  # nada foi apagado
    assert instalador.t["abertos"] == [] and "continua aberto" in instalador.mensagens[0]


def test_silencioso_com_pacote_quebrado_avisa(instalador):
    (instalador.PACOTE / "app.zip").write_bytes(b"nao e zip")
    assert instalador.silencioso(0) == 1
    assert "Não consegui atualizar" in instalador.mensagens[0] and instalador.t["abertos"] == []


def test_main_le_o_pid_da_linha_de_comando(instalador, monkeypatch):
    visto = []
    monkeypatch.setattr(instalador, "silencioso", lambda pid: visto.append(pid) or 0)
    monkeypatch.setattr(sys, "argv", ["x.exe", "--silencioso", "--aguardar-pid", "777"])
    assert instalador.main() == 0 and visto == [777]
    monkeypatch.setattr(sys, "argv", ["x.exe", "--silencioso", "--aguardar-pid", "abc"])
    instalador.main()
    assert visto == [777, 0]


def test_esperar_app_fechar_sem_pid_e_app_fechado(instalador):
    assert instalador._esperar_app_fechar(0) is True
