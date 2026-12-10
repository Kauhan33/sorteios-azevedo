"""Testes do amigo secreto: motor, regras, privacidade, importação e envio por e-mail."""
import email
import email.policy
import json
import socketserver
import sqlite3
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import pytest
from openpyxl import Workbook

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

from sorteios.dominio.modelos import (  # noqa: E402
    ConfigEmail, EdicaoAmigo, EdicaoGrupoAmigo, ErroNegocio, LoteAmigos, NovoAmigo, NovoGrupoAmigo, PedidoEnvio,
)
from sorteios.infra.banco import Banco  # noqa: E402
from sorteios.infra.segredos import CofreEmMemoria  # noqa: E402
from sorteios.ponte.api import Api  # noqa: E402
from sorteios.servicos import correio as modulo_correio  # noqa: E402
from sorteios.servicos import motor, planilhas  # noqa: E402
from sorteios.servicos.amigo import ServicoAmigo, interpretar_texto  # noqa: E402
from sorteios.servicos.correio import ServicoCorreio  # noqa: E402
from sorteios.servicos.listas import ServicoListas  # noqa: E402
from sorteios.servicos.sorteios import ServicoSorteios  # noqa: E402
from sorteios.servicos.temas import ServicoTemas  # noqa: E402

PESSOAS = """Ana Souza; Fiscal; ana@exemplo.test
Bruno Lima; Contábil; bruno@exemplo.test
Camila Reis; DP; camila@exemplo.test
Diego Alves; TI; diego@exemplo.test
Eduarda Melo; Recepção
Fábio Cruz; Financeiro; fabio@exemplo.test"""


@pytest.fixture
def banco(tmp_path):
    return Banco(tmp_path / "t.db")


@pytest.fixture
def amigo(banco):
    return ServicoAmigo(banco)


def _grupo(amigo, texto=PESSOAS, nome="Natal 2026", **kw):
    g = amigo.criar(NovoGrupoAmigo(nome=nome, **kw))
    amigo.adicionar_lote(LoteAmigos(grupo_id=g.id, texto=texto))
    return amigo.obter(g.id)


def _resultado(amigo, g):
    """{quem: amigo} lido pelo único caminho público (revelar)."""
    return {p.nome: amigo.revelar(p.id)["amigo"]["nome"] for p in g.participantes}


# ------------------------------------------------------------------ motor
@pytest.mark.parametrize("n", [3, 4, 5, 7, 12, 30, 90])
@pytest.mark.parametrize("evitar", [True, False])
def test_motor_permutacao_sem_ponto_fixo(n, evitar):
    for _ in range(150):
        p = motor.sortear_amigos(n, motor.nova_semente(), evitar)
        assert sorted(p) == list(range(n))  # todos recebem exatamente um: ninguém repete, ninguém sobra
        assert all(p[i] != i for i in range(n))  # ninguém tira a si mesmo
        if evitar:
            assert all(p[p[i]] != i for i in range(n))  # sem troca direta


def test_motor_deterministico_e_depende_da_semente():
    s = motor.nova_semente()
    assert motor.sortear_amigos(20, s) == motor.sortear_amigos(20, s)
    assert motor.sortear_amigos(20, s) != motor.sortear_amigos(20, motor.nova_semente())


def test_motor_minimo_tres():
    with pytest.raises(ValueError):
        motor.sortear_amigos(2, motor.nova_semente())


def test_motor_uniforme_entre_as_validas():
    # n=3 tem só 2 resultados válidos (os dois ciclos); n=4 sem troca direta tem 6 (os ciclos de 4).
    c3 = Counter(tuple(motor.sortear_amigos(3, motor.nova_semente())) for _ in range(4000))
    assert len(c3) == 2 and all(1700 < v < 2300 for v in c3.values()), c3
    c4 = Counter(tuple(motor.sortear_amigos(4, motor.nova_semente(), True)) for _ in range(6000))
    assert len(c4) == 6 and all(800 < v < 1200 for v in c4.values()), c4
    # sem a regra, as duplas (A<->B) existem
    c4b = Counter(tuple(motor.sortear_amigos(4, motor.nova_semente(), False)) for _ in range(9000))
    assert len(c4b) == 9


