"""Servidor de desenvolvimento: abre a interface num navegador comum, ligada ao
back end Python real (mesma classe Api do app), para testar telas sem empacotar.

    .venv/Scripts/python.exe ferramentas/servidor_dev.py [--porta 8765] [--demo]

--demo cria uma lista de exemplo. Use SORTEIOS_DADOS para apontar outra pasta
de dados (recomendado, para não misturar com os dados reais).
NÃO é usado pelo app em produção.
"""
from __future__ import annotations

import argparse
import json
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

from sorteios.config import carregar  # noqa: E402
from sorteios.dominio.modelos import LoteAmigos, LoteParticipantes, NovaLista, NovoGrupoAmigo  # noqa: E402
from sorteios.infra.banco import Banco  # noqa: E402
from sorteios.infra.segredos import CofreEmMemoria  # noqa: E402
from sorteios.ponte.api import Api  # noqa: E402
from sorteios.servicos.amigo import ServicoAmigo  # noqa: E402
from sorteios.servicos.correio import ServicoCorreio  # noqa: E402
from sorteios.servicos.listas import ServicoListas  # noqa: E402
from sorteios.servicos.sorteios import ServicoSorteios  # noqa: E402
from sorteios.servicos.temas import ServicoTemas  # noqa: E402

SHIM = b"""
window.pywebview = { api: new Proxy({}, { get: (_, m) => async (...args) => {
  const r = await fetch('/api/' + m, { method: 'POST', body: JSON.stringify(args) });
  return r.json();
} }) };
setTimeout(() => window.dispatchEvent(new Event('pywebviewready')));
"""

NOMES = """Ana Beatriz Souza; Fiscal
Bruno Henrique Lima; Contábil
Camila Ferreira; Departamento Pessoal
Diego Martins; TI
Eduarda Carvalho; Recepção
Fernanda Oliveira; Fiscal
Gabriel Almeida; Societário
Helena Ribeiro; Financeiro
Igor Santos; Contábil
Juliana Rocha; Departamento Pessoal
Karina Mendes; Fiscal
Lucas Pereira; Contábil
Mariana Costa; Financeiro
Nathalia Gomes; Recepção
Otávio Barbosa; Societário
Patrícia Araújo; Departamento Pessoal
Rafael Teixeira; Fiscal
Sabrina Moreira; Contábil
Thiago Nunes; Financeiro
Vanessa Cardoso; Fiscal
Wesley Duarte; TI
Yasmin Freitas; Contábil
Maria Aparecida dos Santos Albuquerque; Diretoria"""


class _JanelaFalsa:
    """Sem janela nativa. Para testar exportar/importar, aponte SORTEIOS_DEV_DIALOGO para uma pasta:
    salvar grava lá; abrir devolve o arquivo mais recente dela (nunca abre diálogo de verdade)."""

    def create_file_dialog(self, tipo, directory="", save_filename="", file_types=(), **kw):
        import os

        pasta = os.environ.get("SORTEIOS_DEV_DIALOGO")
        if not pasta:
            return None
        base = Path(pasta)
        if int(tipo) == 30:  # salvar
            return str(base / save_filename)
        arquivos = sorted((p for p in base.glob("*") if p.is_file()), key=lambda p: p.stat().st_mtime)
        return str(arquivos[-1]) if arquivos else None

    def __getattr__(self, nome):
        return lambda *a, **k: None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--porta", type=int, default=8765)
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args()

    cfg = carregar()
    banco = Banco(cfg.banco)
    listas = ServicoListas(banco)
    amigo = ServicoAmigo(banco)
    # Senha só em memória: o servidor de desenvolvimento nunca toca no cofre do Windows.
    correio = ServicoCorreio(banco, amigo, CofreEmMemoria(), logo=cfg.ui / "assets" / "logo-branca.png")
    import os

    from sorteios.desktop.atualizacao import Atualizador
    from sorteios.servicos.transferencia import ServicoTransferencia

    # O "Atualizar app" do servidor de desenvolvimento só age numa cópia de teste (SORTEIOS_DEV_REPO), nunca aqui.
    repo = Path(os.environ.get("SORTEIOS_DEV_REPO", cfg.dados / "sem-repo"))
    atualizador = Atualizador(raiz=repo, python=Path(sys.executable), pid=os.getpid())
    api = Api(cfg, listas, ServicoSorteios(banco), ServicoTemas(cfg.temas, banco), amigo, correio, atualizador,
              ServicoTransferencia(banco))
    api._vincular(_JanelaFalsa())
    if args.demo and not listas.listar():
        lst = listas.criar(NovaLista(nome="Confraternização 2026", descricao="Equipe Azevedo"))
        listas.adicionar_lote(LoteParticipantes(lista_id=lst.id, texto=NOMES))
    if args.demo and not amigo.grupos():
        g = amigo.criar(NovoGrupoAmigo(nome="Amigo Secreto de Natal 2026", descricao="Equipe Azevedo",
                                       mensagem="Valor sugerido: R$ 50,00.\n\nTroca dos presentes na confraternização, dia 18/12."))
        linhas = []
        for i, l in enumerate(NOMES.splitlines()[:14]):
            nome, setor = (x.strip() for x in l.split(";"))
            linhas.append(f"{nome}; {setor}; " + (f"pessoa{i + 1}@exemplo.test" if i != 5 else ""))
        amigo.adicionar_lote(LoteAmigos(grupo_id=g.id, texto="\n".join(linhas)))

    class Manipulador(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def end_headers(self):
            if "Cache-Control" not in "".join(map(str, self._headers_buffer)):
                self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                html = (cfg.ui / "index.html").read_bytes().replace(
                    b'<script type="module"', b'<script src="/__shim.js"></script>\n  <script type="module"', 1)
                return self._responder(200, html, "text/html; charset=utf-8")
            if self.path == "/__shim.js":
                return self._responder(200, SHIM, "text/javascript")
            return super().do_GET()

        def do_POST(self):
            metodo = self.path.removeprefix("/api/")
            corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"[]")
            fn = getattr(api, metodo, None) if not metodo.startswith("_") else None
            r = fn(*corpo) if fn else {"ok": False, "erro": f"método {metodo} inexistente"}
            self._responder(200, json.dumps(r, ensure_ascii=False).encode(), "application/json")

        def _responder(self, status, corpo, tipo):
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

    srv = ThreadingHTTPServer(("127.0.0.1", args.porta), partial(Manipulador, directory=str(cfg.ui)))
    print(f"Interface em http://127.0.0.1:{args.porta}  (dados: {cfg.dados})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
