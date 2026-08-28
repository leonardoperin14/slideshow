"""Compara níveis de tratamento da imagem de fundo lado a lado.

Gera uma folha de contato com a mesma imagem em vários ajustes, pra você escolher
os valores e colar em `image_fx` no settings.yaml (ou no template).

Uso:
    python -m src.preview                       # usa o 1º estilo disponível
    python -m src.preview pinteres-arte-vitoriana
    python -m src.preview pinterest-anime --imagem 3
"""
from __future__ import annotations

import argparse
import copy
from pathlib import Path

from PIL import Image, ImageDraw

from . import compose, config, selector

TEXTO = "2. Se você precisa de barulho pra dormir, sua mente evita o silêncio."

PRESETS: dict[str, dict] = {
    "sem tratamento": {"enabled": False},
    "discreto": {"enabled": True, "darken": 0.06, "vignette": 0.30,
                 "vignette_size": 1.2, "vignette_feather": 2.4,
                 "noise": 8, "noise_amount": 0.35},
    "padrão (settings.yaml)": None,  # preenchido em tempo de execução
    "forte": {"enabled": True, "darken": 0.18, "vignette": 0.65,
              "vignette_size": 1.05, "vignette_feather": 2.0,
              "noise": 20, "noise_amount": 0.60},
}

LARGURA_CELULA = 420
ALTURA_CROP = 300
FAIXA = 46


def build_sheet(style: str | None, indice: int, out: Path) -> Path:
    settings = config.load_settings()
    estilos = selector.available_styles(settings)
    if not estilos:
        raise SystemExit("Nenhum estilo encontrado.")
    nome = style or next(iter(estilos))
    if nome not in estilos:
        raise SystemExit(
            f"Estilo '{nome}' não existe. Disponíveis: {', '.join(estilos)}"
        )
    imagens = selector.list_images(estilos[nome])
    img_path = imagens[indice % len(imagens)]
    print(f"[preview] estilo '{nome}', imagem: {img_path.name}")

    PRESETS["padrão (settings.yaml)"] = settings.get("image_fx", {})

    canvas = settings.get("canvas", {})
    W, H = int(canvas.get("width", 1080)), int(canvas.get("height", 1920))
    altura_celula = round(LARGURA_CELULA * H / W)

    celulas = []
    for label, fx in PRESETS.items():
        s = copy.deepcopy(settings)
        s["image_fx"] = fx or {}
        slide = compose.compose_slide(img_path, s, TEXTO, "point")
        inteiro = slide.resize((LARGURA_CELULA, altura_celula), Image.LANCZOS)
        # Recorte 1:1: reduzir a imagem toda apaga o grão, então mostro um pedaço
        # em tamanho real logo abaixo.
        cx, cy = W // 2, int(H * 0.72)
        crop = slide.crop((cx - LARGURA_CELULA // 2, cy - ALTURA_CROP // 2,
                           cx + LARGURA_CELULA // 2, cy + ALTURA_CROP // 2))
        celulas.append((label, inteiro, crop))

    largura = LARGURA_CELULA * len(celulas)
    folha = Image.new("RGB", (largura, FAIXA + altura_celula + FAIXA + ALTURA_CROP),
                      (18, 18, 18))
    desenho = ImageDraw.Draw(folha)
    fonte = compose._load_font(compose.resolve_font_path("auto"), 24)
    fonte_menor = compose._load_font(compose.resolve_font_path("auto"), 19)
    y_crop = FAIXA + altura_celula + FAIXA
    for i, (label, inteiro, crop) in enumerate(celulas):
        x = i * LARGURA_CELULA
        folha.paste(inteiro, (x, FAIXA))
        folha.paste(crop, (x, y_crop))
        desenho.text((x + 14, 12), label, font=fonte, fill=(255, 255, 255))
    desenho.text((14, FAIXA + altura_celula + 14),
                 "recorte 1:1 (tamanho real) — é aqui que dá pra ver o grão",
                 font=fonte_menor, fill=(150, 150, 150))

    out.parent.mkdir(parents=True, exist_ok=True)
    folha.save(out, quality=92)
    print(f"[preview] salvo em {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Compara tratamentos de imagem de fundo.")
    ap.add_argument("estilo", nargs="?", default=None)
    ap.add_argument("--imagem", type=int, default=0, help="Índice da imagem no estilo.")
    ap.add_argument("--saida", default="output/preview_fx.jpg")
    args = ap.parse_args()
    build_sheet(args.estilo, args.imagem, config.resolve_path(args.saida))


if __name__ == "__main__":
    main()