# ------------------------------------------------------------------ texto
def test_interpretar_texto():
    r = interpretar_texto("Maria; Fiscal; maria@x.com\nJoão Lima <joao@x.com>\nAna\tDP\tana@x.com\n"
                          "Carlos; carlos@x.com\nSó Nome; Setor\nquebrado@x\nPedro pedro@x.com.br\n\n")
    assert [(e.nome, e.setor, e.email) for e in r[:4]] == [
        ("Maria", "Fiscal", "maria@x.com"), ("João Lima", "", "joao@x.com"),
        ("Ana", "DP", "ana@x.com"), ("Carlos", "", "carlos@x.com")]
    assert (r[4].nome, r[4].setor, r[4].email) == ("Só Nome", "Setor", "")
    assert r[5] == "quebrado@x"
    assert (r[6].nome, r[6].email) == ("Pedro", "pedro@x.com.br")


def test_lote_relatorio(amigo):
    g = amigo.criar(NovoGrupoAmigo(nome="G"))
    rel = amigo.adicionar_lote(LoteAmigos(grupo_id=g.id, texto="Ana; DP; a@x.com\nAna Lima; b@x.com\nana; DP; c@x.com\nZé; DP; a@x.com\nruim@@x"))
    assert rel.adicionados == 4
    assert rel.nomes_repetidos == ["ana"]
    assert rel.emails_repetidos == ["a@x.com"]
    assert len(rel.ignorados) == 1


# ------------------------------------------------------------------ regras
def test_sorteio_completo_sem_repetir_e_sem_sobrar(amigo):
    g = _grupo(amigo)
    assert g.total == 6 and g.sem_email == 1 and g.sorteado_em is None
    g = amigo.sortear(g.id)
    assert g.sorteado_em
    res = _resultado(amigo, g)
    nomes = {p.nome for p in g.participantes}
    assert set(res) == nomes and set(res.values()) == nomes  # todo mundo dá e recebe exatamente um
    assert all(quem != amigo_ for quem, amigo_ in res.items())
    assert all(res[res[a]] != a for a in res)  # sem troca direta (padrão)


def test_minimo_de_pessoas(amigo):
    g = _grupo(amigo, "Ana\nBruno")
    with pytest.raises(ErroNegocio, match="pelo menos 3"):
        amigo.sortear(g.id)
    amigo.adicionar(NovoAmigo(grupo_id=g.id, nome="Carla"))
    amigo.sortear(g.id)


def test_nao_sorteia_duas_vezes_e_desfazer_libera(amigo):
    g = amigo.sortear(_grupo(amigo).id)
    with pytest.raises(ErroNegocio, match="já foi sorteado"):
        amigo.sortear(g.id)
    antes = _resultado(amigo, g)
    g = amigo.desfazer(g.id)
    assert g.sorteado_em is None
    with pytest.raises(ErroNegocio, match="ainda não foi realizado"):
        amigo.revelar(g.participantes[0].id)
    g = amigo.sortear(g.id)
    assert set(_resultado(amigo, g).values()) == set(antes.values())  # continua válido


def test_travado_depois_do_sorteio(amigo):
    g = amigo.sortear(_grupo(amigo).id)
    with pytest.raises(ErroNegocio, match="Desfaça o sorteio"):
        amigo.adicionar(NovoAmigo(grupo_id=g.id, nome="Novo"))
    with pytest.raises(ErroNegocio, match="Desfaça o sorteio"):
        amigo.remover_participante(g.participantes[0].id)
    with pytest.raises(ErroNegocio, match="Desfaça o sorteio"):
        amigo.adicionar_lote(LoteAmigos(grupo_id=g.id, texto="Mais Um"))
    # corrigir nome/setor/e-mail é permitido e não muda os pares
    antes = _resultado(amigo, g)
    p = g.participantes[0]
    amigo.editar_participante(EdicaoAmigo(id=p.id, nome=p.nome + " Corrigida", setor="X", email="novo@exemplo.test"))
    depois = _resultado(amigo, amigo.obter(g.id))
    renomeado = {(k.replace(p.nome, p.nome + " Corrigida")): v.replace(p.nome, p.nome + " Corrigida") for k, v in antes.items()}
    assert depois == renomeado


