"""Regras de negócio das listas de sorteio e seus participantes."""
from __future__ import annotations

import re
import secrets
import sqlite3
from dataclasses import dataclass, field

from ..dominio.modelos import (
    EdicaoLista,
    EdicaoParticipante,
    ErroNegocio,
    Lista,
    LoteParticipantes,
    NovaLista,
    NovoParticipante,
    Participante,
    PremiosLista,
    Renumeracao,
    linhas_de_premios,
)
from ..infra.banco import Banco
from ..infra.repositorios import Listas, Participantes

_LINHA_COM_NUMERO = re.compile(r"^\s*(\d{1,6})\s*(?:[-–—.;:|)\t]+\s*|\s+)(.+)$")
_SEPARADORES = re.compile(r"\s*[;\t|]\s*")


@dataclass(slots=True)
class LinhaEntrada:
    nome: str
    detalhe: str = ""
    numero: int | None = None


@dataclass(slots=True)
class RelatorioLote:
    adicionados: int = 0
    ignorados: list[dict] = field(default_factory=list)
    nomes_repetidos: list[str] = field(default_factory=list)


def interpretar_texto(texto: str) -> list[LinhaEntrada | str]:
    """Converte texto colado (uma pessoa por linha) em entradas.

    Formatos aceitos por linha:
        Maria Souza
        Maria Souza; Fiscal
        12 Maria Souza
        12 - Maria Souza; Fiscal
        12;Maria Souza;Fiscal    (também com TAB, colado do Excel)
    Linhas inválidas voltam como texto (para o relatório de ignorados).
    """
    saida: list[LinhaEntrada | str] = []
    for bruta in texto.splitlines():
        linha = bruta.strip()
        if not linha:
            continue
        numero = None
        if m := _LINHA_COM_NUMERO.match(linha):
            numero, linha = int(m.group(1)), m.group(2)
        partes = [p for p in _SEPARADORES.split(linha) if p]
        if not partes:
            saida.append(bruta)
            continue
        nome = partes[0][:120]
        detalhe = " · ".join(partes[1:])[:120]
        saida.append(LinhaEntrada(nome=nome, detalhe=detalhe, numero=numero))
    return saida


def _situacao_dos_premios(premios: str, entregues: list) -> list[dict]:
    """Casa cada linha de prêmio com quem já a levou. Prêmios repetidos ("Brinde", "Brinde") contam um a um."""
    saiu: dict[str, list[str]] = {}
    for r in entregues:
        saiu.setdefault(r["premio"], []).append(r["nome"])
    situacao = []
    for premio in linhas_de_premios(premios):
        nomes = saiu.get(premio)
        situacao.append({"premio": premio, "ganhador": nomes.pop(0) if nomes else None})
    return situacao


