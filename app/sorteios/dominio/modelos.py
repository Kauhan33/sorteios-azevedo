"""Modelos de domínio (saída) e contratos de entrada validados (pydantic)."""
from __future__ import annotations

from datetime import date

import re
from dataclasses import asdict, dataclass, field
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ErroNegocio(Exception):
    """Erro previsto, com mensagem pronta para mostrar ao usuário."""


# ---------------------------------------------------------------- saída
@dataclass(slots=True)
class Participante:
    id: int
    lista_id: int
    numero: int
    nome: str
    detalhe: str
    ja_ganhou: bool = False


@dataclass(slots=True)
class Lista:
    id: int
    nome: str
    descricao: str
    criada_em: str
    atualizada_em: str
    total: int = 0
    ganhadores: int = 0
    participantes: list[Participante] = field(default_factory=list)
    premios: str = ""  # cadastrados na lista, um por linha
    # cada prêmio com o nome de quem já o levou (ou None); só preenchido ao abrir a lista
    premios_situacao: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class Ganhador:
    ordem: int
    participante_id: int | None
    numero: int
    nome: str
    detalhe: str
    premio: str = ""


@dataclass(slots=True)
class Anulado:
    """Quem foi sorteado e não levou: o nome saiu e outra pessoa foi sorteada no lugar."""

    ordem: int
    numero: int
    nome: str
    detalhe: str
    premio: str
    semente: str  # usada para escolher o substituto
    anulado_em: str


@dataclass(slots=True)
class Sorteio:
    id: int
    lista_id: int | None
    lista_nome: str
    titulo: str
    tema: str
    quantidade: int
    sem_repetir: bool
    semente: str
    impressao: str
    total_elegiveis: int
    realizado_em: str
    ganhadores: list[Ganhador] = field(default_factory=list)
    anulados: list[Anulado] = field(default_factory=list)  # na ordem em que aconteceram
    # Amostra de nomes para a animação da roleta (não é gravada).
    roleta: list[dict[str, Any]] = field(default_factory=list)


@dataclass(slots=True)
class AmigoParticipante:
    """Pessoa do amigo secreto. Nunca carrega quem ela tirou: isso só sai por ``revelar``."""

    id: int
    grupo_id: int
    nome: str
    setor: str
    email: str
    email_enviado_em: str | None = None
    email_erro: str = ""


@dataclass(slots=True)
class AmigoGrupo:
    id: int
    nome: str
    descricao: str
    mensagem: str
    evitar_troca_direta: bool
    criado_em: str
    atualizado_em: str
    sorteado_em: str | None = None
    total: int = 0
    sem_email: int = 0
    enviados: int = 0
    participantes: list[AmigoParticipante] = field(default_factory=list)


def para_json(obj: Any) -> Any:
    """Converte dataclasses (e listas delas) em estruturas serializáveis."""
    if isinstance(obj, list):
        return [para_json(o) for o in obj]
    if hasattr(obj, "__dataclass_fields__"):
        return asdict(obj)
    return obj


# ---------------------------------------------------------------- entrada
class Entrada(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")


MAX_PREMIOS, MAX_PREMIO = 100, 120


def linhas_de_premios(texto: str) -> list[str]:
    """Um prêmio por linha; linhas vazias não contam."""
    return [linha.strip() for linha in texto.splitlines() if linha.strip()]


class PremiosLista(Entrada):
    lista_id: int
    premios: str = Field(default="", max_length=MAX_PREMIOS * (MAX_PREMIO + 1))

    @field_validator("premios")
    @classmethod
    def _uma_por_linha(cls, v: str) -> str:
        linhas = linhas_de_premios(v)
        if len(linhas) > MAX_PREMIOS:
            raise ValueError(f"no máximo {MAX_PREMIOS} prêmios.")
        if any(len(linha) > MAX_PREMIO for linha in linhas):
            raise ValueError(f"cada prêmio pode ter até {MAX_PREMIO} letras.")
        return "\n".join(linhas)


class NovaLista(Entrada):
    nome: str = Field(min_length=1, max_length=80)
    descricao: str = Field(default="", max_length=300)


class EdicaoLista(NovaLista):
    id: int


class NovoParticipante(Entrada):
    lista_id: int
    nome: str = Field(min_length=1, max_length=120)
    detalhe: str = Field(default="", max_length=120)
    numero: int | None = Field(default=None, ge=1, le=999_999)


class EdicaoParticipante(Entrada):
    id: int
    nome: str = Field(min_length=1, max_length=120)
    detalhe: str = Field(default="", max_length=120)
    numero: int = Field(ge=1, le=999_999)


class LoteParticipantes(Entrada):
    lista_id: int
    texto: str = Field(min_length=1, max_length=500_000)


class Renumeracao(Entrada):
    lista_id: int
    ordem: Literal["atual", "alfabetica", "aleatoria"] = "atual"


class PedidoSorteio(Entrada):
    lista_id: int
    titulo: str = Field(default="", max_length=120)
    quantidade: int = Field(default=1, ge=1, le=100)
    sem_repetir: bool = True
    # um ganhador para cada prêmio, na ordem; quando vem preenchido, manda na quantidade
    premios: list[Annotated[str, Field(min_length=1, max_length=MAX_PREMIO)]] = Field(default_factory=list, max_length=MAX_PREMIOS)


class PedidoRefazer(Entrada):
    """Sortear de novo um dos ganhadores. O número confirma quem está saindo (evita repetir o pedido sem querer)."""

    sorteio_id: int
    ordem: int = Field(ge=1)
    numero: int


class AjustesTema(Entrada):
    tema_ativo: str = Field(min_length=1, max_length=40)
    temas_por_mes: dict[str, str] = Field(default_factory=dict)
    contagem_segundos: int = Field(default=10, ge=3, le=30)
    contagem_proximos_segundos: int = Field(default=3, ge=3, le=30)  # do 2º ganhador em diante
    som: bool = True


# ---------------------------------------------------------- amigo secreto
_EMAIL = re.compile(r"^[^@\s,;<>()\[\]\\\"]+@[^@\s,;<>()\[\]\\\"]+\.[^@\s,;<>()\[\]\\\"]+$")


def email_valido(texto: str) -> bool:
    return len(texto) <= 254 and _EMAIL.fullmatch(texto) is not None


def _checar_email(valor: str, obrigatorio: bool = False) -> str:
    valor = valor.strip()
    if not valor:
        if obrigatorio:
            raise ValueError("informe o e-mail.")
        return ""
    if not email_valido(valor):
        raise ValueError("endereço inválido (ex.: nome@empresa.com.br).")
    return valor


class NovoGrupoAmigo(Entrada):
    nome: str = Field(min_length=1, max_length=80)
    descricao: str = Field(default="", max_length=300)
    mensagem: str = Field(default="", max_length=800)
    evitar_troca_direta: bool = True


class EdicaoGrupoAmigo(NovoGrupoAmigo):
    id: int


class NovoAmigo(Entrada):
    grupo_id: int
    nome: str = Field(min_length=1, max_length=120)
    setor: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _checar_email(v)


class EdicaoAmigo(Entrada):
    id: int
    nome: str = Field(min_length=1, max_length=120)
    setor: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=254)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return _checar_email(v)