def test_regra_nao_muda_depois_do_sorteio(amigo):
    g = amigo.sortear(_grupo(amigo, evitar_troca_direta=True).id)
    g = amigo.editar(EdicaoGrupoAmigo(id=g.id, nome="Outro nome", evitar_troca_direta=False))
    assert g.evitar_troca_direta is True and g.nome == "Outro nome"
    assert amigo.verificar(g.id)["integro"]


def test_nome_de_grupo_unico(amigo):
    amigo.criar(NovoGrupoAmigo(nome="Natal"))
    with pytest.raises(ErroNegocio, match="Já existe"):
        amigo.criar(NovoGrupoAmigo(nome="natal"))


def test_excluir_grupo_leva_os_participantes(amigo, banco):
    g = amigo.sortear(_grupo(amigo).id)
    amigo.excluir(g.id)
    with banco.leitura() as con:
        assert con.execute("SELECT COUNT(*) FROM amigo_participante").fetchone()[0] == 0


# ------------------------------------------------------------- verificação
def test_verificacao_integra_e_detecta_adulteracao(amigo, banco):
    g = amigo.sortear(_grupo(amigo).id)
    v = amigo.verificar(g.id)
    assert v == {"integro": True, "problemas": [], "pessoas": 6}
    a, b = g.participantes[0].id, g.participantes[1].id
    with banco.transacao() as con:  # alguém mexe no banco: A passa a ter tirado a si mesmo
        con.execute("UPDATE amigo_participante SET tirou_id = ? WHERE id = ?", (a, a))
    v = amigo.verificar(g.id)
    assert not v["integro"] and v["problemas"]
    assert b  # (apenas para usar a variável)


def test_verificacao_detecta_troca_de_pares(amigo, banco):
    g = amigo.sortear(_grupo(amigo).id)
    ids = [p.id for p in g.participantes]
    with banco.transacao() as con:  # troca dois alvos: continua uma permutação válida, mas não é a da semente
        x, y = (con.execute("SELECT tirou_id FROM amigo_participante WHERE id = ?", (i,)).fetchone()[0] for i in ids[:2])
        con.execute("UPDATE amigo_participante SET tirou_id = ? WHERE id = ?", (y, ids[0]))
        con.execute("UPDATE amigo_participante SET tirou_id = ? WHERE id = ?", (x, ids[1]))
    v = amigo.verificar(g.id)
    # se a troca criou autotiro já cai no problema anterior; senão cai na conferência com a semente
    assert not v["integro"]


# ------------------------------------------------------------- privacidade
def test_listagens_nunca_expoem_os_pares(banco, tmp_path):
    amigo = ServicoAmigo(banco)
    api = Api(None, ServicoListas(banco), ServicoSorteios(banco), ServicoTemas(RAIZ / "temas", banco), amigo,
              ServicoCorreio(banco, amigo, CofreEmMemoria()))
    g = _grupo(amigo)
    api.amigo_sortear(g.id)
    for resposta in (api.amigo_grupo(g.id), api.amigo_grupos(), api.amigo_sortear.__self__.amigo_verificar(g.id)):
        texto = json.dumps(resposta)
        assert "tirou" not in texto and "semente" not in texto and "impressao" not in texto
    with banco.leitura() as con:
        semente = con.execute("SELECT semente FROM amigo_grupo WHERE id = ?", (g.id,)).fetchone()[0]
    assert semente and semente not in json.dumps(api.amigo_grupo(g.id))


def test_revelar_so_devolve_uma_pessoa(banco):
    amigo = ServicoAmigo(banco)
    api = Api(None, ServicoListas(banco), ServicoSorteios(banco), ServicoTemas(RAIZ / "temas", banco), amigo,
              ServicoCorreio(banco, amigo, CofreEmMemoria()))
    g = _grupo(amigo)
    assert api.amigo_revelar(g.participantes[0].id)["erro"] == "O sorteio ainda não foi realizado."
    api.amigo_sortear(g.id)
    r = api.amigo_revelar(g.participantes[0].id)
    assert r["ok"] and set(r["dados"]) == {"quem", "amigo"} and set(r["dados"]["amigo"]) == {"nome", "setor"}
    assert api.amigo_revelar(99999)["erro"] == "Participante não encontrado."


