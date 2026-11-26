"""Gera os assets visuais do app a partir das mídias oficiais da Azevedo.

Uso: .venv/Scripts/python.exe ferramentas/prepara_assets.py
Só lê a pasta de mídias; grava em app/ui/assets e app/assets.
"""
from pathlib import Path
from PIL import Image

MIDIAS = Path.home() / "Pictures" / "Midias Azevedo"
RAIZ = Path(__file__).resolve().parents[1]
UI = RAIZ / "app" / "ui" / "assets"
APP = RAIZ / "app" / "assets"


def recorta(img: Image.Image) -> Image.Image:
    img = img.convert("RGBA")
    return img.crop(img.getchannel("A").getbbox())


def salva(img: Image.Image, destino: Path, largura: int) -> None:
    if img.width > largura:
        img = img.resize((largura, round(img.height * largura / img.width)), Image.LANCZOS)
    img.save(destino, optimize=True)
    print(f"{destino.name}: {img.size}")


def separa_simbolo(img: Image.Image) -> tuple[Image.Image, Image.Image]:
    """Divide logo empilhado (símbolo em cima, texto embaixo) na primeira faixa vazia."""
    alfa = img.getchannel("A")
    w, h = img.size
    linhas_vazias = [y for y in range(h) if alfa.crop((0, y, w, y + 1)).getbbox() is None]
    corte = next(y for y in linhas_vazias if y > h * 0.15)
    return recorta(img.crop((0, 0, w, corte))), recorta(img.crop((0, corte, w, h)))


def main() -> None:
    UI.mkdir(parents=True, exist_ok=True)
    APP.mkdir(parents=True, exist_ok=True)

    branca = recorta(Image.open(MIDIAS / "Logo Azevedo Branca + bordo.png"))
    salva(branca, UI / "logo-branca.png", 1400)
    simbolo_branco, _ = separa_simbolo(branca)
    salva(simbolo_branco, UI / "simbolo-branco.png", 600)

    bordo = recorta(Image.open(MIDIAS / "Azevedo - Bordo .png"))
    salva(bordo, UI / "logo-bordo.png", 1400)

    simbolo = recorta(Image.open(MIDIAS / "Logo Azevedo Final - A.png"))
    salva(simbolo, UI / "simbolo.png", 600)

    dourada = recorta(Image.open(MIDIAS / "logo-azevedo-contabil-branco-dourado.png"))
    salva(dourada, UI / "logo-dourada.png", 1400)

    # Ícone: símbolo colorido sobre quadrado branco arredondado
    from PIL import ImageDraw
    lado = 512
    base = Image.new("RGBA", (lado, lado), (0, 0, 0, 0))
    ImageDraw.Draw(base).rounded_rectangle((0, 0, lado - 1, lado - 1), radius=112, fill=(255, 255, 255, 255))
    s = simbolo.copy()
    s.thumbnail((int(lado * 0.72), int(lado * 0.72)), Image.LANCZOS)
    base.alpha_composite(s, ((lado - s.width) // 2, (lado - s.height) // 2 + 6))
    base.save(APP / "icone.png")
    base.save(APP / "icone.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    base.resize((128, 128), Image.LANCZOS).save(UI / "icone.png")
    print("icone.ico ok")


if __name__ == "__main__":
    main()
