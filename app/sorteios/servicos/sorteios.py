"""Execução, histórico e verificação de sorteios."""
from __future__ import annotations

import secrets
from dataclasses import asdict

from ..dominio.modelos import (
    Anulado,
    ErroNegocio,
    Ganhador,
    PedidoRefazer,
    PedidoSorteio,
    Sorteio,
)
from ..infra.banco import Banco, agora
from ..infra.repositorios import Listas, Participantes, Sorteios
from . import motor

TAMANHO_ROLETA = 60


def _refazer_passos(sorteio: Sorteio, elegiveis: list[dict]) -> tuple[list[dict], bool]:
    """Repete o sorteio e cada "sortear de novo", na ordem. Devolve os ganhadores e se o registro bate."""
    atuais = motor.escolher(elegiveis, sorteio.semente, sorteio.quantidade)
    fora: set[int] = set()
    for a in sorteio.anulados:
        i = a.ordem - 1
        if i >= len(atuais) or (atuais[i]["numero"], atuais[i]["nome"]) != (a.numero, a.nome):
            return atuais, False
        fora.add(a.numero)
        ocupados = fora | {e["numero"] for e in atuais}
        restantes = [e for e in elegiveis if e["numero"] not in ocupados]
        if not restantes:
            return atuais, False
        atuais[i] = motor.escolher(restantes, a.semente, 1)[0]
    return atuais, True


class ServicoSorteios:
    def __init__(self, banco: Banco) -> None:
        self.banco = banco

    def sortear(self, pedido: PedidoSorteio, tema: str) -> Sorteio:
        """Sorteia e grava ANTES da animação: o resultado fica registrado
        mesmo que a tela seja fechada no meio da contagem."""
        with self.banco.transacao() as con:
            lista = Listas.por_id(con, pedido.lista_id)
            if not lista:
                raise ErroNegocio("Lista não encontrada.")
            elegiveis = Participantes.elegiveis(con, pedido.lista_id, pedido.sem_repetir)
            if not elegiveis:
                raise ErroNegocio(
                    "Ninguém disponível para sortear nesta lista."
                    + (" Todos já foram sorteados." if pedido.sem_repetir else "")
                )
            premios = pedido.premios
            quantidade = len(premios) or pedido.quantidade
            if quantidade > len(elegiveis):
                raise ErroNegocio(
                    f"Só há {len(elegiveis)} participante(s) disponível(is); "
                    f"não dá para sortear {quantidade}."
                )

            instantaneo = [{"id": p.id, "numero": p.numero, "nome": p.nome, "detalhe": p.detalhe} for p in elegiveis]
            semente = motor.nova_semente()
            escolhidos = motor.escolher(instantaneo, semente, quantidade)

            sorteio = Sorteio(
                id=0,
                lista_id=lista.id,
                lista_nome=lista.nome,
                titulo=pedido.titulo or (premios[0] if len(premios) == 1 else ""),
                tema=tema,
                quantidade=quantidade,
                sem_repetir=pedido.sem_repetir,
                semente=semente,
                impressao=motor.impressao_digital(instantaneo),
                total_elegiveis=len(instantaneo),
                realizado_em=agora(),
                ganhadores=[
                    Ganhador(ordem=i + 1, participante_id=e["id"], numero=e["numero"], nome=e["nome"], detalhe=e["detalhe"],
                             premio=premios[i] if premios else "")
                    for i, e in enumerate(escolhidos)
                ],
            )
            sorteio.id = Sorteios.inserir(con, sorteio, instantaneo)

        # Amostra visual para a roleta (só efeito, não influencia o resultado).
        amostra = secrets.SystemRandom().sample(instantaneo, min(TAMANHO_ROLETA, len(instantaneo)))
        sorteio.roleta = [{"numero": e["numero"], "nome": e["nome"]} for e in amostra]
        return sorteio

    def refazer(self, pedido: PedidoRefazer) -> Sorteio:
        """Sorteia outra pessoa no lugar de um ganhador que não pode levar. Os demais não mudam; quem saiu não
        volta neste sorteio, e o substituto sai da mesma lista de concorrentes, com uma semente nova."""
        with self.banco.transacao() as con:
            achado = Sorteios.por_id(con, pedido.sorteio_id)
            if not achado:
                raise ErroNegocio("Sorteio não encontrado.")
            sorteio, elegiveis = achado
            atual = next((g for g in sorteio.ganhadores if g.ordem == pedido.ordem), None)
            if not atual or atual.numero != pedido.numero:
                raise ErroNegocio("Esse ganhador já mudou. Confira o Histórico.")
            fora = {a.numero for a in sorteio.anulados} | {g.numero for g in sorteio.ganhadores}
            restantes = [e for e in elegiveis if e["numero"] not in fora]
            if not restantes:
                raise ErroNegocio("Não sobrou ninguém para sortear no lugar.")
            semente = motor.nova_semente()
            e = motor.escolher(restantes, semente, 1)[0]
            pessoa = next((p for p in Participantes.da_lista(con, sorteio.lista_id or 0)
                           if p.numero == e["numero"] and p.nome == e["nome"]), None)
            anulado = Anulado(ordem=atual.ordem, numero=atual.numero, nome=atual.nome, detalhe=atual.detalhe,
                              premio=atual.premio, semente=semente, anulado_em=agora())
            Sorteios.anular(con, sorteio.id, anulado)
            Sorteios.trocar_ganhador(con, sorteio.id, Ganhador(
                ordem=atual.ordem, participante_id=pessoa.id if pessoa else None, numero=e["numero"], nome=e["nome"],
                detalhe=e["detalhe"], premio=atual.premio))
            novo, _ = Sorteios.por_id(con, sorteio.id)  # type: ignore[misc]
        return novo

    def historico(self) -> list[Sorteio]:
        with self.banco.leitura() as con:
            return Sorteios.historico(con)

    def resumo(self) -> dict[str, int]:
        with self.banco.leitura() as con:
            return Sorteios.contagem(con)

    def verificar(self, sorteio_id: int) -> dict:
        """Refaz o sorteio a partir da semente e da lista gravadas."""
        with self.banco.leitura() as con:
            achado = Sorteios.por_id(con, sorteio_id)
        if not achado:
            raise ErroNegocio("Sorteio não encontrado.")
        sorteio, elegiveis = achado
        impressao_ok = motor.impressao_digital(elegiveis) == sorteio.impressao
        refeitos, confere = _refazer_passos(sorteio, elegiveis)
        gravados = [(g.numero, g.nome) for g in sorteio.ganhadores]
        resultado_ok = confere and [(e["numero"], e["nome"]) for e in refeitos] == gravados
        return {
            "sorteio": asdict(sorteio),
            "impressao_ok": impressao_ok,
            "resultado_ok": resultado_ok,
            "valido": impressao_ok and resultado_ok,
            "total_elegiveis": len(elegiveis),
        }

    def elegiveis_de(self, sorteio_id: int) -> tuple[Sorteio, list[dict]]:
        with self.banco.leitura() as con:
            achado = Sorteios.por_id(con, sorteio_id)
        if not achado:
            raise ErroNegocio("Sorteio não encontrado.")
        return achado
