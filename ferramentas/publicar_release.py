r"""Publica o instalador da versão atual como release no GitHub (é de lá que o botão "Atualizar app" da versão instalada baixa).

    .venv\Scripts\\python.exe ferramentas\publicar_release.py              # só mostra o que faria (nada é publicado)
    .venv\Scripts\\python.exe ferramentas\publicar_release.py --publicar   # cria a tag e a release, públicas

Pré-requisitos (o script confere e para se faltar algo):
- versão em app/sorteios/__init__.py já commitada e enviada (push) ao GitHub;
- instalador dessa versão gerado (ferramentas/gerar_instalador.py) em dist\;
- `gh` instalado e logado.
As notas da release são os títulos dos commits desde a release anterior (o app mostra até 6 ao atualizar);
use --notas "texto" (uma linha por novidade, começando com "- ") para escrever à mão.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
from sorteios import __version__  # noqa: E402
from sorteios.desktop.atualizacao_instalador import REPO, _AGENTE  # noqa: E402,F401


def rodar(*cmd: str, check: bool = True) -> str:
    r = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        sys.exit(f"Falhou: {' '.join(cmd)}\n{(r.stderr or r.stdout).strip()}")
    return r.stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--publicar", action="store_true", help="de fato cria a release (sem isso, só mostra o plano)")
    ap.add_argument("--notas", help='novidades, uma por linha, cada uma começando com "- "')
    a = ap.parse_args()

    tag = f"v{__version__}"
    exe = RAIZ / "dist" / f"Instalar Sorteios Azevedo {__version__}.exe"
    if not exe.is_file():
        sys.exit(f"Não achei o instalador: {exe}\nGere com: .venv\\Scripts\\python.exe ferramentas\\gerar_instalador.py")
    if rodar("git", "status", "--porcelain", "--untracked-files=no"):
        sys.exit("Há alterações sem commit. Faça o commit e o push antes de publicar.")
    rodar("git", "fetch", "--quiet", "origin", "main")
    if rodar("git", "rev-list", "--count", "origin/main..HEAD") != "0":
        sys.exit("Há commits que ainda não foram enviados ao GitHub (push). Envie antes de publicar.")
    if rodar("gh", "release", "view", tag, "--repo", REPO, check=False):
        sys.exit(f"A release {tag} já existe no GitHub. Suba a versão em app/sorteios/__init__.py para publicar outra.")

    anterior = rodar("git", "describe", "--tags", "--abbrev=0", "HEAD", check=False)
    log = rodar("git", "log", "--format=- %s", *( [f"{anterior}..HEAD"] if anterior else ["-n", "10"] ))
    notas = a.notas or log or f"- Versão {__version__}"
    sha = hashlib.sha256(exe.read_bytes()).hexdigest()

    print(f"Repositório : https://github.com/{REPO}  (PÚBLICO)")
    print(f"Tag/release : {tag}  em {rodar('git', 'rev-parse', '--short', 'HEAD')}")
    print(f"Arquivo     : {exe.name}  ({exe.stat().st_size / 1_048_576:.1f} MB)  sha256 {sha[:16]}…")
    print("Notas:\n" + "\n".join("  " + l for l in notas.splitlines()))
    if not a.publicar:
        print("\n(Nada foi publicado. Rode de novo com --publicar para criar a release.)")
        return 0

    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(notas)
    rodar("gh", "release", "create", tag, str(exe), "--repo", REPO, "--target", "main",
          "--title", f"Sorteios Azevedo {__version__}", "--notes-file", f.name)
    Path(f.name).unlink(missing_ok=True)

    info = json.loads(rodar("gh", "api", f"repos/{REPO}/releases/tags/{tag}"))
    ativo = (info.get("assets") or [None])[0]
    print(f"\nPublicada: {info['html_url']}")
    if not ativo or ativo.get("digest") != f"sha256:{sha}":
        print("ATENÇÃO: o hash que o GitHub informa não confere com o arquivo local. O botão Atualizar vai recusar o download.")
        return 1
    print("Conferido: o GitHub informa o mesmo SHA-256 do arquivo (é isso que o app verifica ao baixar).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
