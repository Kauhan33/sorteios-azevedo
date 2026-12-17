"""Comprovante do resultado de um sorteio, em PDF, com a marca da Azevedo: ganhadores, prêmio e os dados para conferir."""
from __future__ import annotations

import html
from datetime import datetime
from typing import Any

from ..dominio.modelos import Sorteio
from .pdf_lista import chave_alfabetica, pagina


class _Pessoa:
    def __init__(self, dados: dict[str, Any]) -> None:
        self.numero, self.nome = dados["numero"], dados["nome"]


def data_hora(iso: str) -> str:
    return f"{datetime.fromisoformat(iso):%d/%m/%Y às %H:%M}"


def montar_html(sorteio: Sorteio, elegiveis: list[dict[str, Any]], integro: bool, logo: bytes | None,
                incluir_concorrentes: bool = False, agora_txt: str | None = None) -> str:
    """``integro`` é o resultado de refazer o sorteio com a semente e a lista gravadas."""
    e = html.escape
    titulo = sorteio.titulo or "Sorteio"
    varios = len(sorteio.ganhadores) > 1

    vencedores = "".join(
        f'<div class="vencedor"><span class="n">{g.numero}</span><div>'
        f'<b>{e(g.nome)}</b>' + (f'<strong>{e(g.premio)}</strong>' if g.premio else '')
        + f'<small>{e(" · ".join(p for p in (f"{g.ordem}º sorteado" if varios else "", g.detalhe) if p))}</small></div></div>'
        for g in sorteio.ganhadores)
    fichas = [("Data do sorteio", data_hora(sorteio.realizado_em)), ("Lista", sorteio.lista_nome),
              ("Concorrentes", str(sorteio.total_elegiveis)), ("Sorteados", str(len(sorteio.ganhadores)))]
    fichas_html = "".join(f'<div class="ficha"><small>{e(r)}</small><b>{e(v)}</b></div>' for r, v in fichas)
    selo = ('<div class="selo">✓ Conferido: refazendo o sorteio com os dados gravados, o resultado é o mesmo.</div>' if integro else
            '<div class="selo falha">Atenção: o cálculo refeito não bate com o registro. Procure o TI antes de divulgar.</div>')

    # sem o nome: o comprovante vai para os participantes
    refeito = ""
    if sorteio.anulados:
        quem = ", ".join((f"{a.ordem}º sorteado, " if varios else "") + f"nº {a.numero}" for a in sorteio.anulados)
        refeito = ('<p>Houve novo sorteio porque o primeiro nome não pôde levar (' + e(quem) + '). Cada um usou uma semente nova: '
                   + " ".join(f'<span class="codigo">{e(a.semente)}</span>' for a in sorteio.anulados) + "</p>")

    concorrentes = ""
    if incluir_concorrentes:
        linhas = "".join(f'<tr><td class="num">{p.numero}</td><td>{e(p.nome)}</td></tr>'
                         for p in sorted(map(_Pessoa, elegiveis), key=chave_alfabetica))
        concorrentes = ('<section class="concorrentes"><h2>Quem concorreu, em ordem alfabética</h2>'
                        f'<table><thead><tr><th class="num">Nº</th><th>Nome</th></tr></thead><tbody>{linhas}</tbody></table></section>')

    corpo = f"""<h1>{e(titulo)}</h1>
<div class="sub">Comprovante do resultado do sorteio</div>
<div class="vencedores">{vencedores}</div>
<div class="fichas">{fichas_html}</div>
{selo}
<section class="como"><h2>Como conferir</h2>
<p>O resultado sai de uma semente gerada pelo gerador criptográfico do Windows, aplicada à lista de concorrentes (embaralhamento
Fisher-Yates com HMAC-SHA256). Com a mesma semente e a mesma lista, o resultado é sempre o mesmo; o botão Verificar, no
Histórico do app, refaz essa conta.</p>
<p>Semente: <span class="codigo">{e(sorteio.semente)}</span></p>
<p>Impressão digital (SHA-256) da lista: <span class="codigo">{e(sorteio.impressao)}</span></p>{refeito}</section>
{concorrentes}"""
    return pagina(f"Comprovante - {titulo}", corpo, logo, agora_txt)