def test_validacoes_da_api(banco):
    amigo = ServicoAmigo(banco)
    api = Api(None, ServicoListas(banco), ServicoSorteios(banco), ServicoTemas(RAIZ / "temas", banco), amigo,
              ServicoCorreio(banco, amigo, CofreEmMemoria()))
    g = api.amigo_grupo_criar({"nome": "Teste"})["dados"]
    r = api.amigo_participante_adicionar({"grupo_id": g["id"], "nome": "Ana", "email": "isso-nao-e-email"})
    assert not r["ok"] and r["erro"].startswith("E-mail:")
    assert api.amigo_participante_adicionar({"grupo_id": g["id"], "nome": "", "email": ""})["erro"] == "Nome: preencha este campo."
    ok = api.amigo_participante_adicionar({"grupo_id": g["id"], "nome": "Ana", "setor": "DP", "email": " ana@x.com "})
    assert ok["ok"] and ok["dados"]["email"] == "ana@x.com"
    # injeção de cabeçalho por e-mail com quebra de linha
    assert not api.amigo_participante_adicionar({"grupo_id": g["id"], "nome": "Zé", "email": "a@x.com\nBcc: b@x.com"})["ok"]


def test_ajustes_do_tema_nao_vazam_config_de_email(banco):
    amigo = ServicoAmigo(banco)
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(ConfigEmail(servidor="smtp.exemplo.test", remetente_email="r@exemplo.test", seguranca="nenhuma", porta=25))
    assert "email_smtp" not in ServicoTemas(RAIZ / "temas", banco).ajustes()


# ------------------------------------------------------------- planilhas
def test_importar_planilha_com_cabecalho(amigo, tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.append(["Nome Completo", "Departamento", "E-mail"])
    ws.append(["Ana Souza", "Fiscal", "ana@exemplo.test"])
    ws.append(["Bruno Lima", "Contábil", ""])
    ws.append(["Carla Dias", "TI", "email-ruim"])
    ws.append(["", "", "sem-nome@exemplo.test"])
    arq = tmp_path / "equipe.xlsx"
    wb.save(arq)
    g = amigo.criar(NovoGrupoAmigo(nome="Planilha"))
    rel = amigo.adicionar_entradas(g.id, planilhas.ler_amigos(arq))
    assert rel.adicionados == 2 and rel.sem_email == 1 and len(rel.ignorados) == 2
    ps = amigo.obter(g.id).participantes
    assert [(p.nome, p.setor, p.email) for p in ps] == [("Ana Souza", "Fiscal", "ana@exemplo.test"), ("Bruno Lima", "Contábil", "")]


def test_importar_csv_sem_cabecalho(amigo, tmp_path):
    arq = tmp_path / "equipe.csv"
    arq.write_text("Ana Souza;ana@exemplo.test;Fiscal\nBruno Lima;bruno@exemplo.test;TI\n", encoding="utf-8")
    g = amigo.criar(NovoGrupoAmigo(nome="CSV"))
    amigo.adicionar_entradas(g.id, planilhas.ler_amigos(arq))
    assert [(p.nome, p.setor, p.email) for p in amigo.obter(g.id).participantes] == [
        ("Ana Souza", "Fiscal", "ana@exemplo.test"), ("Bruno Lima", "TI", "bruno@exemplo.test")]


# ===================================================================== e-mail
class _Smtp(socketserver.StreamRequestHandler):
    """Servidor SMTP mínimo (sem AUTH e sem TLS) que guarda as mensagens recebidas."""

    def handle(self):
        srv = self.server
        self.wfile.write(b"220 teste ESMTP\r\n")
        remetente, destinos = None, []
        while True:
            linha = self.rfile.readline()
            if not linha:
                return
            cmd = linha.decode("latin-1").strip()
            maiusc = cmd.upper()
            if maiusc.startswith("EHLO"):
                self.wfile.write(b"250-teste\r\n250 8BITMIME\r\n")
            elif maiusc.startswith("MAIL FROM"):
                remetente, destinos = cmd, []
                self.wfile.write(b"250 ok\r\n")
            elif maiusc.startswith("RCPT TO"):
                if any(r in cmd.lower() for r in srv.recusar):
                    self.wfile.write(b"550 caixa inexistente\r\n")
                else:
                    destinos.append(cmd)
                    self.wfile.write(b"250 ok\r\n")
            elif maiusc == "DATA":
                self.wfile.write(b"354 envie\r\n")
                dados = b""
                while True:
                    parte = self.rfile.readline()
                    if parte in (b".\r\n", b""):
                        break
                    dados += parte[1:] if parte.startswith(b"..") else parte
                srv.mensagens.append((remetente, destinos, dados))
                self.wfile.write(b"250 aceito\r\n")
            elif maiusc in ("RSET", "NOOP"):
                self.wfile.write(b"250 ok\r\n")
            elif maiusc == "QUIT":
                self.wfile.write(b"221 tchau\r\n")
                return
            else:
                self.wfile.write(b"502 nao implementado\r\n")


@pytest.fixture
def smtp():
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Smtp)
    srv.daemon_threads = True
    srv.mensagens, srv.recusar = [], []
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@pytest.fixture(autouse=True)
def _sem_pausa(monkeypatch):
    monkeypatch.setattr(modulo_correio, "INTERVALO_ENTRE_ENVIOS", 0)