class ServicoListas:
    def __init__(self, banco: Banco) -> None:
        self.banco = banco

    # ------------------------------------------------------------- consultas
    def listar(self) -> list[Lista]:
        with self.banco.leitura() as con:
            return Listas.todas(con)

    def obter(self, lista_id: int) -> Lista:
        with self.banco.leitura() as con:
            lista = Listas.por_id(con, lista_id)
            if not lista:
                raise ErroNegocio("Lista não encontrada.")
            lista.participantes = Participantes.da_lista(con, lista_id)
            lista.total = len(lista.participantes)
            lista.ganhadores = sum(p.ja_ganhou for p in lista.participantes)
            lista.premios_situacao = _situacao_dos_premios(lista.premios, Listas.premios_entregues(con, lista_id))
            return lista

    # ---------------------------------------------------------------- listas
    def criar(self, dados: NovaLista) -> Lista:
        try:
            with self.banco.transacao() as con:
                novo_id = Listas.inserir(con, dados.nome, dados.descricao)
        except sqlite3.IntegrityError:
            raise ErroNegocio(f"Já existe uma lista chamada “{dados.nome}”.") from None
        return self.obter(novo_id)

    def editar(self, dados: EdicaoLista) -> Lista:
        try:
            with self.banco.transacao() as con:
                self._exigir_lista(con, dados.id)
                Listas.atualizar(con, dados.id, dados.nome, dados.descricao)
        except sqlite3.IntegrityError:
            raise ErroNegocio(f"Já existe uma lista chamada “{dados.nome}”.") from None
        return self.obter(dados.id)

    def definir_premios(self, dados: PremiosLista) -> Lista:
        with self.banco.transacao() as con:
            self._exigir_lista(con, dados.lista_id)
            Listas.definir_premios(con, dados.lista_id, dados.premios)
        return self.obter(dados.lista_id)

    def duplicar(self, lista_id: int) -> Lista:
        origem = self.obter(lista_id)
        with self.banco.transacao() as con:
            nome, n = f"{origem.nome} (cópia)", 2
            while Listas.por_nome(con, nome):
                nome, n = f"{origem.nome} (cópia {n})", n + 1
            novo_id = Listas.inserir(con, nome[:80], origem.descricao, origem.premios)
            for p in origem.participantes:
                Participantes.inserir(con, novo_id, p.numero, p.nome, p.detalhe)
        return self.obter(novo_id)

    def excluir(self, lista_id: int) -> None:
        with self.banco.transacao() as con:
            self._exigir_lista(con, lista_id)
            Listas.excluir(con, lista_id)  # histórico de sorteios é preservado

    # --------------------------------------------------------- participantes
    def adicionar(self, dados: NovoParticipante) -> Participante:
        with self.banco.transacao() as con:
            self._exigir_lista(con, dados.lista_id)
            numero = dados.numero or Participantes.proximo_numero(con, dados.lista_id)
            if Participantes.numero_em_uso(con, dados.lista_id, numero):
                raise ErroNegocio(f"O número {numero} já está em uso nesta lista.")
            pid = Participantes.inserir(con, dados.lista_id, numero, dados.nome, dados.detalhe)
            Listas.tocar(con, dados.lista_id)
            return Participantes.por_id(con, pid)  # type: ignore[return-value]

    def editar_participante(self, dados: EdicaoParticipante) -> Participante:
        with self.banco.transacao() as con:
            atual = Participantes.por_id(con, dados.id)
            if not atual:
                raise ErroNegocio("Participante não encontrado.")
            if Participantes.numero_em_uso(con, atual.lista_id, dados.numero, exceto_id=dados.id):
                raise ErroNegocio(f"O número {dados.numero} já está em uso nesta lista.")
            Participantes.atualizar(con, dados.id, dados.numero, dados.nome, dados.detalhe)
            Listas.tocar(con, atual.lista_id)
            return Participantes.por_id(con, dados.id)  # type: ignore[return-value]

    def remover_participante(self, participante_id: int) -> None:
        with self.banco.transacao() as con:
            atual = Participantes.por_id(con, participante_id)
            if not atual:
                raise ErroNegocio("Participante não encontrado.")
            Participantes.excluir(con, participante_id)
            Listas.tocar(con, atual.lista_id)

    def adicionar_lote(self, dados: LoteParticipantes) -> RelatorioLote:
        return self.adicionar_entradas(dados.lista_id, interpretar_texto(dados.texto))

    def adicionar_entradas(self, lista_id: int, entradas: list[LinhaEntrada | str]) -> RelatorioLote:
        """Importação (planilha ou colar). Quem vem sem número recebe um MISTURADO: listas costumam chegar em ordem
        alfabética e os números não podem acompanhar os nomes. Número informado é respeitado, e quem já está na
        lista não muda."""
        relatorio = RelatorioLote()
        with self.banco.transacao() as con:
            self._exigir_lista(con, lista_id)
            nomes = {p.nome.casefold() for p in Participantes.da_lista(con, lista_id)}
            proximo = Participantes.proximo_numero(con, lista_id)
            informados = {e.numero for e in entradas if not isinstance(e, str) and e.numero is not None}
            aceitos: list[tuple[int, LinhaEntrada]] = []
            usados: set[int] = set()
            for entrada in entradas:
                if isinstance(entrada, str):
                    relatorio.ignorados.append({"linha": entrada, "motivo": "linha sem nome"})
                    continue
                numero = entrada.numero
                if numero is not None and (numero in usados or Participantes.numero_em_uso(con, lista_id, numero)):
                    relatorio.ignorados.append({"linha": f"{numero} {entrada.nome}", "motivo": f"número {numero} já em uso"})
                    continue
                if numero is None:
                    while proximo in informados or Participantes.numero_em_uso(con, lista_id, proximo):
                        proximo += 1
                    numero = proximo
                if entrada.nome.casefold() in nomes:
                    relatorio.nomes_repetidos.append(entrada.nome)
                nomes.add(entrada.nome.casefold())
                usados.add(numero)
                aceitos.append((numero, entrada))
                proximo = max(proximo, numero + 1)
            automaticos = [n for n, e in aceitos if e.numero is None]
            secrets.SystemRandom().shuffle(automaticos)
            for numero, entrada in aceitos:
                if entrada.numero is None:
                    numero = automaticos.pop()
                Participantes.inserir(con, lista_id, numero, entrada.nome, entrada.detalhe)
                relatorio.adicionados += 1
            Listas.tocar(con, lista_id)
        return relatorio

    def renumerar(self, dados: Renumeracao) -> Lista:
        lista = self.obter(dados.lista_id)
        pessoas = list(lista.participantes)
        if dados.ordem == "alfabetica":
            pessoas.sort(key=lambda p: p.nome.casefold())
        elif dados.ordem == "aleatoria":
            secrets.SystemRandom().shuffle(pessoas)
        with self.banco.transacao() as con:
            Participantes.renumerar(con, [p.id for p in pessoas])
            Listas.tocar(con, dados.lista_id)
        return self.obter(dados.lista_id)

    # ---------------------------------------------------------------- apoio
    @staticmethod
    def _exigir_lista(con: sqlite3.Connection, lista_id: int) -> Lista:
        lista = Listas.por_id(con, lista_id)
        if not lista:
            raise ErroNegocio("Lista não encontrada.")
        return lista
