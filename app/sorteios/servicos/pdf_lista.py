"""PDF da lista de participantes, com a marca da Azevedo, para cada pessoa conferir o seu número antes do sorteio.

A página é montada em HTML e convertida em PDF pelo Microsoft Edge em modo invisível (o Edge já vem no Windows),
sem depender de biblioteca de PDF. Os nomes saem em ordem alfabética (sem diferenciar acento e maiúscula).
"""
from __future__ import annotations

import base64
import html
import logging
import os
import shutil
import subprocess
import tempfile
import time
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..dominio.modelos import ErroNegocio, Lista, Participante, PedidoPdfLista
from ..infra.banco import Banco
from ..infra.repositorios import Ajustes

log = logging.getLogger(__name__)

BORDO, OURO = "#7A1232", "#C9A24A"
RECADO_PADRAO = "Confira o seu número. É ele que vai aparecer na roleta na hora do sorteio."
_SEMANA = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
_SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def chave_alfabetica(p: Participante) -> tuple[str, int]:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", p.nome) if not unicodedata.combining(c))
    return " ".join(sem_acento.casefold().split()), p.numero


def data_por_extenso(iso: str) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    return f"{d:%d/%m/%Y} ({_SEMANA[d.weekday()]})"


def participantes_do_pdf(lista: Lista, sem_ganhadores: bool) -> list[Participante]:
    pessoas = [p for p in lista.participantes if not (sem_ganhadores and p.ja_ganhou)]
    return sorted(pessoas, key=chave_alfabetica)


def montar_html(lista: Lista, opcoes: PedidoPdfLista, logo: bytes | None, agora_txt: str | None = None) -> str:
    """Tudo que veio do usuário é escapado; a página não tem script."""
    e = html.escape
    pessoas = participantes_do_pdf(lista, opcoes.sem_ganhadores)
    if not pessoas:
        raise ErroNegocio("Não há ninguém para colocar no PDF. Adicione participantes à lista.")
    premios = [l.strip() for l in opcoes.premios.splitlines() if l.strip()]
    detalhe = opcoes.mostrar_detalhe and any(p.detalhe for p in pessoas)
    fichas = [("Data do sorteio", data_por_extenso(opcoes.data)), ("Horário", opcoes.horario), ("Local", opcoes.local),
              ("Participantes", str(len(pessoas)))]
    if premios:
        fichas.append(("Prêmios", str(len(premios))))
    fichas_html = "".join(f'<div class="ficha"><small>{e(r)}</small><b>{e(v)}</b></div>' for r, v in fichas if v)

    premios_html = ""
    if premios:
        itens = "".join(f"<li>{e(p)}</li>" for p in premios)
        premios_html = f'<section class="premios"><h2>O que será sorteado</h2><ul class="{"um" if len(premios) == 1 else ""}">{itens}</ul></section>'
    recado_html = f'<p class="recado">{"<br>".join(e(l) for l in opcoes.recado.splitlines())}</p>' if opcoes.recado.strip() else ""

    linhas = "".join(
        f'<tr><td class="num">{p.numero}</td><td>{e(p.nome)}</td>' + (f'<td class="det">{e(p.detalhe)}</td>' if detalhe else "") + "</tr>"
        for p in pessoas)
    como = ""
    if opcoes.explicar:
        como = ('<section class="como"><h2>Como funciona o sorteio</h2><p>O sorteio é feito pelo aplicativo Sorteios Azevedo. '
                "Cada número desta lista tem a mesma chance, o resultado é escolhido por um gerador aleatório do computador "
                "(ninguém escolhe quem ganha) e fica registrado com um código de verificação, que permite conferir depois "
                "que nada foi alterado.</p></section>")

    corpo = f"""<h1>{e(opcoes.titulo)}</h1>
<div class="sub">Lista de participantes e seus números · em ordem alfabética</div>
{premios_html}
<div class="fichas">{fichas_html}</div>
{recado_html}
<table><thead><tr><th class="num">Nº</th><th>Nome</th>{'<th>Setor / detalhe</th>' if detalhe else ''}</tr></thead>
<tbody>{linhas}</tbody></table>
{como}"""
    return pagina(opcoes.titulo, corpo, logo, agora_txt)


