"""Gera imagens coloridas de teste em styles/teste/ para validar o pipeline
sem precisar de imagens reais.

Uso:
    python scripts/make_test_images.py            # 8 imagens
    python scripts/make_test_images.py 12
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "styles" / "teste"

COLORS = [
    (231, 76, 60), (46, 204, 113), (52, 152, 219), (155, 89, 182),
    (241, 196, 15), (26, 188, 156), (230, 126, 34), (149, 165, 166),
    (52, 73, 94), (192, 57, 43), (39, 174, 96), (41, 128, 185),
]


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    OUT.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        c = COLORS[i % len(COLORS)]
        img = Image.new("RGB", (1200, 1600), c)
        d = ImageDraw.Draw(img)
        d.rectangle([40, 40, 1160, 1560], outline=(255, 255, 255), width=8)
        d.text((80, 80), f"IMG {i+1:02d}", fill=(255, 255, 255))
        img.save(OUT / f"img_{i+1:02d}.jpg", quality=90)
    print(f"{n} imagens de teste criadas em {OUT}")


if __name__ == "__main__":
    main()
