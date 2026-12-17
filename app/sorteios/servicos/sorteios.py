"""Execução, histórico e verificação de sorteios."""
from __future__ import annotations

import secrets
from dataclasses import asdict

from ..dominio.modelos import ErroNegocio, Ganhador, PedidoSorteio, Sorteio
from ..infra.banco import Banco, agora
from ..infra.repositorios import Listas, Participantes, Sorteios
from . import motor

TAMANHO_ROLETA = 60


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
        refeitos = motor.escolher(elegiveis, sorteio.semente, sorteio.quantidade)
        gravados = [(g.numero, g.nome) for g in sorteio.ganhadores]
        resultado_ok = [(e["numero"], e["nome"]) for e in refeitos] == gravados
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
