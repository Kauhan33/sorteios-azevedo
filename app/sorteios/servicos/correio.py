"""Envio do resultado do amigo secreto por e-mail (SMTP).

- Configuração (servidor, porta, segurança, usuário, remetente) fica no banco;
  a SENHA fica no Gerenciador de Credenciais do Windows (ver infra/segredos.py).
- O envio roda numa thread, com uma conexão só para todas as mensagens; a tela
  acompanha o andamento por ``estado()``.
- Cada mensagem leva só o resultado de UMA pessoa. Nada do que é enviado é gravado
  no log (nem nomes, nem e-mails), apenas o número do participante em caso de falha.
"""
from __future__ import annotations

import html
import logging
import re
import smtplib
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from email.headerregistry import Address
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from ..dominio.modelos import ConfigEmail, ErroNegocio, PedidoEnvio
from ..infra.banco import Banco
from ..infra.repositorios import Ajustes
from ..infra.segredos import Segredos
from .amigo import ServicoAmigo

log = logging.getLogger(__name__)

CHAVE_CONFIG = "email_smtp"
SEGREDO_SENHA = "smtp"
INTERVALO_ENTRE_ENVIOS = 0.35  # s: evita limite de taxa de servidores de e-mail
TIMEOUT = 30

BORDO, OURO = "#7A1232", "#C9A24A"