def pagina(titulo: str, corpo: str, logo: bytes | None, agora_txt: str | None = None) -> str:
    """Moldura dos PDFs do app: A4, marca no topo, rodapé com data e número da página. O corpo já vem escapado."""
    agora_txt = agora_txt or f"{datetime.now():%d/%m/%Y às %H:%M}"
    cabecalho = (f'<img src="data:image/png;base64,{base64.b64encode(logo).decode()}" alt="Azevedo Contábil">'
                 if logo else '<b class="sem-logo">Azevedo Contábil</b>')
    return f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>{html.escape(titulo)}</title>
<style>
@page {{ size: A4; margin: 12mm 12mm 17mm;
  @bottom-left {{ content: "Azevedo Contábil · Sorteios"; font: 8pt "Segoe UI", Arial, sans-serif; color: #8a7d81; }}
  @bottom-center {{ content: "Gerado em {agora_txt}"; font: 8pt "Segoe UI", Arial, sans-serif; color: #8a7d81; }}
  @bottom-right {{ content: "Página " counter(page) " de " counter(pages); font: 8pt "Segoe UI", Arial, sans-serif; color: #8a7d81; }} }}
* {{ box-sizing: border-box; margin: 0; padding: 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
body {{ font-family: "Segoe UI", Arial, sans-serif; color: #1e191b; font-size: 10.5pt; }}
header {{ background: {BORDO}; border-bottom: 3px solid {OURO}; border-radius: 10px 10px 0 0; text-align: center; padding: 14px 20px 12px; }}
header img {{ width: 150px; }}
.sem-logo {{ color: #fff; font-size: 20pt; }}
h1 {{ text-align: center; color: {BORDO}; font-size: 22pt; line-height: 1.2; margin: 14px 0 2px; overflow-wrap: anywhere; }}
.sub {{ text-align: center; color: #5d5558; margin-bottom: 12px; }}
h2 {{ font-size: 8pt; letter-spacing: .18em; text-transform: uppercase; color: #7a5a10; margin-bottom: 5px; }}
.premios {{ background: #FBF4E1; border: 1px solid #EFDDAA; border-radius: 10px; padding: 10px 16px; text-align: center; margin-bottom: 10px; break-inside: avoid; }}
.premios ul {{ list-style: none; font-size: 13pt; font-weight: 600; color: {BORDO}; line-height: 1.45; overflow-wrap: anywhere; }}
.premios ul.um {{ font-size: 17pt; }}
.fichas {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }}
.ficha {{ flex: 1 1 100px; border: 1px solid #e6dcdf; border-radius: 8px; padding: 6px 10px; }}
.ficha small {{ display: block; font-size: 7.5pt; text-transform: uppercase; letter-spacing: .1em; color: #8a7d81; }}
.ficha b {{ font-size: 10.5pt; overflow-wrap: anywhere; }}
.recado {{ text-align: center; margin: 4px 10px 12px; overflow-wrap: anywhere; }}
table {{ width: 100%; border-collapse: collapse; }}
thead {{ display: table-header-group; }}
th {{ background: {BORDO}; color: #fff; text-align: left; font-size: 8.5pt; letter-spacing: .12em; text-transform: uppercase; padding: 6px 10px; }}
td {{ padding: 4.5px 10px; border-bottom: 1px solid #ece4e6; overflow-wrap: anywhere; }}
tbody tr {{ break-inside: avoid; }}
tbody tr:nth-child(even) td {{ background: #faf6f7; }}
.num {{ width: 66px; text-align: center; font-weight: 700; font-size: 13pt; color: {BORDO}; }}
th.num {{ color: #fff; font-size: 8.5pt; }}
.det {{ color: #5d5558; width: 34%; }}
.como {{ margin-top: 14px; border-top: 2px solid {OURO}; padding-top: 8px; font-size: 9pt; color: #5d5558; break-inside: avoid; }}
.vencedores {{ margin-bottom: 12px; }}
.vencedor {{ display: flex; align-items: center; gap: 16px; background: #FBF4E1; border: 1px solid #EFDDAA; border-radius: 10px; padding: 10px 18px; margin-bottom: 6px; break-inside: avoid; }}
.vencedor .n {{ font-size: 24pt; font-weight: 700; color: {BORDO}; min-width: 64px; text-align: center; }}
.vencedor b {{ display: block; font-size: 16pt; color: #1e191b; overflow-wrap: anywhere; }}
.vencedor strong {{ display: block; color: {BORDO}; overflow-wrap: anywhere; }}
.vencedor small {{ display: block; color: #5d5558; }}
.selo {{ text-align: center; border-radius: 8px; padding: 7px 12px; margin-bottom: 12px; font-weight: 600; background: #EAF6EE; border: 1px solid #BFE3CB; color: #1D6B3A; break-inside: avoid; }}
.selo.falha {{ background: #FDECEC; border-color: #F2BDBD; color: #9B1C1C; }}
.codigo {{ font-family: Consolas, "Courier New", monospace; font-size: 8pt; overflow-wrap: anywhere; color: #1e191b; }}
.concorrentes {{ margin-top: 14px; }}
</style></head><body>
<header>{cabecalho}</header>
{corpo}
</body></html>"""


# ------------------------------------------------------------------ Edge → PDF
def achar_edge() -> str | None:
    achado = shutil.which("msedge")
    if achado:
        return achado
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            exe = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if exe.is_file():
                return str(exe)
    return None


def html_para_pdf(pagina: str, destino: Path, limite_s: int = 90) -> Path:
    edge = achar_edge()
    if not edge:
        raise ErroNegocio("Não encontrei o Microsoft Edge neste computador, e é ele que gera o PDF.")
    with tempfile.TemporaryDirectory(prefix="sorteios-pdf-", ignore_cleanup_errors=True) as pasta:
        origem, saida = Path(pasta) / "lista.html", Path(pasta) / "lista.pdf"
        origem.write_text(pagina, encoding="utf-8")
        try:
            r = subprocess.run(
                [edge, "--headless=new", "--disable-gpu", "--disable-extensions", "--no-first-run",
                 f"--user-data-dir={Path(pasta) / 'perfil'}", "--no-pdf-header-footer",
                 f"--print-to-pdf={saida}", origem.as_uri()],
                capture_output=True, timeout=limite_s, creationflags=_SEM_JANELA, stdin=subprocess.DEVNULL,
            )
        except (subprocess.TimeoutExpired, OSError) as e:
            log.warning("Edge não gerou o PDF: %s", e)
            raise ErroNegocio("O Microsoft Edge não conseguiu gerar o PDF. Tente de novo.") from None
        fim = time.monotonic() + 15
        while not (saida.is_file() and saida.stat().st_size) and time.monotonic() < fim:
            time.sleep(0.2)
        if not saida.is_file() or saida.read_bytes()[:4] != b"%PDF":
            log.warning("Edge terminou (%s) sem PDF: %s", r.returncode, r.stderr[-600:])
            raise ErroNegocio("O Microsoft Edge não conseguiu gerar o PDF. Tente de novo.")
        shutil.copyfile(saida, destino)  # PermissionError aqui = PDF de destino aberto em outro programa
    return destino


# ------------------------------------------------------------------ opções lembradas
def _chave(lista_id: int) -> str:
    return f"pdf_lista:{lista_id}"


def opcoes_salvas(banco: Banco, lista: Lista) -> dict[str, Any]:
    """O que o formulário mostra: o que foi usado da última vez nesta lista, ou o padrão."""
    padrao = {
        "titulo": lista.nome, "premios": "", "data": "", "horario": "", "local": "", "recado": RECADO_PADRAO,
        "mostrar_detalhe": any(p.detalhe for p in lista.participantes), "explicar": True, "sem_ganhadores": False,
    }
    with banco.leitura() as con:
        salvo = Ajustes.ler(con).get(_chave(lista.id))
    if isinstance(salvo, dict):
        padrao.update({k: v for k, v in salvo.items() if k in padrao})
    if lista.premios:  # o que está cadastrado na lista vale mais que o último PDF
        padrao["premios"] = lista.premios
    return padrao


def lembrar(banco: Banco, opcoes: PedidoPdfLista) -> None:
    with banco.transacao() as con:
        Ajustes.gravar(con, {_chave(opcoes.lista_id): opcoes.model_dump(exclude={"lista_id"})})
