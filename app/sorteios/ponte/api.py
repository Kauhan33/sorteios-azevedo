"""Ponte entre a interface (JavaScript) e o núcleo Python.

Cada método público vira ``window.pywebview.api.<metodo>()`` no front end e
devolve sempre um envelope ``{ok, dados}`` ou ``{ok: false, erro}`` — a
interface nunca recebe uma exceção crua.
"""
from __future__ import annotations

import functools
import logging
import os
import threading
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from .. import NOME_APP, __version__
from ..config import Configuracao
from ..dominio.modelos import (
    AjustesTema,
    ConfigEmail,
    EdicaoAmigo,
    EdicaoGrupoAmigo,
    EdicaoLista,
    EdicaoParticipante,
    ErroNegocio,
    LoteAmigos,
    PedidoExportarGrupo,
    PedidoExportarLista,
    PedidoExportarPacote,
    PedidoPdfLista,
    PedidoComprovante,
    PedidoRefazer,
    PremiosLista,
    LoteParticipantes,
    NovaLista,
    NovoAmigo,
    NovoGrupoAmigo,
    NovoParticipante,
    PedidoEnvio,
    PedidoSorteio,
    PedidoTesteEmail,
    Renumeracao,
    para_json,
)
from ..desktop.atualizacao import Atualizador, ErroAtualizacao
from ..servicos import novidades, pdf_lista, pdf_resultado, planilhas
from ..servicos.amigo import ServicoAmigo
from ..servicos.correio import ServicoCorreio
from ..servicos.listas import ServicoListas
from ..servicos.sorteios import ServicoSorteios
from ..servicos.temas import ServicoTemas
from ..servicos import transferencia as tr
from ..servicos.transferencia import ServicoTransferencia

log = logging.getLogger(__name__)

_CAMPOS = {"nome": "Nome", "descricao": "Descrição", "numero": "Número", "detalhe": "Detalhe",
           "quantidade": "Quantidade", "titulo": "Prêmio", "texto": "Texto", "contagem_segundos": "Contagem",
           "setor": "Setor", "email": "E-mail", "mensagem": "Mensagem", "servidor": "Servidor", "porta": "Porta",
           "remetente_email": "E-mail do remetente", "remetente_nome": "Nome do remetente", "destino": "Destino",
           "usuario": "Usuário", "senha": "Senha",
           "premios": "O que será sorteado", "data": "Data", "horario": "Horário", "local": "Local", "recado": "Recado"}


def _mensagem_validacao(erro: ValidationError) -> str:
    e = erro.errors()[0]
    campo = _CAMPOS.get(str(e["loc"][-1]) if e["loc"] else "", "Campo")
    match e["type"]:
        case "string_too_short" | "missing":
            return f"{campo}: preencha este campo."
        case "string_too_long":
            return f"{campo}: texto longo demais (máx. {e['ctx']['max_length']})."
        case "greater_than_equal":
            return f"{campo}: o mínimo é {e['ctx']['ge']}."
        case "less_than_equal":
            return f"{campo}: o máximo é {e['ctx']['le']}."
        case "int_parsing" | "int_type":
            return f"{campo}: informe um número inteiro."
        case "value_error":
            return f"{campo}: {str(e['msg']).removeprefix('Value error, ')}"
        case "literal_error":
            return f"{campo}: opção inválida."
    return f"{campo}: valor inválido."


def endpoint(modelo: type[BaseModel] | None = None) -> Callable:
    """Valida a entrada com o modelo pydantic e padroniza a resposta."""

    def decorador(func: Callable) -> Callable:
        @functools.wraps(func)
        def envelope(self: "Api", *args: Any) -> dict[str, Any]:
            try:
                if modelo is not None:
                    args = (modelo.model_validate(args[0] if args else {}),)
                return {"ok": True, "dados": para_json(func(self, *args))}
            except ValidationError as e:
                return {"ok": False, "erro": _mensagem_validacao(e)}
            except ErroNegocio as e:
                return {"ok": False, "erro": str(e)}
            except Exception:
                log.exception("Falha em %s", func.__name__)
                return {"ok": False, "erro": "Algo deu errado. Os detalhes foram gravados no log do app."}

        return envelope

    return decorador