def _config(smtp_srv, **kw):
    base = dict(servidor="127.0.0.1", porta=smtp_srv.server_address[1], seguranca="nenhuma",
                remetente_email="sorteios@exemplo.test", remetente_nome="Azevedo Contábil")
    return ConfigEmail(**{**base, **kw})


def _aguardar(correio, limite=10):
    fim = time.time() + limite
    while time.time() < fim:
        e = correio.estado()
        if not e["ativo"]:
            return e
        time.sleep(0.02)
    raise AssertionError("o envio não terminou")


def _texto(raw: bytes) -> str:
    m = email.message_from_bytes(raw, policy=email.policy.default)
    return m.get_body(("plain",)).get_content()


def test_config_guarda_senha_so_no_cofre(banco):
    cofre = CofreEmMemoria()
    correio = ServicoCorreio(banco, ServicoAmigo(banco), cofre)
    assert correio.config() == {"configurado": False, "tem_senha": False}
    cfg = correio.salvar(ConfigEmail(servidor="smtp.exemplo.test", usuario="u@exemplo.test", senha="S3nh@-Secreta",
                                     remetente_email="u@exemplo.test"))
    assert cfg["configurado"] and cfg["tem_senha"] and "senha" not in cfg
    assert cofre.ler("smtp") == "S3nh@-Secreta"
    with banco.leitura() as con:  # a senha não pode aparecer em nenhum valor do banco
        assert "S3nh@-Secreta" not in " ".join(r[0] for r in con.execute("SELECT valor FROM ajuste"))
    # salvar de novo sem senha mantém a guardada
    correio.salvar(ConfigEmail(servidor="outro.exemplo.test", usuario="u@exemplo.test", remetente_email="u@exemplo.test"))
    assert cofre.ler("smtp") == "S3nh@-Secreta" and correio.config()["servidor"] == "outro.exemplo.test"


def test_config_exige_senha_quando_ha_usuario(banco):
    correio = ServicoCorreio(banco, ServicoAmigo(banco), CofreEmMemoria())
    with pytest.raises(ErroNegocio, match="senha"):
        correio.salvar(ConfigEmail(servidor="smtp.exemplo.test", usuario="u@exemplo.test", remetente_email="u@exemplo.test"))


def test_enviar_sem_configurar(banco, amigo):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    g = amigo.sortear(_grupo(amigo).id)
    with pytest.raises(ErroNegocio, match="Configure o e-mail"):
        correio.iniciar(PedidoEnvio(grupo_id=g.id))


