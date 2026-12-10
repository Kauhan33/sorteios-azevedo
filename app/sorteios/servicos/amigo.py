"""Amigo secreto: grupos, participantes (nome, setor, e-mail), sorteio e revelação.

Regras de privacidade
---------------------
- Quem tirou quem fica só no banco. Nenhuma consulta de listagem devolve os pares:
  a única forma de ver um resultado é ``revelar`` (uma pessoa por chamada).
- A semente e a impressão digital nunca saem do back end (com a semente dá para
  refazer o sorteio inteiro). A tela só recebe "íntegro / não íntegro".
"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field

from ..dominio.modelos import (
    AmigoGrupo,
    AmigoParticipante,
    EdicaoAmigo,
    EdicaoGrupoAmigo,
    ErroNegocio,
    LoteAmigos,
    NovoAmigo,
    NovoGrupoAmigo,
    email_valido,
)
from ..infra.banco import Banco
from ..infra.repositorios import AmigoGrupos, AmigoParticipantes
from . import motor

MINIMO = 3
_EMAIL_NO_TEXTO = re.compile(r"[^\s;,\t|<>()\"]+@[^\s;,\t|<>()\"]+")
_SEPARADORES = re.compile(r"\s*[;\t|]\s*")


@dataclass(slots=True)
class LinhaAmigo:
    nome: str
    setor: str = ""
    email: str = ""


@dataclass(slots=True)
class RelatorioAmigos:
    adicionados: int = 0
    sem_email: int = 0
    ignorados: list[dict] = field(default_factory=list)
    nomes_repetidos: list[str] = field(default_factory=list)
    emails_repetidos: list[str] = field(default_factory=list)


def interpretar_texto(texto: str) -> list[LinhaAmigo | str]:
    """Texto colado (uma pessoa por linha) -> entradas. Aceita, com ``;``, TAB ou ``|``:

        Maria Souza; Fiscal; maria@empresa.com.br
        Maria Souza <maria@empresa.com.br>
        Maria Souza; maria@empresa.com.br
        Maria Souza            (sem e-mail: dá para completar depois)

    O e-mail é reconhecido em qualquer posição; o primeiro texto restante é o nome
    e o resto vira o setor. Linhas que não dão para usar voltam como texto.
    """
    saida: list[LinhaAmigo | str] = []
    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha:
            continue
        email = ""
        if "@" in linha:
            achado = _EMAIL_NO_TEXTO.search(linha)
            if not achado or not email_valido(achado.group(0)):
                saida.append(bruta)
                continue
            email = achado.group(0)
            linha = (linha[: achado.start()] + " " + linha[achado.end():]).replace("<>", " ")
        partes = [p.strip(" ,<>") for p in _SEPARADORES.split(linha)]
        partes = [p for p in partes if p]
        if not partes:
            saida.append(bruta)
            continue
        saida.append(LinhaAmigo(nome=partes[0][:120], setor=" · ".join(partes[1:])[:120], email=email))
    return saida


class ServicoAmigo:
    def __init__(self, banco: Banco) -> None:
        self.banco = banco

    # ------------------------------------------------------------- consultas
    def grupos(self) -> list[AmigoGrupo]:
        with self.banco.leitura() as con:
            return AmigoGrupos.todos(con)

    def obter(self, grupo_id: int) -> AmigoGrupo:
        with self.banco.leitura() as con:
            g = AmigoGrupos.por_id(con, grupo_id)
            if not g:
                raise ErroNegocio("Grupo não encontrado.")
            g.participantes = AmigoParticipantes.do_grupo(con, grupo_id)
            return g

    # ---------------------------------------------------------------- grupos
    def criar(self, dados: NovoGrupoAmigo) -> AmigoGrupo:
        try:
            with self.banco.transacao() as con:
                novo = AmigoGrupos.inserir(con, dados.nome, dados.descricao, dados.mensagem, dados.evitar_troca_direta)
        except sqlite3.IntegrityError:
            raise ErroNegocio(f"Já existe um grupo chamado “{dados.nome}”.") from None
        return self.obter(novo)

    def editar(self, dados: EdicaoGrupoAmigo) -> AmigoGrupo:
        try:
            with self.banco.transacao() as con:
                atual = self._exigir_grupo(con, dados.id)
                # Depois do sorteio a regra usada não muda (a verificação depende dela).
                evitar = atual.evitar_troca_direta if atual.sorteado_em else dados.evitar_troca_direta
                AmigoGrupos.atualizar(con, dados.id, dados.nome, dados.descricao, dados.mensagem, evitar)
        except sqlite3.IntegrityError:
            raise ErroNegocio(f"Já existe um grupo chamado “{dados.nome}”.") from None
        return self.obter(dados.id)

    def excluir(self, grupo_id: int) -> None:
        with self.banco.transacao() as con:
            self._exigir_grupo(con, grupo_id)
            AmigoGrupos.excluir(con, grupo_id)

    # --------------------------------------------------------- participantes
    def adicionar(self, dados: NovoAmigo) -> AmigoParticipante:
        with self.banco.transacao() as con:
            self._exigir_aberto(con, dados.grupo_id)
            pid = AmigoParticipantes.inserir(con, dados.grupo_id, dados.nome, dados.setor, dados.email)
            AmigoGrupos.tocar(con, dados.grupo_id)
            return AmigoParticipantes.por_id(con, pid)  # type: ignore[return-value]

    def editar_participante(self, dados: EdicaoAmigo) -> AmigoParticipante:
        with self.banco.transacao() as con:
            atual = AmigoParticipantes.por_id(con, dados.id)
            if not atual:
                raise ErroNegocio("Participante não encontrado.")
            AmigoParticipantes.atualizar(con, dados.id, dados.nome, dados.setor, dados.email,
                                         email_mudou=dados.email != atual.email)
            AmigoGrupos.tocar(con, atual.grupo_id)
            return AmigoParticipantes.por_id(con, dados.id)  # type: ignore[return-value]

    def remover_participante(self, participante_id: int) -> None:
        with self.banco.transacao() as con:
            atual = AmigoParticipantes.por_id(con, participante_id)
            if not atual:
                raise ErroNegocio("Participante não encontrado.")
            self._exigir_aberto(con, atual.grupo_id)
            AmigoParticipantes.excluir(con, participante_id)
            AmigoGrupos.tocar(con, atual.grupo_id)

    def adicionar_lote(self, dados: LoteAmigos) -> RelatorioAmigos:
        return self.adicionar_entradas(dados.grupo_id, interpretar_texto(dados.texto))

    def adicionar_entradas(self, grupo_id: int, entradas: list[LinhaAmigo | str]) -> RelatorioAmigos:
        rel = RelatorioAmigos()
        with self.banco.transacao() as con:
            self._exigir_aberto(con, grupo_id)
            existentes = AmigoParticipantes.do_grupo(con, grupo_id)
            nomes = {p.nome.casefold() for p in existentes}
            emails = {p.email.casefold() for p in existentes if p.email}
            for e in entradas:
                if isinstance(e, str):
                    rel.ignorados.append({"linha": e, "motivo": "sem nome ou com e-mail inválido"})
                    continue
                if e.nome.casefold() in nomes:
                    rel.nomes_repetidos.append(e.nome)
                if e.email and e.email.casefold() in emails:
                    rel.emails_repetidos.append(e.email)
                nomes.add(e.nome.casefold())
                if e.email:
                    emails.add(e.email.casefold())
                else:
                    rel.sem_email += 1
                AmigoParticipantes.inserir(con, grupo_id, e.nome, e.setor, e.email)
                rel.adicionados += 1
            AmigoGrupos.tocar(con, grupo_id)
        return rel

    # --------------------------------------------------------------- sorteio
    def sortear(self, grupo_id: int) -> AmigoGrupo:
        with self.banco.transacao() as con:
            g = self._exigir_grupo(con, grupo_id)
            if g.sorteado_em:
                raise ErroNegocio("Este grupo já foi sorteado. Para refazer, desfaça o sorteio antes.")
            pessoas = AmigoParticipantes.ids_ordenados(con, grupo_id)
            if len(pessoas) < MINIMO:
                raise ErroNegocio(f"Para o amigo secreto são necessárias pelo menos {MINIMO} pessoas.")
            ids = [i for i, _ in pessoas]
            semente = motor.nova_semente()
            perm = motor.sortear_amigos(len(ids), semente, g.evitar_troca_direta)
            AmigoParticipantes.gravar_pares(con, [(ids[i], ids[perm[i]]) for i in range(len(ids))])
            AmigoGrupos.gravar_sorteio(con, grupo_id, semente, motor.impressao_do_grupo(ids, g.evitar_troca_direta),
                                       g.evitar_troca_direta)
        return self.obter(grupo_id)

    def desfazer(self, grupo_id: int) -> AmigoGrupo:
        with self.banco.transacao() as con:
            g = self._exigir_grupo(con, grupo_id)
            if not g.sorteado_em:
                raise ErroNegocio("Este grupo ainda não foi sorteado.")
            AmigoGrupos.limpar_sorteio(con, grupo_id)
        return self.obter(grupo_id)

    def revelar(self, participante_id: int) -> dict:
        """Devolve só quem ESTA pessoa tirou. É o único caminho que expõe um resultado."""
        with self.banco.leitura() as con:
            p = AmigoParticipantes.por_id(con, participante_id)
            if not p:
                raise ErroNegocio("Participante não encontrado.")
            g = self._exigir_grupo(con, p.grupo_id)
            if not g.sorteado_em:
                raise ErroNegocio("O sorteio ainda não foi realizado.")
            alvo_id = AmigoParticipantes.pares(con, p.grupo_id).get(participante_id)
            alvo = AmigoParticipantes.por_id(con, alvo_id) if alvo_id else None
            if not alvo:
                raise ErroNegocio("Resultado indisponível: refaça o sorteio deste grupo.")
            return {"quem": {"id": p.id, "nome": p.nome}, "amigo": {"nome": alvo.nome, "setor": alvo.setor}}

    def verificar(self, grupo_id: int) -> dict:
        """Confere, sem mostrar nada, se os pares gravados são válidos e saíram da semente."""
        with self.banco.leitura() as con:
            g = self._exigir_grupo(con, grupo_id)
            if not g.sorteado_em:
                raise ErroNegocio("Este grupo ainda não foi sorteado.")
            semente, impressao = AmigoGrupos.auditoria(con, grupo_id)
            pessoas = AmigoParticipantes.ids_ordenados(con, grupo_id)
            pares = AmigoParticipantes.pares(con, grupo_id)
        ids = [i for i, _ in pessoas]
        problemas: list[str] = []
        if motor.impressao_do_grupo(ids, g.evitar_troca_direta) != impressao:
            problemas.append("a lista de participantes mudou depois do sorteio")
        alvos = [pares.get(i) for i in ids]
        if None in alvos or sorted(a for a in alvos if a) != sorted(ids):
            problemas.append("há quem não tirou ninguém, tirou repetido ou ficou sem ser tirado")
        if any(pares.get(i) == i for i in ids):
            problemas.append("alguém tirou a si mesmo")
        if not problemas and len(ids) >= MINIMO:
            perm = motor.sortear_amigos(len(ids), semente or "", g.evitar_troca_direta)
            if [ids[perm[k]] for k in range(len(ids))] != alvos:
                problemas.append("os pares gravados não correspondem à semente do sorteio")
        return {"integro": not problemas, "problemas": problemas, "pessoas": len(ids)}

    # ----------------------------------------------------------- para e-mail
    def dados_para_envio(self, grupo_id: int, ids: list[int] | None, somente_pendentes: bool) -> tuple[AmigoGrupo, list[dict]]:
        """Itens de envio (quem recebe, quem tirou). Uso interno do serviço de e-mail: não vai para a interface."""
        with self.banco.leitura() as con:
            g = self._exigir_grupo(con, grupo_id)
            if not g.sorteado_em:
                raise ErroNegocio("Faça o sorteio antes de enviar os e-mails.")
            pessoas = {p.id: p for p in AmigoParticipantes.do_grupo(con, grupo_id)}
            pares = AmigoParticipantes.pares(con, grupo_id)
        escolhidos = list(pessoas) if ids is None else [i for i in ids if i in pessoas]
        itens = []
        for pid in escolhidos:
            p = pessoas[pid]
            if not p.email or (somente_pendentes and p.email_enviado_em):
                continue
            alvo = pessoas.get(pares.get(pid) or -1)
            if alvo:
                itens.append({"id": p.id, "nome": p.nome, "email": p.email, "amigo_nome": alvo.nome, "amigo_setor": alvo.setor})
        return g, itens

    def marcar_envio(self, participante_id: int, erro: str | None) -> None:
        with self.banco.transacao() as con:
            AmigoParticipantes.marcar_envio(con, participante_id, erro)

    # ---------------------------------------------------------------- apoio
    @staticmethod
    def _exigir_grupo(con: sqlite3.Connection, grupo_id: int) -> AmigoGrupo:
        g = AmigoGrupos.por_id(con, grupo_id)
        if not g:
            raise ErroNegocio("Grupo não encontrado.")
        return g

    @classmethod
    def _exigir_aberto(cls, con: sqlite3.Connection, grupo_id: int) -> AmigoGrupo:
        g = cls._exigir_grupo(con, grupo_id)
        if g.sorteado_em:
            raise ErroNegocio("O sorteio já foi realizado. Desfaça o sorteio para incluir ou remover pessoas.")
        return g
