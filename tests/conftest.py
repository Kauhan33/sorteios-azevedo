"""Deixa os testes importarem o pacote `sorteios` rodando qualquer arquivo isolado."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
