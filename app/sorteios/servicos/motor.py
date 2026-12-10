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


def impressao_do_grupo(ids: Sequence[int], evitar_troca_direta: bool) -> str:
    """Resumo SHA-256 de quem participa (pelos ids, assim corrigir um nome não invalida) e da regra usada."""
    conteudo = "\n".join(str(i) for i in sorted(ids)) + f"\nevitar_troca_direta={int(evitar_troca_direta)}"
    return hashlib.sha256(conteudo.encode("utf-8")).hexdigest()


def sortear_amigos(quantidade: int, semente_hex: str, evitar_troca_direta: bool = True) -> list[int]:
    """Amigo secreto: devolve ``p`` onde ``p[i]`` é o índice de quem a pessoa ``i`` tirou.

    É uma permutação sem pontos fixos (ninguém tira a si mesmo), logo todos dão
    e recebem exatamente um presente: ninguém repete e ninguém sobra. Com
    ``evitar_troca_direta`` também não há duplas em que A tira B e B tira A.
    O resultado é uniforme entre todas as permutações válidas (amostragem por
    rejeição) e determinístico a partir da semente, como o sorteio comum.
    """
    if quantidade < 3:
        raise ValueError("amigo secreto precisa de pelo menos 3 pessoas")
    semente = bytes.fromhex(semente_hex)
    for tentativa in range(100_000):
        sub = hmac.new(semente, f"amigo:{tentativa}".encode(), hashlib.sha256).digest()
        perm = list(range(quantidade))
        for i in range(quantidade - 1):
            j = i + _indice(sub, i, quantidade - i)
            perm[i], perm[j] = perm[j], perm[i]
        if any(perm[i] == i for i in range(quantidade)):
            continue
        if evitar_troca_direta and any(perm[perm[i]] == i for i in range(quantidade)):
            continue
        return perm
    raise RuntimeError("não foi possível sortear")  # probabilidade praticamente nula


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