class Api:
    def __init__(
        self,
        cfg: Configuracao,
        listas: ServicoListas,
        sorteios: ServicoSorteios,
        temas: ServicoTemas,
        amigo: ServicoAmigo | None = None,
        correio: ServicoCorreio | None = None,
        atualizador: Atualizador | None = None,
        transferencia: ServicoTransferencia | None = None,
    ) -> None:
        self._cfg = cfg
        self._listas = listas
        self._sorteios = sorteios
        self._temas = temas
        self._amigo = amigo
        self._correio = correio
        self._atualizador = atualizador
        self._transferencia = transferencia
        self._janela: Any = None
        self._maximizada = True
        self._arquivos_gerados: set[str] = set()
        self._lock_dialogo = threading.Lock()

    def _vincular(self, janela: Any, area: tuple[int, int, int, int] = (0, 0, 1366, 768)) -> None:
        self._janela = janela
        self._area = area

    # ----------------------------------------------------------- arranque
    @endpoint()
    def iniciar(self) -> dict[str, Any]:
        return {
            "app": NOME_APP,
            "versao": __version__,
            "tema": self._temas.vigente(),
            "temas": self._temas.listar(),
            "ajustes": self._temas.ajustes(),
            "resumo": self._sorteios.resumo(),
            "novidades": novidades.pendentes(self._listas.banco, __version__),
        }

    @endpoint()
    def novidades_vistas(self) -> bool:
        novidades.marcar_vistas(self._listas.banco, __version__)
        return True

    @endpoint()
    def resumo(self) -> dict[str, int]:
        return self._sorteios.resumo()

    # -------------------------------------------------------------- listas
    @endpoint()
    def listas(self):
        return self._listas.listar()

    @endpoint()
    def lista(self, lista_id: int):
        return self._listas.obter(int(lista_id))

    @endpoint(NovaLista)
    def lista_criar(self, dados: NovaLista):
        return self._listas.criar(dados)

    @endpoint(PremiosLista)
    def lista_premios(self, dados: PremiosLista):
        return self._listas.definir_premios(dados)

    @endpoint(EdicaoLista)
    def lista_editar(self, dados: EdicaoLista):
        return self._listas.editar(dados)

    @endpoint()
    def lista_duplicar(self, lista_id: int):
        return self._listas.duplicar(int(lista_id))

    @endpoint()
    def lista_excluir(self, lista_id: int) -> bool:
        self._listas.excluir(int(lista_id))
        return True

    @endpoint(Renumeracao)
    def lista_renumerar(self, dados: Renumeracao):
        return self._listas.renumerar(dados)

    # ------------------------------------------------------- participantes
    @endpoint(NovoParticipante)
    def participante_adicionar(self, dados: NovoParticipante):
        return self._listas.adicionar(dados)

    @endpoint(EdicaoParticipante)
    def participante_editar(self, dados: EdicaoParticipante):
        return self._listas.editar_participante(dados)

    @endpoint()
    def participante_remover(self, participante_id: int) -> bool:
        self._listas.remover_participante(int(participante_id))
        return True

    @endpoint(LoteParticipantes)
    def participantes_lote(self, dados: LoteParticipantes):
        return self._listas.adicionar_lote(dados)

    # ------------------------------------------------- arquivos (nativos)
    def _dialogo(self, tipo: int, **kw: Any) -> str | None:
        import webview

        with self._lock_dialogo:
            r = self._janela.create_file_dialog(webview.FileDialog(tipo), **kw)
        if not r:
            return None
        return r if isinstance(r, str) else r[0]

    @endpoint()
    def lista_importar(self, lista_id: int):
        caminho = self._dialogo(
            10,
            directory=str(Path.home() / "Documents"),
            file_types=("Planilhas (*.xlsx;*.csv)", "Excel (*.xlsx)", "CSV (*.csv)"),
        )
        if not caminho:
            return None
        entradas = planilhas.ler_participantes(caminho)
        relatorio = self._listas.adicionar_entradas(int(lista_id), entradas)
        return {**asdict(relatorio), "arquivo": Path(caminho).name}

    def _salvar(self, nome: str, gerar: Callable[[Path], Path]) -> dict[str, str] | None:
        caminho = self._dialogo(30, directory=str(self._cfg.exportacoes), save_filename=nome,
                                file_types=("Excel (*.xlsx)",))
        if not caminho:
            return None
        destino = Path(caminho)
        if destino.suffix.lower() != ".xlsx":
            destino = destino.with_suffix(".xlsx")
        try:
            gerar(destino)
        except PermissionError:
            raise ErroNegocio("Não consegui gravar: o arquivo está aberto no Excel? Feche e tente de novo.") from None
        self._arquivos_gerados.add(str(destino))
        return {"caminho": str(destino), "nome": destino.name}

    @endpoint()
    def lista_exportar(self, lista_id: int):
        lista = self._listas.obter(int(lista_id))
        return self._salvar(planilhas.nome_arquivo(f"Lista {lista.nome}"), lambda d: planilhas.exportar_lista(lista, d))

    @endpoint()
    def lista_pdf_opcoes(self, lista_id: int):
        return pdf_lista.opcoes_salvas(self._listas.banco, self._listas.obter(int(lista_id)))

    @endpoint(PedidoPdfLista)
    def lista_pdf(self, dados: PedidoPdfLista):
        lista = self._listas.obter(dados.lista_id)
        pagina = pdf_lista.montar_html(lista, dados, self._logo_pdf())
        pdf_lista.lembrar(self._listas.banco, dados)
        return self._salvar_pdf(f"Números - {dados.titulo}", pagina)

    @endpoint(PedidoComprovante)
    def sorteio_comprovante(self, dados: PedidoComprovante):
        sorteio, elegiveis = self._sorteios.elegiveis_de(dados.sorteio_id)
        integro = self._sorteios.verificar(dados.sorteio_id)["valido"]
        pagina = pdf_resultado.montar_html(sorteio, elegiveis, integro, self._logo_pdf(), dados.incluir_concorrentes)
        return self._salvar_pdf(f"Resultado - {sorteio.titulo or sorteio.lista_nome}", pagina)

    def _logo_pdf(self) -> bytes | None:
        arq = self._cfg.ui / "assets" / "logo-branca.png"
        return arq.read_bytes() if arq.is_file() else None

    def _salvar_pdf(self, base: str, pagina: str) -> dict[str, str] | None:
        nome = planilhas.nome_arquivo(base).removesuffix(".xlsx") + ".pdf"
        caminho = self._dialogo(30, directory=str(self._cfg.exportacoes), save_filename=nome, file_types=("PDF (*.pdf)",))
        if not caminho:
            return None
        destino = Path(caminho)
        if destino.suffix.lower() != ".pdf":
            destino = destino.with_name(destino.name + ".pdf")
        try:
            pdf_lista.html_para_pdf(pagina, destino)
        except PermissionError:
            raise ErroNegocio("Não consegui gravar: o PDF está aberto em outro programa? Feche e tente de novo.") from None
        self._arquivos_gerados.add(str(destino))
        return {"caminho": str(destino), "nome": destino.name}

    @endpoint()
    def historico_exportar(self):
        dados = self._sorteios.historico()
        if not dados:
            raise ErroNegocio("Ainda não há sorteios para exportar.")
        return self._salvar(planilhas.nome_arquivo("Historico de sorteios"), lambda d: planilhas.exportar_historico(dados, d))

    @endpoint()
    def abrir_arquivo(self, caminho: str) -> bool:
        # Só abre arquivos que o próprio app gerou nesta sessão.
        if caminho not in self._arquivos_gerados or not Path(caminho).is_file():
            raise ErroNegocio("Arquivo não disponível.")
        os.startfile(caminho)  # noqa: S606 - caminho controlado pelo app
        return True

    @endpoint()
    def abrir_pasta_dados(self) -> bool:
        os.startfile(self._cfg.dados)  # noqa: S606
        return True

    @endpoint()
    def abrir_pasta_temas(self) -> bool:
        os.startfile(self._cfg.temas)  # noqa: S606
        return True

    # ------------------------------------------------------------ sorteios
    @endpoint(PedidoSorteio)
    def sortear(self, pedido: PedidoSorteio):
        return self._sorteios.sortear(pedido, tema=self._temas.id_vigente())

    @endpoint()
    def historico(self):
        return self._sorteios.historico()

    @endpoint(PedidoRefazer)
    def sorteio_refazer(self, dados: PedidoRefazer):
        return self._sorteios.refazer(dados)

    @endpoint()
    def sorteio_verificar(self, sorteio_id: int):
        return self._sorteios.verificar(int(sorteio_id))

    # --------------------------------------------------------------- temas
    @endpoint()
    def tema(self, tema_id: str):
        return self._temas.carregar(str(tema_id))

    @endpoint(AjustesTema)
    def ajustes_salvar(self, dados: AjustesTema):
        return {"ajustes": self._temas.salvar_ajustes(dados), "tema": self._temas.vigente()}

    # ------------------------------------------------------- amigo secreto
    @endpoint()
    def amigo_grupos(self):
        return self._amigo.grupos()

    @endpoint()
    def amigo_grupo(self, grupo_id: int):
        return self._amigo.obter(int(grupo_id))

    @endpoint(NovoGrupoAmigo)
    def amigo_grupo_criar(self, dados: NovoGrupoAmigo):
        return self._amigo.criar(dados)

    @endpoint(EdicaoGrupoAmigo)
    def amigo_grupo_editar(self, dados: EdicaoGrupoAmigo):
        return self._amigo.editar(dados)

    @endpoint()
    def amigo_grupo_excluir(self, grupo_id: int) -> bool:
        self._amigo.excluir(int(grupo_id))
        return True

    @endpoint(NovoAmigo)
    def amigo_participante_adicionar(self, dados: NovoAmigo):
        return self._amigo.adicionar(dados)

    @endpoint(EdicaoAmigo)
    def amigo_participante_editar(self, dados: EdicaoAmigo):
        return self._amigo.editar_participante(dados)

    @endpoint()
    def amigo_participante_remover(self, participante_id: int) -> bool:
        self._amigo.remover_participante(int(participante_id))
        return True

    @endpoint(LoteAmigos)
    def amigo_participantes_lote(self, dados: LoteAmigos):
        return self._amigo.adicionar_lote(dados)

    @endpoint()
    def amigo_importar(self, grupo_id: int):
        caminho = self._dialogo(
            10,
            directory=str(Path.home() / "Documents"),
            file_types=("Planilhas (*.xlsx;*.csv)", "Excel (*.xlsx)", "CSV (*.csv)"),
        )
        if not caminho:
            return None
        relatorio = self._amigo.adicionar_entradas(int(grupo_id), planilhas.ler_amigos(caminho))
        return {**asdict(relatorio), "arquivo": Path(caminho).name}

    @endpoint()
    def amigo_sortear(self, grupo_id: int):
        return self._amigo.sortear(int(grupo_id))

    @endpoint()
    def amigo_desfazer(self, grupo_id: int):
        return self._amigo.desfazer(int(grupo_id))

    @endpoint()
    def amigo_revelar(self, participante_id: int):
        # Único caminho que expõe um resultado, uma pessoa por vez.
        return self._amigo.revelar(int(participante_id))

    @endpoint()
    def amigo_verificar(self, grupo_id: int):
        return self._amigo.verificar(int(grupo_id))

    # ------------------------------------------------------------- e-mail
    @endpoint()
    def email_config(self):
        return self._correio.config()

    @endpoint(ConfigEmail)
    def email_salvar(self, dados: ConfigEmail):
        return self._correio.salvar(dados)

    @endpoint(PedidoTesteEmail)
    def email_testar(self, dados: PedidoTesteEmail) -> bool:
        self._correio.testar(dados.destino)
        return True

    @endpoint(PedidoEnvio)
    def amigo_enviar(self, dados: PedidoEnvio):
        return self._correio.iniciar(dados)

    @endpoint()
    def amigo_enviar_estado(self):
        return self._correio.estado()

    # ------------------------------------- levar para outro computador
    def _salvar_pacote(self, nome: str, ext: str, descricao: str, pacote: dict[str, Any]) -> dict[str, str] | None:
        caminho = self._dialogo(30, directory=str(self._cfg.exportacoes), save_filename=nome,
                                file_types=(f"{descricao} (*{ext})",))
        if not caminho:
            return None
        destino = Path(caminho)
        if destino.suffix.lower() != ext:
            destino = destino.with_name(destino.name + ext)
        try:
            tr.gravar(destino, pacote)
        except PermissionError:
            raise ErroNegocio("Não consegui gravar neste local. Escolha outra pasta.") from None
        self._arquivos_gerados.add(str(destino))
        return {"caminho": str(destino), "nome": destino.name}

    def _abrir_pacote(self, ext: str, descricao: str) -> str | None:
        return self._dialogo(10, directory=str(Path.home() / "Documents"), file_types=(f"{descricao} (*{ext})",))

    @endpoint(PedidoExportarLista)
    def lista_exportar_arquivo(self, dados: PedidoExportarLista):
        pacote = self._transferencia.exportar_lista(dados.lista_id, dados.incluir_sorteios)
        return self._salvar_pacote(tr.nome_arquivo(f"Lista {pacote['dados']['nome']}", tr.EXT_LISTA), tr.EXT_LISTA,
                                   "Lista do Sorteios Azevedo", pacote)

    @endpoint()
    def lista_importar_arquivo(self):
        caminho = self._abrir_pacote(tr.EXT_LISTA, "Lista do Sorteios Azevedo")
        return self._transferencia.importar_lista(caminho) if caminho else None

    @endpoint(PedidoExportarGrupo)
    def amigo_exportar_arquivo(self, dados: PedidoExportarGrupo):
        pacote = self._transferencia.exportar_grupo(dados.grupo_id, dados.incluir_resultado)
        return self._salvar_pacote(tr.nome_arquivo(f"Amigo secreto {pacote['dados']['nome']}", tr.EXT_AMIGO), tr.EXT_AMIGO,
                                   "Amigo secreto do Sorteios Azevedo", pacote)

    @endpoint()
    def amigo_importar_arquivo(self):
        caminho = self._abrir_pacote(tr.EXT_AMIGO, "Amigo secreto do Sorteios Azevedo")
        return self._transferencia.importar_grupo(caminho) if caminho else None

    @endpoint()
    def pacote_resumo(self):
        return self._transferencia.resumo_para_exportar()

    @endpoint(PedidoExportarPacote)
    def pacote_exportar(self, dados: PedidoExportarPacote):
        pacote = self._transferencia.exportar_pacote(dados.lista_ids, dados.grupo_ids, dados.incluir_sorteios, dados.incluir_resultado)
        nome = tr.nome_arquivo("Sorteios Azevedo - dados", tr.EXT_PACOTE)
        res = self._salvar_pacote(nome, tr.EXT_PACOTE, "Pacote do Sorteios Azevedo", pacote)
        if res:
            res["listas"] = len(pacote["dados"]["listas"])
            res["grupos"] = len(pacote["dados"]["amigos"])
        return res

    @endpoint()
    def pacote_importar(self):
        caminho = self._abrir_pacote(tr.EXT_PACOTE, "Pacote do Sorteios Azevedo")
        return self._transferencia.importar_pacote(caminho) if caminho else None

    @endpoint()
    def abrir_pasta_de(self, caminho: str) -> bool:
        """Mostra no Explorer um arquivo exportado (só os que o app acabou de gravar)."""
        p = Path(caminho)
        if caminho not in self._arquivos_gerados or not p.is_file():
            raise ErroNegocio("Arquivo não disponível.")
        os.startfile(p.parent)  # noqa: S606
        return True

    # --------------------------------------------------------- atualização
    @endpoint()
    def atualizacao_verificar(self):
        if not self._atualizador:
            return {"suportado": False, "motivo": "Atualização indisponível nesta instalação."}
        try:
            return self._atualizador.verificar()
        except ErroAtualizacao as e:
            raise ErroNegocio(str(e)) from None

    @endpoint()
    def atualizacao_aplicar(self):
        """Baixa a versão mais nova do GitHub e reinicia o app (a janela fecha e abre de novo sozinha)."""
        if not self._atualizador:
            raise ErroNegocio("Atualização indisponível nesta instalação.")
        if self._correio and self._correio.estado().get("ativo"):
            raise ErroNegocio("Há um envio de e-mails em andamento. Espere terminar para atualizar.")
        try:
            r = self._atualizador.aplicar()
        except ErroAtualizacao as e:
            raise ErroNegocio(str(e)) from None
        if r["reiniciar"]:
            try:
                self._atualizador.reiniciar()
            except ErroAtualizacao as e:
                raise ErroNegocio(str(e)) from None
            threading.Timer(2.0, lambda: self._janela.destroy()).start()  # dá tempo da tela mostrar o aviso
        return r

    # -------------------------------------------------------------- janela
    @endpoint()
    def janela_minimizar(self) -> bool:
        self._janela.minimize()
        return True

    @endpoint()
    def janela_maximizar(self) -> bool:
        # Janela sem borda: "maximizar" = ocupar a área útil; "restaurar" = janela centralizada.
        x, y, w, h = self._area
        if self._maximizada:
            rw, rh = min(1280, w - 80), min(800, h - 60)
            self._janela.resize(rw, rh)
            self._janela.move(x + (w - rw) // 2, y + (h - rh) // 2)
        else:
            from ..desktop.windows import encaixar_na_area

            if not encaixar_na_area(self._janela):
                self._janela.move(x, y)
                self._janela.resize(w, h)
        self._maximizada = not self._maximizada
        return self._maximizada

    @endpoint()
    def janela_tela_cheia(self) -> bool:
        self._janela.toggle_fullscreen()
        return True

    @endpoint()
    def janela_fechar(self) -> bool:
        self._janela.destroy()
        return True
