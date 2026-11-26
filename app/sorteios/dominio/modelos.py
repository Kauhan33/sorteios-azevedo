"""Modelos de domínio (saída) e contratos de entrada validados (pydantic)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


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


@dataclass(slots=True)
class Ganhador:
    ordem: int
    participante_id: int | None
    numero: int
    nome: str
    detalhe: str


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
    # Amostra de nomes para a animação da roleta (não é gravada).
    roleta: list[dict[str, Any]] = field(default_factory=list)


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


class AjustesTema(Entrada):
    tema_ativo: str = Field(min_length=1, max_length=40)
    temas_por_mes: dict[str, str] = Field(default_factory=dict)
    contagem_segundos: int = Field(default=10, ge=3, le=30)
    som: bool = True
