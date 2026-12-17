"""Importação (Excel/CSV) e exportação (Excel) com o visual da Azevedo."""
from __future__ import annotations

import csv
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from ..dominio.modelos import ErroNegocio, Lista, Sorteio, email_valido
from .amigo import LinhaAmigo
from .listas import LinhaEntrada

BORDO = "7A1232"
CINZA = "707070"
CLARO = "F3EEF0"

_CHAVES = {
    "numero": {"numero", "n", "no", "num", "nº", "n°", "#", "cupom", "senha"},
    "nome": {"nome", "participante", "colaborador", "cliente", "pessoa", "nome completo"},
    "detalhe": {"detalhe", "setor", "empresa", "departamento", "cargo", "area", "observacao", "obs"},
}
_CHAVES_AMIGO = {
    "nome": _CHAVES["nome"] | {"funcionario", "nome do colaborador", "nome do participante"},
    "setor": {"setor", "departamento", "area", "equipe", "empresa", "cargo", "unidade"},
    "email": {"email", "e-mail", "e mail", "mail", "correio", "email corporativo", "endereco de email", "endereco de e-mail"},
}


def _normaliza(texto: object) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def _linhas_do_arquivo(caminho: Path) -> list[list[str]]:
    ext = caminho.suffix.lower()
    if ext in {".xlsx", ".xlsm"}:
        wb = load_workbook(caminho, read_only=True, data_only=True)
        try:
            ws = wb.worksheets[0]
            return [["" if c is None else str(c).strip() for c in linha] for linha in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    if ext in {".csv", ".txt"}:
        bruto = caminho.read_bytes()
        for cod in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                texto = bruto.decode(cod)
                break
            except UnicodeDecodeError:
                continue
        try:
            dialeto = csv.Sniffer().sniff(texto[:4096], delimiters=";,\t|") if texto.strip() else csv.excel
        except csv.Error:  # uma coluna só (lista apenas com os nomes): não há separador para adivinhar
            class dialeto(csv.excel):
                delimiter = ";"
        return [[c.strip() for c in linha] for linha in csv.reader(texto.splitlines(), dialeto)]
    raise ErroNegocio("Formato não suportado. Use .xlsx ou .csv.")


def _numero(valor: str) -> int | None:
    v = valor.strip().removesuffix(".0")
    return int(v) if v.isdigit() and 0 < int(v) <= 999_999 else None


def ler_participantes(caminho: str | Path) -> list[LinhaEntrada | str]:
    """Lê uma planilha e devolve entradas. Detecta cabeçalho (Nome, Número,
    Setor...) e, sem cabeçalho, deduz: 1ª coluna numérica = número."""
    caminho = Path(caminho)
    linhas = [l for l in _linhas_do_arquivo(caminho) if any(c for c in l)]
    if not linhas:
        raise ErroNegocio("A planilha está vazia.")

    cab = [_normaliza(c) for c in linhas[0]]
    mapa = {campo: next((i for i, c in enumerate(cab) if c in nomes), None) for campo, nomes in _CHAVES.items()}
    if mapa["nome"] is not None:
        corpo = linhas[1:]
    else:
        corpo = linhas
        primeira_numerica = all(_numero(l[0]) is not None for l in corpo[:20] if l and l[0])
        mapa = {"numero": 0, "nome": 1, "detalhe": 2} if primeira_numerica else {"numero": None, "nome": 0, "detalhe": 1}

    def celula(linha: list[str], campo: str) -> str:
        i = mapa[campo]
        return linha[i] if i is not None and i < len(linha) else ""

    saida: list[LinhaEntrada | str] = []
    for linha in corpo:
        nome = celula(linha, "nome")
        if not nome:
            saida.append(" | ".join(linha))
            continue
        saida.append(
            LinhaEntrada(nome=nome[:120], detalhe=celula(linha, "detalhe")[:120], numero=_numero(celula(linha, "numero")))
        )
    return saida


def ler_amigos(caminho: str | Path) -> list[LinhaAmigo | str]:
    """Planilha do amigo secreto: colunas Nome, Setor e E-mail (cabeçalho detectado).
    Sem cabeçalho: a coluna que tem ``@`` é o e-mail, a 1ª é o nome e a seguinte o setor."""
    linhas = [l for l in _linhas_do_arquivo(Path(caminho)) if any(c for c in l)]
    if not linhas:
        raise ErroNegocio("A planilha está vazia.")
    cab = [_normaliza(c) for c in linhas[0]]
    mapa = {campo: next((i for i, c in enumerate(cab) if c in nomes), None) for campo, nomes in _CHAVES_AMIGO.items()}
    if mapa["nome"] is not None:
        corpo = linhas[1:]
    else:
        corpo = linhas
        col_email = next((i for i in range(max(len(l) for l in corpo)) if any("@" in (l[i] if i < len(l) else "") for l in corpo)), None)
        resto = [i for i in range(max(len(l) for l in corpo)) if i != col_email]
        mapa = {"nome": resto[0] if resto else 0, "setor": resto[1] if len(resto) > 1 else None, "email": col_email}

    def celula(linha: list[str], campo: str) -> str:
        i = mapa[campo]
        return linha[i].strip() if i is not None and i < len(linha) else ""

    saida: list[LinhaAmigo | str] = []
    for linha in corpo:
        nome, email = celula(linha, "nome"), celula(linha, "email")
        if not nome or (email and not email_valido(email)):
            saida.append(" | ".join(c for c in linha if c))
            continue
        saida.append(LinhaAmigo(nome=nome[:120], setor=celula(linha, "setor")[:120], email=email))
    return saida


# ------------------------------------------------------------------ exportar
def _estilo_cabecalho(ws, colunas: list[tuple[str, int]], titulo: str, subtitulo: str) -> int:
    fino = Side(style="thin", color="D9D0D3")
    ws.sheet_view.showGridLines = False
    ws["A1"] = titulo
    ws["A1"].font = Font(name="Segoe UI Semibold", size=16, color=BORDO)
    ws["A2"] = subtitulo
    ws["A2"].font = Font(name="Segoe UI", size=10, color=CINZA)
    linha = 4
    for i, (nome, largura) in enumerate(colunas, start=1):
        c = ws.cell(row=linha, column=i, value=nome)
        c.font = Font(name="Segoe UI Semibold", color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=BORDO)
        c.alignment = Alignment(vertical="center", horizontal="left", indent=1)
        c.border = Border(bottom=fino)
        ws.column_dimensions[get_column_letter(i)].width = largura
    ws.row_dimensions[linha].height = 24
    ws.freeze_panes = ws.cell(row=linha + 1, column=1)
    return linha


def _zebra(ws, primeira: int, ultima: int, ncols: int) -> None:
    for r in range(primeira, ultima + 1):
        for c in range(1, ncols + 1):
            cel = ws.cell(row=r, column=c)
            cel.font = Font(name="Segoe UI", size=10)
            cel.alignment = Alignment(vertical="center", indent=1)
            if (r - primeira) % 2:
                cel.fill = PatternFill("solid", fgColor=CLARO)


def exportar_lista(lista: Lista, destino: str | Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Participantes"
    cab = _estilo_cabecalho(
        ws,
        [("Número", 12), ("Nome", 42), ("Detalhe", 30), ("Já sorteado", 14)],
        f"Lista de sorteio — {lista.nome}",
        f"Azevedo Contábil · {lista.total} participante(s) · exportado em {datetime.now():%d/%m/%Y %H:%M}",
    )
    for i, p in enumerate(lista.participantes, start=cab + 1):
        ws.cell(row=i, column=1, value=p.numero)
        ws.cell(row=i, column=2, value=p.nome)
        ws.cell(row=i, column=3, value=p.detalhe)
        ws.cell(row=i, column=4, value="Sim" if p.ja_ganhou else "")
    _zebra(ws, cab + 1, cab + len(lista.participantes), 4)
    if lista.participantes:
        ws.auto_filter.ref = f"A{cab}:D{cab + len(lista.participantes)}"
    destino = Path(destino)
    wb.save(destino)
    return destino


def exportar_historico(sorteios: list[Sorteio], destino: str | Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sorteios"
    cab = _estilo_cabecalho(
        ws,
        [("Sorteio", 10), ("Data", 18), ("Lista", 28), ("Prêmio", 28), ("Ordem", 8),
         ("Número", 10), ("Ganhador", 36), ("Detalhe", 24), ("Elegíveis", 11), ("Semente (auditoria)", 70), ("Sorteado de novo (não levou)", 40)],
        "Histórico de sorteios",
        f"Azevedo Contábil · exportado em {datetime.now():%d/%m/%Y %H:%M}",
    )
    r = cab
    for s in sorteios:
        for g in s.ganhadores:
            r += 1
            data = datetime.fromisoformat(s.realizado_em).strftime("%d/%m/%Y %H:%M")
            for c, v in enumerate(
                [s.id, data, s.lista_nome, g.premio or s.titulo, g.ordem, g.numero, g.nome, g.detalhe, s.total_elegiveis, s.semente,
                 "; ".join(f"{a.nome} (nº {a.numero})" for a in s.anulados if a.ordem == g.ordem)],
                start=1,
            ):
                ws.cell(row=r, column=c, value=v)
    _zebra(ws, cab + 1, r, 11)
    if r > cab:
        ws.auto_filter.ref = f"A{cab}:K{r}"
    destino = Path(destino)
    wb.save(destino)
    return destino


def nome_arquivo(base: str) -> str:
    limpo = re.sub(r'[\\/:*?"<>|]+', " ", base).strip()
    return f"{limpo} - {datetime.now():%Y-%m-%d %H%M}.xlsx"
