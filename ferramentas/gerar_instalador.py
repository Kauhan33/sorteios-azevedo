"""Gera o instalador do Sorteios Azevedo.

    .venv/Scripts/python.exe ferramentas/gerar_instalador.py            (programa + instalador)
    .venv/Scripts/python.exe ferramentas/gerar_instalador.py --so-app   (só o programa, para testar)

Etapas:
1. PyInstaller empacota o app (modo pasta): build/dist/Sorteios Azevedo/Sorteios Azevedo.exe
2. A pasta vira build/payload/app.zip
3. PyInstaller empacota o instalador (arquivo único) com o zip dentro:
   dist/Instalar Sorteios Azevedo <versão>.exe   ← é este arquivo que vai para o outro computador.
4. Apaga build/ (com --so-app, build/ fica para testar o programa).

Precisa do PyInstaller na .venv (requirements-dev.txt).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))
from sorteios import NOME_APP, __version__  # noqa: E402

BUILD = RAIZ / "build"
SAIDA = RAIZ / "dist"
ICONE = RAIZ / "app" / "assets" / "icone.ico"
EXCLUIR = ["tkinter", "_tkinter", "pytest", "PIL", "numpy", "unittest", "pydoc", "lib2to3"]

VERSAO_MODELO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=({v}, 0), prodvers=({v}, 0), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
      StringStruct('CompanyName', 'Azevedo Contábil'),
      StringStruct('FileDescription', '{desc}'),
      StringStruct('FileVersion', '{versao}'),
      StringStruct('InternalName', '{nome}'),
      StringStruct('OriginalFilename', '{nome}.exe'),
      StringStruct('ProductName', 'Sorteios Azevedo'),
      StringStruct('ProductVersion', '{versao}'),
      StringStruct('LegalCopyright', '© Azevedo Contábil')])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
"""


def arquivo_versao(nome: str, descricao: str) -> Path:
    partes = [int(p) for p in __version__.split(".")] + [0] * 3
    v = ", ".join(str(p) for p in partes[:3])
    destino = BUILD / f"versao_{nome.replace(' ', '_')}.txt"
    destino.write_text(VERSAO_MODELO.format(v=v, versao=__version__, nome=nome, desc=descricao), encoding="utf-8")
    return destino


def pyinstaller(*args: str) -> None:
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN",
           "--workpath", str(BUILD / "work"), "--specpath", str(BUILD), *args]
    print("->", " ".join(a for a in args if not a.startswith("--add-data"))[:160], flush=True)
    subprocess.run(cmd, check=True, cwd=RAIZ)


def gerar_app() -> Path:
    dist = BUILD / "dist"
    pyinstaller(
        str(RAIZ / "app" / "main.py"),
        "--name", NOME_APP, "--windowed", "--onedir", "--clean",
        "--icon", str(ICONE),
        "--version-file", str(arquivo_versao(NOME_APP, "Sorteios Azevedo")),
        "--distpath", str(dist),
        "--paths", str(RAIZ / "app"),
        "--add-data", f"{RAIZ / 'app' / 'ui'};ui",
        "--add-data", f"{RAIZ / 'app' / 'assets'};assets",
        "--add-data", f"{RAIZ / 'temas'};temas",
        *[a for m in EXCLUIR for a in ("--exclude-module", m)],
    )
    pasta = dist / NOME_APP
    if not (pasta / f"{NOME_APP}.exe").is_file():
        raise SystemExit("Falha: executável do app não foi gerado.")
    return pasta


def compactar(pasta: Path) -> Path:
    payload = BUILD / "payload"
    payload.mkdir(parents=True, exist_ok=True)
    zipado = payload / "app.zip"
    with zipfile.ZipFile(zipado, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arq in sorted(pasta.rglob("*")):
            if arq.is_file():
                z.write(arq, arq.relative_to(pasta))
    (payload / "versao.txt").write_text(__version__, encoding="utf-8")
    print(f"pacote: {zipado.stat().st_size / 1e6:.1f} MB", flush=True)
    return zipado


def gerar_instalador(zipado: Path) -> Path:
    nome = f"Instalar Sorteios Azevedo {__version__}"
    pyinstaller(
        str(RAIZ / "instalador" / "instalador.py"),
        "--name", nome, "--windowed", "--onefile",
        "--icon", str(ICONE),
        "--version-file", str(arquivo_versao(nome, "Instalador do Sorteios Azevedo")),
        "--distpath", str(SAIDA),
        "--paths", str(RAIZ / "app"),
        "--add-data", f"{zipado};.",
        "--add-data", f"{BUILD / 'payload' / 'versao.txt'};.",
        "--add-data", f"{RAIZ / 'instalador' / 'tela.html'};.",
        "--add-data", f"{RAIZ / 'app' / 'ui' / 'assets' / 'logo-branca.png'};.",
        "--add-data", f"{ICONE};.",
        *[a for m in EXCLUIR for a in ("--exclude-module", m)],
        "--exclude-module", "openpyxl", "--exclude-module", "pydantic",
    )
    exe = SAIDA / f"{nome}.exe"
    print(f"\nINSTALADOR: {exe}  ({exe.stat().st_size / 1e6:.1f} MB)", flush=True)
    return exe


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--so-app", action="store_true")
    args = ap.parse_args()
    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir(parents=True)
    pasta = gerar_app()
    print(f"app: {pasta}", flush=True)
    if not args.so_app:
        gerar_instalador(compactar(pasta))
        # Intermediários (~100 MB) não precisam ficar na pasta (que tem backup diário): só o instalador em dist/.
        shutil.rmtree(BUILD, ignore_errors=True)


if __name__ == "__main__":
    main()