def test_envio_ponta_a_ponta(banco, amigo, smtp):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria(), logo=RAIZ / "app" / "ui" / "assets" / "logo-branca.png")
    correio.salvar(_config(smtp))
    g = _grupo(amigo, nome="Natal <2026>", mensagem="Valor: R$ 50,00\n\nTroca dia 18/12.")
    with pytest.raises(ErroNegocio, match="sorteio antes"):
        correio.iniciar(PedidoEnvio(grupo_id=g.id))
    g = amigo.sortear(g.id)
    esperado = _resultado(amigo, g)

    correio.iniciar(PedidoEnvio(grupo_id=g.id))
    fim = _aguardar(correio)
    assert (fim["total"], fim["ok"], fim["falhas"], fim["erro_geral"]) == (5, 5, 0, "")  # 1 pessoa está sem e-mail

    # cada pessoa recebeu só o próprio resultado, no próprio endereço
    por_destino = {}
    for _, destinos, raw in smtp.mensagens:
        assert len(destinos) == 1
        por_destino[destinos[0]] = raw
    assert len(por_destino) == 5
    for p in amigo.obter(g.id).participantes:
        if not p.email:
            continue  # sem e-mail: não recebe (os 5 destinos acima já provam que ninguém mais foi enviado)
        raw = next(r for d, r in por_destino.items() if p.email in d)
        m = email.message_from_bytes(raw, policy=email.policy.default)
        assert m["Subject"] == "Seu amigo secreto: Natal <2026>"
        assert p.email in m["To"] and "sorteios@exemplo.test" in m["From"]
        texto = _texto(raw)
        assert esperado[p.nome] in texto and "Troca dia 18/12." in texto
        html = m.get_body(("html",)).get_content()
        assert esperado[p.nome] in html and "&lt;2026&gt;" in html and "Natal <2026>" not in html
        outros = [n for n in esperado.values() if n != esperado[p.nome]]
        assert not any(n in texto for n in outros)  # nenhum outro resultado vazou na mensagem
        assert any(part.get_content_type() == "image/png" for part in m.walk())  # logo embutido

    com_envio = [p for p in amigo.obter(g.id).participantes if p.email_enviado_em]
    assert len(com_envio) == 5
    # só pendentes: nada a enviar
    with pytest.raises(ErroNegocio, match="Não há e-mails"):
        correio.iniciar(PedidoEnvio(grupo_id=g.id))
    # reenvio individual
    alvo = next(p for p in com_envio if p.nome == "Ana Souza")
    smtp.mensagens.clear()
    correio.iniciar(PedidoEnvio(grupo_id=g.id, participante_ids=[alvo.id], somente_pendentes=False))
    assert _aguardar(correio)["ok"] == 1 and len(smtp.mensagens) == 1


def test_falha_de_um_destinatario_nao_derruba_os_outros(banco, amigo, smtp):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(_config(smtp))
    smtp.recusar.append("bruno@")
    g = amigo.sortear(_grupo(amigo).id)
    correio.iniciar(PedidoEnvio(grupo_id=g.id))
    fim = _aguardar(correio)
    assert (fim["ok"], fim["falhas"]) == (4, 1)
    assert fim["falhas_detalhe"][0]["nome"] == "Bruno Lima" and "recusou" in fim["falhas_detalhe"][0]["erro"]
    ps = {p.nome: p for p in amigo.obter(g.id).participantes}
    assert ps["Bruno Lima"].email_enviado_em is None and ps["Bruno Lima"].email_erro
    assert ps["Ana Souza"].email_enviado_em
    # depois de corrigir (servidor aceita), "só pendentes" manda apenas a quem falta
    smtp.recusar.clear()
    smtp.mensagens.clear()
    correio.iniciar(PedidoEnvio(grupo_id=g.id))
    assert _aguardar(correio)["ok"] == 1 and "bruno@" in smtp.mensagens[0][1][0].lower()


