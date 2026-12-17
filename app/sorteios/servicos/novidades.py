"""Aviso "o que mudou", mostrado uma vez na primeira abertura depois de atualizar.

Ao publicar uma versão, acrescente aqui o que a pessoa vai notar. A chave é a mesma de ``__version__``.
"""
from __future__ import annotations

from typing import Any

from ..infra.banco import Banco
from ..infra.repositorios import Ajustes

_CHAVE = "versao_vista"

NOVIDADES: dict[str, list[str]] = {
    "1.6.0": [
        "Sortear de novo: com o ganhador na tela, troque só ele se a pessoa não puder ganhar. Os outros ficam como estão.",
        "A troca fica registrada no Histórico, na planilha e no comprovante, e o botão Verificar continua conferindo o sorteio.",
    ],
    "1.5.0": [
        "Prêmios na própria lista (opcional): em Listas, clique em Definir prêmios. No sorteio eles já vêm marcados, um ganhador para cada.",
        "A contagem do 2º ganhador em diante agora é ajustável (antes era sempre de 3 segundos).",
        "No palco, o texto não fica mais por cima da lista quando há muitos ganhadores.",
    ],
    "1.4.1": [
        "Sorteio com vários ganhadores: os nomes que giram na tela mudam a cada ganhador, sem repetir quem já saiu.",
    ],
    "1.4.0": [
        "Tema de Natal, com neve no palco. Em dezembro ele entra sozinho (dá para trocar em Temas e ajustes).",
        "Comprovante do resultado em PDF, no Histórico: ganhadores, prêmio, data e os dados para conferir.",
        "Este aviso: depois de cada atualização, o app conta o que mudou.",
    ],
}


def _ordem(versao: str) -> tuple[int, ...]:
    return tuple(int(n) for n in versao.split(".") if n.isdigit())


def pendentes(banco: Banco, versao: str) -> dict[str, Any] | None:
    """O que ainda não foi mostrado. Instalação nova (banco vazio) não recebe aviso."""
    with banco.leitura() as con:
        visto = Ajustes.ler(con).get(_CHAVE)
        em_uso = any(con.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in ("lista", "sorteio", "amigo_grupo", "ajuste"))
    if visto == versao:
        return None
    # sem nada marcado e já em uso = vem de antes deste aviso existir, então não viu nenhum
    desde = _ordem(str(visto)) if visto else (() if em_uso else _ordem(versao))
    novas = sorted((v for v in NOVIDADES if desde < _ordem(v) <= _ordem(versao)), key=_ordem, reverse=True)
    if not novas:
        marcar_vistas(banco, versao)
        return None
    return {"versao": versao, "itens": [item for v in novas for item in NOVIDADES[v]]}


def marcar_vistas(banco: Banco, versao: str) -> None:
    with banco.transacao() as con:
        Ajustes.gravar(con, {_CHAVE: versao})
