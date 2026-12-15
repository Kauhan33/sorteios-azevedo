"""Atualização da versão INSTALADA (.exe), sem Git: baixa o instalador novo da última release do GitHub.

Fluxo: consulta a última release pública → compara com a versão em uso → baixa o instalador para a pasta
temporária → confere tamanho e SHA-256 (o GitHub informa o hash de cada arquivo) → ao reiniciar, roda o instalador em
modo silencioso, que espera este app fechar, troca o programa, mantém os dados e abre o app de novo.

Segurança: o endereço da API é fixo; o download só é aceito por HTTPS e de servidores do próprio GitHub (inclusive
nos redirecionamentos); arquivo sem hash publicado, com tamanho ou hash diferente é descartado. Nenhuma credencial
é enviada: o repositório é público.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .atualizacao import ErroAtualizacao, _SEPARADO

log = logging.getLogger("sorteios.atualizacao")

REPO = "Kauhan33/sorteios-azevedo"
URL_API = f"https://api.github.com/repos/{REPO}/releases/latest"
HOSTS_DOWNLOAD = (
    "github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com",
    "github-releases.githubusercontent.com",
)
PADRAO_ASSET = re.compile(r"^Instalar[. ]Sorteios[. ]Azevedo[. ].*\.exe$", re.IGNORECASE)
TAMANHO_MAXIMO = 250 * 1024 * 1024
_AGENTE = "SorteiosAzevedo-Atualizador"


def versao_tupla(texto: str) -> tuple[int, ...]:
    """'v1.2.3' → (1, 2, 3). Texto sem número → ()."""
    return tuple(int(n) for n in re.findall(r"\d+", texto or "")[:4])


def _limpar_env() -> dict[str, str]:
    """Variáveis internas do PyInstaller não podem vazar para outro programa empacotado."""
    return {k: v for k, v in os.environ.items() if not k.startswith("_PYI") and k != "_MEIPASS2"}


class _RedirecionamentoSeguro(urllib.request.HTTPRedirectHandler):
    def __init__(self, validar) -> None:
        self._validar = validar

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401, ANN001
        self._validar(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass
class AtualizadorInstalador:
    versao_atual: str
    pid: int = 0
    pasta_temp: Path = field(default_factory=lambda: Path(os.environ.get("TEMP", ".")) / "SorteiosAzevedo-atualizacao")
    url_api: str = URL_API
    hosts: tuple[str, ...] = HOSTS_DOWNLOAD
    permitir_local: bool = False  # só os testes ligam: aceita http://127.0.0.1
    timeout: int = 30
    _pronto: Path | None = None
    _release: dict[str, Any] | None = None

    # ------------------------------------------------------------- rede
    def _validar_url(self, url: str) -> None:
        p = urlsplit(url)
        if self.permitir_local and p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost"):
            return
        host = (p.hostname or "").lower()
        if p.scheme != "https" or (host not in self.hosts and host != urlsplit(self.url_api).hostname):
            raise ErroAtualizacao("O endereço de download não é do GitHub, então a atualização foi recusada por segurança.")

    def _abrir(self, url: str, aceita: str = "*/*"):
        self._validar_url(url)
        req = urllib.request.Request(url, headers={"User-Agent": _AGENTE, "Accept": aceita})
        opener = urllib.request.build_opener(_RedirecionamentoSeguro(self._validar_url))
        try:
            return opener.open(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            log.warning("GitHub respondeu %s para %s", e.code, url)
            if e.code == 404:
                raise ErroAtualizacao("Ainda não há nenhuma versão publicada no GitHub para baixar.") from None
            if e.code in (403, 429):
                raise ErroAtualizacao("O GitHub limitou as consultas por agora. Tente de novo em alguns minutos.") from None
            raise ErroAtualizacao(f"O GitHub respondeu com erro {e.code}. Tente de novo mais tarde.") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            log.warning("Sem conexão com o GitHub: %s", e)
            raise ErroAtualizacao("Sem conexão com o GitHub. Confira a internet e tente de novo.") from None

    def _ultima_release(self) -> dict[str, Any]:
        with self._abrir(self.url_api, "application/vnd.github+json") as r:
            try:
                dados = json.loads(r.read(2_000_000).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                raise ErroAtualizacao("A resposta do GitHub veio num formato inesperado.") from None
        if not isinstance(dados, dict) or "tag_name" not in dados:
            raise ErroAtualizacao("A resposta do GitHub veio num formato inesperado.")
        return dados

    @staticmethod
    def _asset(release: dict[str, Any]) -> dict[str, Any] | None:
        for a in release.get("assets") or []:
            if isinstance(a, dict) and PADRAO_ASSET.match(str(a.get("name", ""))):
                return a
        return None

    @staticmethod
    def _novidades(release: dict[str, Any]) -> list[str]:
        linhas = []
        for l in str(release.get("body") or "").splitlines():
            m = re.match(r"^\s*[-*•]\s+(.*\S)", l)
            if m:
                linhas.append(re.sub(r"[*_`]", "", m.group(1)).strip())
        return linhas[:15] or ([str(release["name"])] if release.get("name") else [])

    # ------------------------------------------------------------ situação
    def suportado(self) -> tuple[bool, str]:
        return True, ""

    def verificar(self) -> dict[str, Any]:
        rel = self._ultima_release()
        nova, atual = versao_tupla(rel["tag_name"]), versao_tupla(self.versao_atual)
        atrasado = 1 if nova and nova > atual else 0
        asset = self._asset(rel)
        if atrasado and not asset:
            raise ErroAtualizacao("A versão nova foi publicada, mas sem o instalador anexado. Avise o TI.")
        self._release = rel
        return {
            "suportado": True, "modo": "instalador",
            "atual": {"commit": self.versao_atual, "titulo": "", "data": ""},
            "branch": "", "atrasado": atrasado, "a_frente": 0,
            "novidades": self._novidades(rel) if atrasado else [],
            "alteracoes_locais": 0,
            "mais_recente": ".".join(str(n) for n in nova),
            "tamanho_mb": round(int(asset.get("size", 0)) / 1_048_576, 1) if asset else 0,
        }

    # ------------------------------------------------------------- aplicar
    def aplicar(self) -> dict[str, Any]:
        s = self.verificar()
        if not s["atrasado"]:
            return {"atualizou": False, "de": self.versao_atual, "para": self.versao_atual, "novidades": [], "reiniciar": False}
        asset = self._asset(self._release or {})
        if asset is None:
            raise ErroAtualizacao("A versão nova foi publicada, mas sem o instalador anexado. Avise o TI.")
        self._pronto = self._baixar(asset)
        log.info("Instalador %s baixado (%s)", s["mais_recente"], self._pronto)
        return {"atualizou": True, "de": self.versao_atual, "para": s["mais_recente"], "novidades": s["novidades"], "reiniciar": True}

    def _baixar(self, asset: dict[str, Any]) -> Path:
        esperado = str(asset.get("digest") or "")
        if not esperado.lower().startswith("sha256:"):
            raise ErroAtualizacao("O GitHub não informou a assinatura (SHA-256) do instalador, então não dá para conferir o arquivo. Avise o TI.")
        esperado = esperado.split(":", 1)[1].lower()
        tamanho = int(asset.get("size") or 0)
        if not 0 < tamanho <= TAMANHO_MAXIMO:
            raise ErroAtualizacao("O instalador publicado tem um tamanho inválido.")
        url = str(asset.get("browser_download_url") or "")

        self.pasta_temp.mkdir(parents=True, exist_ok=True)
        for velho in self.pasta_temp.glob("*"):
            try:
                velho.unlink()
            except OSError:
                pass
        nome = re.sub(r"[^\w. -]", "_", str(asset["name"]))
        parcial, final = self.pasta_temp / (nome + ".part"), self.pasta_temp / nome
        h, lidos = hashlib.sha256(), 0
        try:
            with self._abrir(url) as r, open(parcial, "wb") as f:
                while True:
                    bloco = r.read(1 << 20)
                    if not bloco:
                        break
                    lidos += len(bloco)
                    if lidos > TAMANHO_MAXIMO:
                        raise ErroAtualizacao("O arquivo baixado é maior que o esperado e foi descartado.")
                    h.update(bloco)
                    f.write(bloco)
        except ErroAtualizacao:
            parcial.unlink(missing_ok=True)
            raise
        except (OSError, TimeoutError) as e:
            parcial.unlink(missing_ok=True)
            log.warning("Falha no download: %s", e)
            raise ErroAtualizacao("O download foi interrompido. Confira a internet e tente de novo.") from None
        if lidos != tamanho or h.hexdigest() != esperado:
            parcial.unlink(missing_ok=True)
            raise ErroAtualizacao("O arquivo baixado não confere com o publicado (incompleto ou alterado) e foi descartado.")
        parcial.replace(final)
        return final

    # ----------------------------------------------------------- reiniciar
    def reiniciar(self) -> None:
        """Roda o instalador novo em modo silencioso: ele espera este app fechar, atualiza e abre de novo."""
        if not self._pronto or not self._pronto.is_file():
            raise ErroAtualizacao("O instalador baixado não está mais disponível. Tente atualizar de novo.")
        subprocess.Popen(
            [str(self._pronto), "--silencioso", "--aguardar-pid", str(self.pid or os.getpid())],
            cwd=str(self._pronto.parent), env=_limpar_env(), creationflags=_SEPARADO, close_fds=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
