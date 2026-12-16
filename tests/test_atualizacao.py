"""Atualização pelo GitHub, testada com repositórios git temporários (um "GitHub" local e duas cópias)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from sorteios.desktop import atualizacao as at

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git não está instalado")

ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Teste", "GIT_AUTHOR_EMAIL": "t@exemplo.test",
    "GIT_COMMITTER_NAME": "Teste", "GIT_COMMITTER_EMAIL": "t@exemplo.test",
    "GIT_TERMINAL_PROMPT": "0",
}


def git(cwd: Path, *args: str) -> str:
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, env=ENV, check=True)
    return r.stdout.strip()


def commit(repo: Path, arquivo: str, texto: str, msg: str) -> None:
    (repo / arquivo).parent.mkdir(parents=True, exist_ok=True)
    (repo / arquivo).write_text(texto, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", msg)


@pytest.fixture()
def cenario(tmp_path):
    """remoto (bare) + 'app' (cópia onde o programa roda) + 'dev' (outra cópia, de onde saem as novidades)."""
    remoto = tmp_path / "remoto.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remoto)], check=True, env=ENV)
    dev = tmp_path / "dev"
    subprocess.run(["git", "clone", "-q", str(remoto), str(dev)], check=True, env=ENV, capture_output=True)
    git(dev, "checkout", "-q", "-B", "main")
    commit(dev, "app/main.py", "v1", "primeira versão")
    commit(dev, "requirements.txt", "pydantic\n", "dependências")
    git(dev, "push", "-q", "-u", "origin", "main")
    app = tmp_path / "app"
    subprocess.run(["git", "clone", "-q", "-b", "main", str(remoto), str(app)], check=True, env=ENV, capture_output=True)
    atz = at.Atualizador(raiz=app, python=Path(sys.executable), pid=os.getpid(), timeout_rede=30)
    return atz, app, dev, remoto


def publicar(dev: Path, arquivo: str, texto: str, msg: str) -> None:
    commit(dev, arquivo, texto, msg)
    git(dev, "push", "-q", "origin", "main")


def test_ja_atualizado(cenario):
    atz, *_ = cenario
    v = atz.verificar()
    assert v["suportado"] and v["atrasado"] == 0 and v["novidades"] == []
    assert atz.aplicar()["atualizou"] is False


def test_verificar_lista_novidades_sem_alterar_nada(cenario):
    atz, app, dev, _ = cenario
    publicar(dev, "app/main.py", "v2", "Aba nova")
    publicar(dev, "app/main.py", "v3", "Correção")
    v = atz.verificar()
    assert v["atrasado"] == 2 and v["novidades"] == ["Correção", "Aba nova"]
    assert (app / "app" / "main.py").read_text() == "v1"  # só buscou, não aplicou


def test_aplicar_avanca_e_pede_reinicio(cenario):
    atz, app, dev, _ = cenario
    publicar(dev, "app/main.py", "v2", "Aba nova")
    r = atz.aplicar()
    assert r["atualizou"] and r["reiniciar"] and r["novidades"] == ["Aba nova"]
    assert (app / "app" / "main.py").read_text() == "v2"
    assert atz.verificar()["atrasado"] == 0


def test_recusa_com_alteracao_local_e_nao_perde_nada(cenario):
    atz, app, dev, _ = cenario
    publicar(dev, "app/main.py", "v2", "Aba nova")
    (app / "app" / "main.py").write_text("meu trabalho", encoding="utf-8")
    with pytest.raises(at.ErroAtualizacao, match="não salvo"):
        atz.aplicar()
    assert (app / "app" / "main.py").read_text() == "meu trabalho"


def test_arquivo_novo_nao_rastreado_nao_bloqueia(cenario):
    """Dados (banco, logs, cache) ficam fora do git e não impedem a atualização."""
    atz, app, dev, _ = cenario
    (app / "dados").mkdir()
    (app / "dados" / "sorteios.db").write_bytes(b"banco")
    publicar(dev, "app/main.py", "v2", "Aba nova")
    assert atz.aplicar()["atualizou"]
    assert (app / "dados" / "sorteios.db").read_bytes() == b"banco"


def test_recusa_se_ha_commit_local_nao_enviado(cenario):
    atz, app, dev, _ = cenario
    commit(app, "extra.txt", "x", "só local")
    publicar(dev, "app/main.py", "v2", "Aba nova")
    with pytest.raises(at.ErroAtualizacao, match="não foram enviadas"):
        atz.aplicar()


def test_recusa_fora_da_main(cenario):
    atz, app, dev, _ = cenario
    git(app, "checkout", "-q", "-b", "outra")
    publicar(dev, "app/main.py", "v2", "Aba nova")
    with pytest.raises(at.ErroAtualizacao, match="ramificação"):
        atz.aplicar()


def test_dependencias_novas_sao_instaladas(cenario, monkeypatch):
    atz, app, dev, _ = cenario
    chamadas = []
    monkeypatch.setattr(at.Atualizador, "_instalar_dependencias", lambda self: chamadas.append(1))
    publicar(dev, "requirements.txt", "pydantic\nnovalib\n", "nova dependência")
    assert atz.aplicar()["atualizou"] and chamadas == [1]


def test_sem_mudar_requirements_nao_mexe_em_dependencias(cenario, monkeypatch):
    atz, app, dev, _ = cenario
    chamadas = []
    monkeypatch.setattr(at.Atualizador, "_instalar_dependencias", lambda self: chamadas.append(1))
    publicar(dev, "app/main.py", "v2", "só código")
    atz.aplicar()
    assert chamadas == []


def test_falha_nas_dependencias_desfaz_a_atualizacao(cenario, monkeypatch):
    atz, app, dev, _ = cenario
    antes = git(app, "rev-parse", "HEAD")

    def quebra(self):
        raise at.ErroAtualizacao("sem internet")

    monkeypatch.setattr(at.Atualizador, "_instalar_dependencias", quebra)
    publicar(dev, "requirements.txt", "pydantic\nnovalib\n", "nova dependência")
    with pytest.raises(at.ErroAtualizacao):
        atz.aplicar()
    assert git(app, "rev-parse", "HEAD") == antes
    assert (app / "requirements.txt").read_text() == "pydantic\n"


def test_github_fora_do_ar_da_mensagem_clara(cenario):
    atz, app, dev, remoto = cenario
    import stat

    def liberar(func, caminho, _):  # objetos do git são somente-leitura no Windows
        os.chmod(caminho, stat.S_IWRITE)
        func(caminho)

    shutil.rmtree(remoto, onexc=liberar)
    with pytest.raises(at.ErroAtualizacao) as e:
        atz.verificar()
    assert "Repositório" in str(e.value) or "conexão" in str(e.value) or "Git" in str(e.value)


def test_pasta_sem_git(tmp_path):
    atz = at.Atualizador(raiz=tmp_path, python=Path(sys.executable))
    v = atz.verificar()
    assert v["suportado"] is False and "Git" in v["motivo"]


def test_versao_instalada_exe_nao_atualiza_por_git(tmp_path, monkeypatch):
    monkeypatch.setattr(at, "CONGELADO", True)
    atz = at.Atualizador(raiz=tmp_path, python=Path(sys.executable))
    v = atz.verificar()
    assert v["suportado"] is False and "instalador" in v["motivo"]


@pytest.mark.parametrize("saida,trecho", [
    ("remote: Invalid username or password.\nfatal: Authentication failed for 'https://github.com/x'", "recusou o acesso"),
    ("fatal: could not read Username for 'https://github.com': terminal prompts disabled", "recusou o acesso"),
    ("fatal: unable to access 'https://github.com/x': Could not resolve host: github.com", "Sem conexão"),
    ("fatal: repository 'https://github.com/x' not found", "não encontrado"),
    ("algo inesperado", "log do app"),
])
def test_traducao_dos_erros_do_git(saida, trecho):
    assert trecho in at.traduzir_erro_git(saida)


def test_reiniciar_abre_o_script_de_relancamento(cenario, monkeypatch):
    atz, app, *_ = cenario
    visto = {}

    def falso(cmd, **kw):
        visto["cmd"], visto["kw"] = cmd, kw

    monkeypatch.setattr(at.subprocess, "Popen", falso)
    atz.reiniciar()
    assert visto["cmd"][1] == "-c" and str(os.getpid()) in visto["cmd"] and str(app / "app" / "main.py") in visto["cmd"]
    assert visto["kw"]["close_fds"] is True


def test_verificar_informa_a_versao_nova_para_a_confirmacao(cenario):
    atualizador, _, dev, _ = cenario
    assert atualizador.verificar()["versao_nova"] == ""
    publicar(dev, "app/sorteios/__init__.py", '__version__ = "9.9.9"\n', "Versão 9.9.9")
    assert atualizador.verificar()["versao_nova"] == "9.9.9"