class PedidoExportarLista(Entrada):
    lista_id: int
    incluir_sorteios: bool = True


class PedidoExportarGrupo(Entrada):
    grupo_id: int
    incluir_resultado: bool = True


class PedidoExportarPacote(Entrada):
    lista_ids: list[int] = Field(default_factory=list, max_length=500)
    grupo_ids: list[int] = Field(default_factory=list, max_length=500)
    incluir_sorteios: bool = True
    incluir_resultado: bool = True


class PedidoPdfLista(Entrada):
    """PDF da lista para os participantes conferirem os números."""

    lista_id: int
    titulo: str = Field(min_length=1, max_length=120)
    premios: str = Field(default="", max_length=1500)  # um por linha
    data: str = Field(default="", pattern=r"^$|^\d{4}-\d{2}-\d{2}$")
    horario: str = Field(default="", pattern=r"^$|^([01]\d|2[0-3]):[0-5]\d$")
    local: str = Field(default="", max_length=120)
    recado: str = Field(default="", max_length=600)
    mostrar_detalhe: bool = True
    explicar: bool = True
    sem_ganhadores: bool = False

    @field_validator("data")
    @classmethod
    def _data_existe(cls, v: str) -> str:
        if v:
            date.fromisoformat(v)
        return v


class PedidoComprovante(Entrada):
    """PDF com o resultado de um sorteio já feito."""

    sorteio_id: int
    incluir_concorrentes: bool = False


class LoteAmigos(Entrada):
    grupo_id: int
    texto: str = Field(min_length=1, max_length=500_000)


class ConfigEmail(Entrada):
    servidor: str = Field(min_length=1, max_length=200)
    porta: int = Field(default=587, ge=1, le=65535)
    seguranca: Literal["ssl", "starttls", "nenhuma"] = "starttls"
    usuario: str = Field(default="", max_length=200)
    # Vazia = manter a senha já guardada no Windows.
    senha: str = Field(default="", max_length=500, repr=False)
    remetente_email: str = Field(max_length=254)
    remetente_nome: str = Field(default="Azevedo Contábil", max_length=80)

    @field_validator("servidor")
    @classmethod
    def _servidor(cls, v: str) -> str:
        if re.search(r"[\s/\\:]", v):
            raise ValueError("informe só o endereço do servidor (ex.: smtp.empresa.com.br).")
        return v

    @field_validator("remetente_email")
    @classmethod
    def _remetente(cls, v: str) -> str:
        return _checar_email(v, obrigatorio=True)

    @field_validator("remetente_nome")
    @classmethod
    def _nome(cls, v: str) -> str:
        return re.sub(r"[\r\n]+", " ", v).strip()


class PedidoTesteEmail(Entrada):
    destino: str = Field(max_length=254)

    @field_validator("destino")
    @classmethod
    def _destino(cls, v: str) -> str:
        return _checar_email(v, obrigatorio=True)


class PedidoEnvio(Entrada):
    grupo_id: int
    participante_ids: list[int] | None = None
    somente_pendentes: bool = True
