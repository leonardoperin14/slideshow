"""Miniaturas para LEITURA (não para postar).

Por que existe: o custo de ler uma imagem é proporcional à área dela
(~largura*altura/750 tokens). Um slide 1080x1920 custa ~2.800 tokens; a 560px
de largura o mesmo slide custa ~800 e o texto continua perfeitamente legível,
porque texto de slideshow é grande por definição.

Use SEMPRE isto antes de dar Read em slides, seja para destrinchar uma
referência ou para conferir o visual do que foi renderizado.

Uso:
    python -m src.thumbs references/<slug>              # todos os slides
    python -m src.thumbs output/aprovado/<post_id>      # idem
    python -m src.thumbs references/<slug> --amostra    # só capa, meio e fim
    python -m src.thumbs <pasta> --largura 720          # mais nitidez
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image

from . import config

LARGURA_PADRAO = 560


def _slides(pasta: Path) -> list[Path]:
    return sorted(p for p in pasta.iterdir()
                  if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
                  and not p.name.startswith("_"))


def amostrar(slides: list[Path]) -> list[Path]:
    """Capa, um do meio e o último: o suficiente pra entender o FORMATO."""
    if len(slides) <= 3:
        return slides
    return [slides[0], slides[len(slides) // 2], slides[-1]]


def gerar(pasta: Path, largura: int = LARGURA_PADRAO, amostra: bool = False) -> list[Path]:
    slides = _slides(pasta)
    if not slides:
        raise SystemExit(f"Nenhum slide em {pasta}")
    if amostra:
        slides = amostrar(slides)

    dest = pasta / "_thumbs"
    dest.mkdir(exist_ok=True)

    saidas, antes, depois = [], 0, 0
    for s in slides:
        with Image.open(s) as im:
            antes += im.width * im.height
            h = round(im.height * largura / im.width)
            mini = im.convert("RGB").resize((largura, h), Image.LANCZOS)
            depois += largura * h
            out = dest / s.name
            mini.save(out, "JPEG", quality=82, optimize=True)
        saidas.append(out)

    print(f"{len(saidas)} miniatura(s) em {dest}")
    print(f"custo de leitura: ~{antes/750:,.0f} -> ~{depois/750:,.0f} tokens "
          f"({antes/max(depois,1):.1f}x mais barato)")
    for p in saidas:
        print(f"  {p}")
    return saidas


def main() -> None:
    ap = argparse.ArgumentParser(description="Miniaturas baratas de ler.")
    ap.add_argument("pasta", help="Pasta com os slides (referência ou post).")
    ap.add_argument("--largura", type=int, default=LARGURA_PADRAO)
    ap.add_argument("--amostra", action="store_true",
                    help="Só capa, meio e último (pra pegar o formato).")
    args = ap.parse_args()
    gerar(config.resolve_path(args.pasta), args.largura, args.amostra)


if __name__ == "__main__":
    main()