# ------------------------------------------------------------------ mensagens
def _linha(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip()


def _primeiro_nome(nome: str) -> str:
    return _linha(nome).split(" ")[0] if nome.strip() else ""


def _paragrafos(texto: str) -> str:
    blocos = [b.strip() for b in re.split(r"\n\s*\n|\r\n\s*\r\n", texto.strip()) if b.strip()]
    return "".join(
        f'<p style="margin:0 0 12px;color:#3b3336;font-size:14.5px;line-height:1.55">'
        f'{html.escape(b).replace(chr(10), "<br>")}</p>'
        for b in blocos
    )


def montar_mensagem(
    cfg: dict[str, Any], *, grupo: str, mensagem: str, nome: str, email: str, amigo_nome: str, amigo_setor: str,
    logo: bytes | None = None,
) -> EmailMessage:
    """Monta o e-mail (texto + HTML com a marca da Azevedo). Tudo que vem do usuário é escapado."""
    grupo, nome, amigo_nome, amigo_setor = _linha(grupo), _linha(nome), _linha(amigo_nome), _linha(amigo_setor)
    msg = EmailMessage()
    msg["Subject"] = f"Seu amigo secreto: {grupo}"
    msg["From"] = Address(_linha(cfg.get("remetente_nome", "")) or "Azevedo Contábil", addr_spec=cfg["remetente_email"])
    msg["To"] = Address(nome, addr_spec=email)

    setor_txt = f" ({amigo_setor})" if amigo_setor else ""
    extra_txt = f"\n{mensagem.strip()}\n" if mensagem.strip() else ""
    msg.set_content(
        f"Olá, {_primeiro_nome(nome)}!\n\n"
        f"O sorteio do amigo secreto \"{grupo}\" foi realizado.\n\n"
        f"Seu amigo secreto é: {amigo_nome}{setor_txt}\n"
        f"{extra_txt}\n"
        "Guarde segredo: não conte a ninguém quem você tirou.\n\n"
        "Azevedo Contábil\n"
    )

    e = html.escape
    cabecalho = (
        '<img src="cid:logo-azevedo" width="170" alt="Azevedo Contábil" style="display:block;margin:0 auto">'
        if logo else f'<span style="color:#fff;font-size:22px;font-weight:600">Azevedo Contábil</span>'
    )
    corpo = f"""<!doctype html>
<html lang="pt-BR"><body style="margin:0;background:#F3F1F2">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F3F1F2"><tr><td align="center" style="padding:24px 12px">
 <table role="presentation" width="560" cellpadding="0" cellspacing="0" style="width:100%;max-width:560px;background:#ffffff;border-radius:14px;overflow:hidden;font-family:'Segoe UI',Arial,sans-serif">
  <tr><td align="center" style="background:{BORDO};padding:26px 20px">{cabecalho}</td></tr>
  <tr><td style="height:3px;line-height:3px;font-size:0;background:{OURO}">&nbsp;</td></tr>
  <tr><td style="padding:30px 32px 10px">
   <p style="margin:0 0 12px;color:#1e191b;font-size:16px">Olá, <b>{e(_primeiro_nome(nome))}</b>!</p>
   <p style="margin:0 0 4px;color:#3b3336;font-size:14.5px;line-height:1.55">O sorteio do amigo secreto <b>{e(grupo)}</b> foi realizado. Você tirou:</p>
   <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:18px 0"><tr><td align="center" style="background:#FBF4E1;border:1px solid #EFDDAA;border-radius:12px;padding:22px 16px">
    <div style="font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:#7a5a10">Seu amigo secreto é</div>
    <div style="font-size:26px;font-weight:600;color:{BORDO};margin-top:8px">{e(amigo_nome)}</div>
    {f'<div style="color:#5d5558;margin-top:4px;font-size:14px">{e(amigo_setor)}</div>' if amigo_setor else ''}
   </td></tr></table>
   {_paragrafos(mensagem)}
   <p style="margin:6px 0 0;color:#3b3336;font-size:14.5px;line-height:1.55"><b>Guarde segredo:</b> não conte a ninguém quem você tirou.</p>
  </td></tr>
  <tr><td style="padding:22px 32px 28px;color:#958c8f;font-size:12px">Mensagem automática do Sorteios Azevedo · Azevedo Contábil</td></tr>
 </table>
</td></tr></table></body></html>"""
    msg.add_alternative(corpo, subtype="html")
    if logo:
        msg.get_payload()[1].add_related(logo, "image", "png", cid="<logo-azevedo>")
    return msg


# --------------------------------------------------------------------- erros
def traduzir_erro(e: BaseException) -> str:
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return "O servidor recusou o usuário ou a senha. Confira os dados (alguns serviços exigem uma “senha de aplicativo”)."
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "O servidor recusou o endereço do destinatário."
    if isinstance(e, smtplib.SMTPSenderRefused):
        return "O servidor recusou o e-mail do remetente. Ele precisa ser da conta usada no login."
    if isinstance(e, smtplib.SMTPNotSupportedError):
        return "O servidor não aceita essa forma de segurança ou de login. Troque a opção de segurança."
    if isinstance(e, smtplib.SMTPServerDisconnected):
        return "O servidor encerrou a conexão. Confira a porta e a opção de segurança."
    if isinstance(e, (ssl.SSLCertVerificationError,)):
        return "O certificado de segurança do servidor não é confiável para este computador."
    if isinstance(e, ssl.SSLError):
        return "Falha na conexão segura. Confira a porta e a opção de segurança (SSL/TLS ou STARTTLS)."
    if isinstance(e, socket.gaierror):
        return "Servidor não encontrado. Confira o endereço do servidor e a conexão com a internet."
    if isinstance(e, (TimeoutError, socket.timeout)):
        return "O servidor demorou demais para responder. Confira a porta e a segurança."
    if isinstance(e, ConnectionRefusedError):
        return "Conexão recusada. Confira o endereço do servidor e a porta."
    if isinstance(e, UnicodeEncodeError):
        return "A senha tem caracteres que o envio automático não aceita (acentos, por exemplo)."
    if isinstance(e, smtplib.SMTPResponseException):
        return f"O servidor respondeu com erro {e.smtp_code}."
    if isinstance(e, OSError):
        return "Não foi possível conectar ao servidor de e-mail. Confira a rede, a porta e a segurança."
    return "Falha ao enviar o e-mail."


# ----------------------------------------------------------------- andamento
@dataclass(slots=True)
class Andamento:
    grupo_id: int
    total: int
    feitos: int = 0
    ok: int = 0
    falhas: int = 0
    ativo: bool = True
    atual: str = ""
    erro_geral: str = ""
    falhas_detalhe: list[dict] = field(default_factory=list)


class ServicoCorreio:
    def __init__(self, banco: Banco, amigo: ServicoAmigo, segredos: Segredos, logo: Path | None = None) -> None:
        self.banco = banco
        self.amigo = amigo
        self.segredos = segredos
        self.logo = logo
        self._lock = threading.Lock()
        self._andamento: Andamento | None = None

    # ------------------------------------------------------------ configuração
    def _ler_config(self) -> dict[str, Any] | None:
        with self.banco.leitura() as con:
            return Ajustes.ler(con).get(CHAVE_CONFIG)

    def config(self) -> dict[str, Any]:
        """Configuração para a tela. Nunca devolve a senha, só se existe uma guardada."""
        cfg = self._ler_config()
        if not cfg:
            return {"configurado": False, "tem_senha": False}
        return {**cfg, "configurado": True, "tem_senha": self._senha() is not None}

    def _senha(self) -> str | None:
        try:
            return self.segredos.ler(SEGREDO_SENHA)
        except OSError:
            log.exception("Não consegui ler a senha do cofre do Windows")
            return None

    def salvar(self, dados: ConfigEmail) -> dict[str, Any]:
        if dados.senha:
            try:
                self.segredos.gravar(SEGREDO_SENHA, dados.senha)
            except (OSError, ValueError):
                log.exception("Não consegui gravar a senha no cofre do Windows")
                raise ErroNegocio("Não consegui guardar a senha no Windows. Tente de novo.") from None
        elif dados.usuario and self._senha() is None:
            raise ErroNegocio("Informe a senha da conta de e-mail.")
        if not dados.usuario:
            self.segredos.apagar(SEGREDO_SENHA)  # sem login, não há senha para guardar
        cfg = dados.model_dump(exclude={"senha"})
        with self.banco.transacao() as con:
            Ajustes.gravar(con, {CHAVE_CONFIG: cfg})
        return self.config()

    def _config_pronta(self) -> tuple[dict[str, Any], str]:
        cfg = self._ler_config()
        if not cfg:
            raise ErroNegocio("Configure o e-mail antes de enviar (botão “E-mail”).")
        senha = self._senha() or ""
        if cfg.get("usuario") and not senha:
            raise ErroNegocio("A senha do e-mail não está salva neste computador. Abra “E-mail” e informe-a de novo.")
        return cfg, senha

    # ------------------------------------------------------------------ conexão
    @staticmethod
    def _conectar(cfg: dict[str, Any], senha: str) -> smtplib.SMTP:
        contexto = ssl.create_default_context()
        host, porta = cfg["servidor"], int(cfg["porta"])
        local = socket.gethostname() or "localhost"
        if cfg["seguranca"] == "ssl":
            smtp: smtplib.SMTP = smtplib.SMTP_SSL(host, porta, timeout=TIMEOUT, context=contexto, local_hostname=local)
        else:
            smtp = smtplib.SMTP(host, porta, timeout=TIMEOUT, local_hostname=local)
        try:
            smtp.ehlo()
            if cfg["seguranca"] == "starttls":
                smtp.starttls(context=contexto)
                smtp.ehlo()
            if cfg.get("usuario"):
                smtp.login(cfg["usuario"], senha)
        except BaseException:
            try:
                smtp.close()
            except Exception:  # noqa: BLE001
                pass
            raise
        return smtp

    def _logo(self) -> bytes | None:
        try:
            return self.logo.read_bytes() if self.logo and self.logo.is_file() else None
        except OSError:
            return None

    # -------------------------------------------------------------------- teste
    def testar(self, destino: str) -> None:
        cfg, senha = self._config_pronta()
        msg = EmailMessage()
        msg["Subject"] = "Teste do Sorteios Azevedo"
        msg["From"] = Address(_linha(cfg.get("remetente_nome", "")) or "Azevedo Contábil", addr_spec=cfg["remetente_email"])
        msg["To"] = destino
        msg.set_content("Se você recebeu esta mensagem, o envio de e-mails do Sorteios Azevedo está configurado corretamente.")
        try:
            smtp = self._conectar(cfg, senha)
            try:
                smtp.send_message(msg)
            finally:
                try:
                    smtp.quit()
                except Exception:  # noqa: BLE001
                    smtp.close()
        except Exception as e:  # noqa: BLE001 - convertido em mensagem para o usuário
            log.warning("Teste de e-mail falhou: %s", type(e).__name__)
            raise ErroNegocio(traduzir_erro(e)) from None

    # -------------------------------------------------------------------- envio
    def estado(self) -> dict[str, Any]:
        with self._lock:
            a = self._andamento
            if not a:
                return {"ativo": False, "grupo_id": None, "total": 0, "feitos": 0, "ok": 0, "falhas": 0,
                        "atual": "", "erro_geral": "", "falhas_detalhe": []}
            return {"ativo": a.ativo, "grupo_id": a.grupo_id, "total": a.total, "feitos": a.feitos, "ok": a.ok,
                    "falhas": a.falhas, "atual": a.atual, "erro_geral": a.erro_geral,
                    "falhas_detalhe": list(a.falhas_detalhe)}

    def iniciar(self, pedido: PedidoEnvio) -> dict[str, Any]:
        cfg, senha = self._config_pronta()
        with self._lock:
            if self._andamento and self._andamento.ativo:
                raise ErroNegocio("Já existe um envio em andamento. Aguarde terminar.")
        grupo, itens = self.amigo.dados_para_envio(pedido.grupo_id, pedido.participante_ids, pedido.somente_pendentes)
        if not itens:
            raise ErroNegocio("Não há e-mails a enviar: todos já foram enviados ou as pessoas estão sem e-mail.")
        with self._lock:
            self._andamento = Andamento(grupo_id=pedido.grupo_id, total=len(itens))
        threading.Thread(
            target=self._executar, args=(cfg, senha, grupo.nome, grupo.mensagem, itens), name="envio-amigo-secreto", daemon=True
        ).start()
        return self.estado()

    def _executar(self, cfg: dict[str, Any], senha: str, grupo: str, mensagem: str, itens: list[dict]) -> None:
        logo = self._logo()
        smtp: smtplib.SMTP | None = None
        try:
            try:
                smtp = self._conectar(cfg, senha)
            except Exception as e:  # noqa: BLE001
                log.warning("Envio: falha ao conectar (%s)", type(e).__name__)
                with self._lock:
                    self._andamento.erro_geral = traduzir_erro(e)  # type: ignore[union-attr]
                return
            for item in itens:
                with self._lock:
                    self._andamento.atual = item["nome"]  # type: ignore[union-attr]
                erro = None
                try:
                    msg = montar_mensagem(
                        cfg, grupo=grupo, mensagem=mensagem, nome=item["nome"], email=item["email"],
                        amigo_nome=item["amigo_nome"], amigo_setor=item["amigo_setor"], logo=logo,
                    )
                    try:
                        smtp.send_message(msg)
                    except smtplib.SMTPServerDisconnected:  # conexão caiu no meio: reconecta uma vez
                        smtp = self._conectar(cfg, senha)
                        smtp.send_message(msg)
                except smtplib.SMTPServerDisconnected as e:
                    erro = traduzir_erro(e)
                except Exception as e:  # noqa: BLE001
                    log.warning("Envio: falha no participante %s (%s)", item["id"], type(e).__name__)
                    erro = traduzir_erro(e)
                self.amigo.marcar_envio(item["id"], erro)
                with self._lock:
                    a = self._andamento
                    a.feitos += 1  # type: ignore[union-attr]
                    if erro is None:
                        a.ok += 1  # type: ignore[union-attr]
                    else:
                        a.falhas += 1  # type: ignore[union-attr]
                        a.falhas_detalhe.append({"id": item["id"], "nome": item["nome"], "erro": erro})  # type: ignore[union-attr]
                time.sleep(INTERVALO_ENTRE_ENVIOS)
        except Exception:  # noqa: BLE001 - a thread nunca pode morrer calada
            log.exception("Envio de e-mails terminou com erro inesperado")
            with self._lock:
                self._andamento.erro_geral = "Erro inesperado durante o envio. Veja o log do app."  # type: ignore[union-attr]
        finally:
            if smtp is not None:
                try:
                    smtp.quit()
                except Exception:  # noqa: BLE001
                    smtp.close()
            with self._lock:
                self._andamento.ativo = False  # type: ignore[union-attr]
                self._andamento.atual = ""  # type: ignore[union-attr]
