"""Atualização do app a partir do GitHub (para a instalação que roda direto da pasta do projeto, com git).
A versão instalada (.exe), que não usa Git, é atualizada por ``atualizacao_instalador``.

Fluxo: `git fetch` → confere se dá para avançar sem perder nada → `git merge --ff-only` → reinstala
dependências só se o requirements.txt mudou → reinicia o app. Os dados (banco, temas, cache) ficam fora do
git e não são tocados. Nada é descartado: se houver alteração local não salva, a atualização é recusada.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..config import CONGELADO

log = logging.getLogger("sorteios.atualizacao")

BRANCH = "main"
REMOTO = "origin"
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_SEPARADO = _SEM_JANELA | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)


class ErroAtualizacao(Exception):
    """Falha que o usuário precisa ler (mensagem já em português)."""


def _achar_git() -> str | None:
    achado = shutil.which("git")
    if achado:
        return achado
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        if not base:
            continue
        for rel in ("Git/cmd/git.exe", "Programs/Git/cmd/git.exe"):
            c = Path(base) / rel
            if c.is_file():
                return str(c)
    return None


def traduzir_erro_git(saida: str) -> str:
    s = saida.lower()
    if any(t in s for t in ("authentication failed", "could not read username", "terminal prompts disabled", "403", "invalid credentials")):
        return ("O GitHub recusou o acesso. Entre na conta do GitHub neste computador "
                "(rode `git fetch` uma vez no Git Bash, dentro da pasta do projeto) e tente de novo.")
    if any(t in s for t in ("repository not found", "not found")):
        return "Repositório não encontrado no GitHub (ou sem permissão de acesso)."
    if any(t in s for t in ("could not resolve host", "unable to access", "failed to connect", "timed out", "network")):
        return "Sem conexão com o GitHub. Confira a internet e tente de novo."
    return "O Git não conseguiu concluir a operação. Os detalhes foram gravados no log do app."


@dataclass(slots=True)
class Atualizador:
    raiz: Path
    python: Path
    pid: int = 0
    timeout_rede: int = 90

    # ---------------------------------------------------------------- git
    def _git(self, *args: str, rede: bool = False, check: bool = True) -> str:
        exe = _achar_git()
        if not exe:
            raise ErroAtualizacao("O Git não está instalado neste computador, então não dá para atualizar por aqui.")
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
        try:
            r = subprocess.run(
                [exe, "-C", str(self.raiz), *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                timeout=self.timeout_rede if rede else 30, env=env, creationflags=_SEM_JANELA, stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as e:
            raise ErroAtualizacao("O GitHub demorou demais para responder. Tente de novo em instantes.") from e
        if check and r.returncode != 0:
            log.warning("git %s falhou (código %s): %s", args[0], r.returncode, (r.stderr or r.stdout).strip()[:400])
            raise ErroAtualizacao(traduzir_erro_git(r.stderr + r.stdout))
        return r.stdout.strip()

    # ------------------------------------------------------------ situação
    def suportado(self) -> tuple[bool, str]:
        if CONGELADO:
            return False, "Esta é a versão instalada (.exe): ela se atualiza pelo instalador da última release do GitHub."
        if not (self.raiz / ".git").exists():
            return False, "Esta pasta não é uma cópia do projeto no Git, então não há de onde atualizar."
        if not _achar_git():
            return False, "O Git não está instalado neste computador."
        return True, ""

    def _versao_atual(self) -> dict[str, str]:
        return {
            "commit": self._git("rev-parse", "--short", "HEAD"),
            "titulo": self._git("log", "-1", "--format=%s"),
            "data": self._git("log", "-1", "--format=%cs"),
        }

    def verificar(self) -> dict[str, Any]:
        ok, motivo = self.suportado()
        if not ok:
            return {"suportado": False, "motivo": motivo}
        self._git("fetch", "--quiet", REMOTO, BRANCH, rede=True)
        alvo = f"{REMOTO}/{BRANCH}"
        atras = int(self._git("rev-list", "--count", f"HEAD..{alvo}") or 0)
        a_frente = int(self._git("rev-list", "--count", f"{alvo}..HEAD") or 0)
        novidades = [l for l in self._git("log", f"HEAD..{alvo}", "--format=%s", "-n", "15").splitlines() if l]
        sujo = self._git("status", "--porcelain", "--untracked-files=no").splitlines()
        versao_nova = ""
        if atras:
            achado = re.search(r'__version__\s*=\s*"([^"]+)"', self._git("show", f"{alvo}:app/sorteios/__init__.py", check=False))
            versao_nova = achado.group(1) if achado else ""
        return {
            "suportado": True,
            "versao_nova": versao_nova,
            "atual": self._versao_atual(),
            "branch": self._git("rev-parse", "--abbrev-ref", "HEAD"),
            "atrasado": atras,
            "a_frente": a_frente,
            "novidades": novidades,
            "alteracoes_locais": len(sujo),
            "mais_recente": self._git("rev-parse", "--short", alvo),
        }

    # ------------------------------------------------------------- aplicar
    def aplicar(self) -> dict[str, Any]:
        s = self.verificar()
        if not s["suportado"]:
            raise ErroAtualizacao(s["motivo"])
        if s["branch"] != BRANCH:
            raise ErroAtualizacao(f"Esta cópia está na ramificação “{s['branch']}”, não em “{BRANCH}”. Não vou atualizar sozinho.")
        if s["alteracoes_locais"]:
            raise ErroAtualizacao(
                f"Há {s['alteracoes_locais']} arquivo(s) alterado(s) nesta pasta e ainda não salvo(s) no Git. "
                "Para não perder nada, a atualização foi cancelada. Salve (commit) ou descarte essas alterações primeiro.")
        if s["a_frente"]:
            raise ErroAtualizacao(
                f"Esta cópia tem {s['a_frente']} alteração(ões) que ainda não foram enviadas ao GitHub. "
                "Envie (push) antes, senão a atualização poderia sobrepor o seu trabalho.")
        if not s["atrasado"]:
            return {"atualizou": False, "de": s["atual"]["commit"], "para": s["atual"]["commit"], "novidades": [], "reiniciar": False}

        antes = self._git("rev-parse", "HEAD")
        alvo = f"{REMOTO}/{BRANCH}"
        reqs_mudaram = bool(self._git("diff", "--name-only", f"HEAD..{alvo}", "--", "requirements.txt"))
        self._git("merge", "--ff-only", "--quiet", alvo)
        try:
            if reqs_mudaram:
                self._instalar_dependencias()
        except ErroAtualizacao:
            # Volta ao estado anterior: a árvore estava limpa e o avanço foi só nosso, então é seguro.
            self._git("reset", "--hard", antes, check=False)
            raise
        log.info("App atualizado de %s para %s (%d novidades)", antes[:7], self._git("rev-parse", "--short", "HEAD"), s["atrasado"])
        return {
            "atualizou": True,
            "de": s["atual"]["commit"],
            "para": self._git("rev-parse", "--short", "HEAD"),
            "novidades": s["novidades"],
            "reiniciar": True,
        }

    def _instalar_dependencias(self) -> None:
        exe = self.python.with_name("python.exe")
        py = str(exe if exe.exists() else self.python)
        try:
            r = subprocess.run(
                [py, "-m", "pip", "install", "--disable-pip-version-check", "-r", str(self.raiz / "requirements.txt")],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600,
                creationflags=_SEM_JANELA, stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as e:
            raise ErroAtualizacao("A instalação das dependências novas demorou demais. A atualização foi desfeita.") from e
        if r.returncode != 0:
            log.warning("pip falhou: %s", (r.stderr or r.stdout).strip()[-600:])
            raise ErroAtualizacao("Não foi possível instalar as dependências novas (sem internet?). A atualização foi desfeita.")

    # ----------------------------------------------------------- reiniciar
    def reiniciar(self) -> None:
        """Abre uma cópia nova do app assim que este processo terminar (o app só aceita uma instância)."""
        script = (
            "import ctypes,subprocess,sys\n"
            "pid,py,main,cwd=int(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4]\n"
            "h=ctypes.windll.kernel32.OpenProcess(0x100000,False,pid)\n"
            "if h: ctypes.windll.kernel32.WaitForSingleObject(h,30000)\n"
            "subprocess.Popen([py,main],cwd=cwd,creationflags=0x200)\n"
        )
        subprocess.Popen(
            [str(self.python), "-c", script, str(self.pid or os.getpid()), str(self.python), str(self.raiz / "app" / "main.py"), str(self.raiz)],
            cwd=str(self.raiz), creationflags=_SEPARADO, close_fds=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )


def criar(raiz: Path):
    """Versão instalada (.exe): baixa o instalador novo da release. Pasta do projeto: usa o Git."""
    if CONGELADO:
        from .atualizacao_instalador import AtualizadorInstalador
        from .. import __version__

        return AtualizadorInstalador(versao_atual=__version__, pid=os.getpid())
    return Atualizador(raiz=raiz, python=Path(sys.executable), pid=os.getpid())
