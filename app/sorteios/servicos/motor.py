"""Motor de sorteio auditável.

Como funciona
-------------
1. A semente é gerada pelo gerador criptográfico do sistema (``secrets``):
   256 bits imprevisíveis, nem quem opera o app consegue escolher o resultado.
2. A lista de elegíveis é ordenada pelo número e resumida numa impressão
   digital SHA-256 — qualquer mudança na lista muda a impressão.
3. Os ganhadores saem de um embaralhamento Fisher-Yates parcial, em que cada
   índice vem de HMAC-SHA256(semente, posição), com amostragem por rejeição
   (sem viés de módulo).

Semente + lista de elegíveis gravadas permitem refazer o sorteio e provar que o
resultado é o mesmo. O algoritmo não depende do ``random`` do Python, então a
verificação vale em qualquer versão ou linguagem.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Sequence
from typing import Any, TypeVar

T = TypeVar("T")

_ESPACO = 1 << 256


def nova_semente() -> str:
    return secrets.token_hex(32)


def impressao_digital(elegiveis: Sequence[dict[str, Any]]) -> str:
    conteudo = "\n".join(f"{e['numero']}|{e['nome']}" for e in sorted(elegiveis, key=lambda e: e["numero"]))
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


def _indice(semente: bytes, posicao: int, limite: int) -> int:
    """Inteiro uniforme em [0, limite) derivado de forma determinística da semente."""
    teto = (_ESPACO // limite) * limite
    tentativa = 0
    while True:
        bloco = hmac.new(semente, f"{posicao}:{tentativa}".encode(), hashlib.sha256).digest()
        valor = int.from_bytes(bloco, "big")
        if valor < teto:
            return valor % limite
        tentativa += 1


def escolher(itens: Sequence[T], semente_hex: str, quantidade: int) -> list[T]:
    """Escolhe ``quantidade`` itens distintos, em ordem de sorteio."""
    if quantidade < 1:
        raise ValueError("quantidade deve ser >= 1")
    if quantidade > len(itens):
        raise ValueError("quantidade maior que o número de itens")
    semente = bytes.fromhex(semente_hex)
    pool = list(itens)
    for i in range(quantidade):
        j = i + _indice(semente, i, len(pool) - i)
        pool[i], pool[j] = pool[j], pool[i]
    return pool[:quantidade]