def test_trocar_o_email_zera_o_envio(banco, amigo, smtp):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(_config(smtp))
    g = amigo.sortear(_grupo(amigo).id)
    correio.iniciar(PedidoEnvio(grupo_id=g.id))
    _aguardar(correio)
    p = next(p for p in amigo.obter(g.id).participantes if p.nome == "Ana Souza")
    amigo.editar_participante(EdicaoAmigo(id=p.id, nome=p.nome, setor=p.setor, email=p.email))  # igual: mantém
    assert amigo.obter(g.id).participantes[0].email_enviado_em
    amigo.editar_participante(EdicaoAmigo(id=p.id, nome=p.nome, setor=p.setor, email="ana.nova@exemplo.test"))
    novo = next(x for x in amigo.obter(g.id).participantes if x.id == p.id)
    assert novo.email_enviado_em is None


def test_desfazer_zera_envios(banco, amigo, smtp):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(_config(smtp))
    g = amigo.sortear(_grupo(amigo).id)
    correio.iniciar(PedidoEnvio(grupo_id=g.id))
    _aguardar(correio)
    g = amigo.desfazer(g.id)
    assert g.enviados == 0 and all(p.email_enviado_em is None for p in g.participantes)


def test_servidor_fora_do_ar(banco, amigo):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(ConfigEmail(servidor="127.0.0.1", porta=1, seguranca="nenhuma", remetente_email="s@exemplo.test"))
    g = amigo.sortear(_grupo(amigo).id)
    correio.iniciar(PedidoEnvio(grupo_id=g.id))
    fim = _aguardar(correio)
    assert fim["erro_geral"] and fim["ok"] == 0 and fim["feitos"] == 0
    with pytest.raises(ErroNegocio, match="conectar|recusada|Conexão"):
        correio.testar("alguem@exemplo.test")


def test_login_sem_suporte_do_servidor_vira_mensagem_clara(banco, amigo, smtp):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(_config(smtp, usuario="u@exemplo.test", senha="x"))
    with pytest.raises(ErroNegocio, match="não aceita"):
        correio.testar("alguem@exemplo.test")


def test_envio_de_teste(banco, amigo, smtp):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(_config(smtp))
    correio.testar("eu@exemplo.test")
    assert len(smtp.mensagens) == 1 and "eu@exemplo.test" in smtp.mensagens[0][1][0]
    assert "Teste do Sorteios Azevedo" in smtp.mensagens[0][2].decode()


def test_envio_unico_por_vez(banco, amigo, smtp, monkeypatch):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(_config(smtp))
    monkeypatch.setattr(modulo_correio, "INTERVALO_ENTRE_ENVIOS", 0.2)
    g = amigo.sortear(_grupo(amigo).id)
    correio.iniciar(PedidoEnvio(grupo_id=g.id))
    with pytest.raises(ErroNegocio, match="em andamento"):
        correio.iniciar(PedidoEnvio(grupo_id=g.id))
    _aguardar(correio)


def test_sem_vazamento_nos_logs(banco, amigo, smtp, caplog):
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria())
    correio.salvar(_config(smtp))
    smtp.recusar.append("bruno@")
    with caplog.at_level("DEBUG"):
        g = amigo.sortear(_grupo(amigo).id)
        correio.iniciar(PedidoEnvio(grupo_id=g.id))
        _aguardar(correio)
    registro = "\n".join(r.getMessage() for r in caplog.records)
    for nome in ("Ana Souza", "Bruno", "bruno@", "ana@exemplo.test"):
        assert nome not in registro


def test_migracao_v2_em_banco_antigo(tmp_path):
    """Um banco criado só com a v1 (versão 1.0.0 do app) é atualizado sem perder dados."""
    caminho = tmp_path / "antigo.db"
    from sorteios.infra import banco as modulo_banco

    con = sqlite3.connect(caminho)
    con.executescript("BEGIN;\n" + modulo_banco.MIGRACOES[0] + "\nPRAGMA user_version = 1;\nCOMMIT;")
    con.execute("INSERT INTO lista (nome, criada_em, atualizada_em) VALUES ('Antiga', 'x', 'x')")
    con.commit()
    con.close()
    b = Banco(caminho)
    with b.leitura() as con2:
        assert con2.execute("PRAGMA user_version").fetchone()[0] == len(modulo_banco.MIGRACOES)
        assert con2.execute("SELECT nome FROM lista").fetchone()[0] == "Antiga"
        con2.execute("SELECT * FROM amigo_grupo")
