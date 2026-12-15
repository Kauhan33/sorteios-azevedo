"""Mantém o cache da janela (WebView2) em dia com os arquivos da interface.

O WebView2 guarda no disco cópias do HTML, CSS e JS servidos pelo app. Como o servidor interno não manda
validadores de cache, depois de uma atualização (ou de mover a pasta) a janela pode misturar arquivos velhos
com novos e abrir sem estilo ou travada na tela de abertura. Aqui o cache é descartado sempre que a interface
(ou a versão) muda. O cache é só cópia: o app não guarda nada nele (os dados ficam no SQLite).
"""
from __future__ import annotations

import hashlib
import logging
import shutil
from pathlib import Path

log = logging.getLogger("sorteios.cache")


def assinatura_da_ui(ui: Path, versao: str) -> str:
    """Impressão digital dos arquivos da interface (caminho relativo, tamanho e data) + versão do app."""
    h = hashlib.sha256(versao.encode("utf-8"))
    for arq in sorted(p for p in ui.rglob("*") if p.is_file()):
        st = arq.stat()
        h.update(f"{arq.relative_to(ui).as_posix()}|{st.st_size}|{st.st_mtime_ns}\n".encode("utf-8"))
    return h.hexdigest()


def renovar_se_mudou(cache: Path, ui: Path, versao: str) -> bool:
    """Esvazia o cache se a interface mudou desde a última abertura. Devolve True se esvaziou.

    Chamar antes de abrir a janela (com ela aberta os arquivos ficam em uso). Nunca levanta exceção: se não
    der para limpar agora, a assinatura não é gravada e a limpeza é tentada de novo na próxima abertura.
    """
    marca = cache.parent / f"{cache.name}.assinatura"
    try:
        atual = assinatura_da_ui(ui, versao)
        if marca.exists() and marca.read_text(encoding="utf-8").strip() == atual:
            return False
        if cache.exists():
            shutil.rmtree(cache)
        cache.mkdir(parents=True, exist_ok=True)
        marca.write_text(atual, encoding="utf-8")
        log.info("Cache da janela renovado (interface mudou)")
        return True
    except OSError as e:
        log.warning("Não foi possível renovar o cache da janela (%s); tentando de novo na próxima abertura", type(e).__name__)
        cache.mkdir(parents=True, exist_ok=True)
        return False
