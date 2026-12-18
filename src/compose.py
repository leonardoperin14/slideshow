"""Composição dos slides com Pillow.

O roteiro visual é: capa/hook, dois itens de conteúdo, hook de engajamento,
restante do conteúdo e CTA final. O argumento ``bonus`` continua existindo
como compatibilidade com chamadas antigas, mas posts novos usam
``engagement_hook`` explicitamente.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFont

# Fontes comuns do Windows (fallback quando fonts=auto). A regular vem primeiro
# para o traço reto e leve pedido para os novos slides.
_WINDOWS_FONTS = [
    "C:/Windows/Fonts/arial.ttf",     # Arial regular
    "C:/Windows/Fonts/segoeui.ttf",   # Segoe UI regular
    "C:/Windows/Fonts/arialbd.ttf",   # fallback com mais peso
]

# Espaçamento entre linhas (fração do tamanho da fonte). Menor = linhas mais juntas.
LINE_GAP = 0.12

# Emojis/símbolos que as fontes do Windows não renderizam (viram "tofu").
_EMOJI_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U0001F1E6-\U0001F1FF"
    "\U00002190-\U000021FF"
    "\U00002B00-\U00002BFF"
    "\U0000FE00-\U0000FE0F"
    "\U0000200D"
    "]+",
    flags=re.UNICODE,
)


def strip_unrenderable(text: str) -> str:
    """Remove emojis/símbolos e espaços sobrando (para texto sobre imagem)."""
    return re.sub(r"[ \t]+", " ", _EMOJI_RE.sub("", text or "")).strip()


def resolve_font_path(configured: str | None) -> str | None:
    if configured and configured != "auto":
        p = Path(configured)
        if not p.is_absolute():
            from . import config as _cfg
            p = _cfg.resolve_path(configured)
        if p.exists():
            return str(p)
    for cand in _WINDOWS_FONTS:
        if Path(cand).exists():
            return cand
    return None


def _load_font(path: str | None, size: int) -> ImageFont.FreeTypeFont:
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def crop_cover(img: Image.Image, w: int, h: int) -> Image.Image:
    img = img.convert("RGB")
    src_ratio = img.width / img.height
    dst_ratio = w / h
    if src_ratio > dst_ratio:
        new_h, new_w = h, round(h * src_ratio)
    else:
        new_w, new_h = w, round(w / src_ratio)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - w) // 2
    top = (new_h - h) // 2
    return img.crop((left, top, left + w, top + h))


# --------------------------------------------------------------------------- #
# Tratamento do fundo (vinheta + grão), antes do texto
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=8)
def _vignette_mask(w: int, h: int, size: float, feather: float) -> Image.Image:
    """Máscara radial: 0 no centro, 255 nas bordas. Gerada pequena e ampliada
    (fica suave e evita um laço Python de 2 milhões de pixels)."""
    sw = 128
    sh = max(1, round(sw * h / w))
    mask = Image.new("L", (sw, sh), 0)
    px = mask.load()
    cx, cy = (sw - 1) / 2, (sh - 1) / 2
    max_d = math.hypot(cx, cy) * max(size, 0.01)
    for y in range(sh):
        for x in range(sw):
            d = min(1.0, math.hypot(x - cx, y - cy) / max_d)
            px[x, y] = int(255 * (d ** feather))
    return mask.resize((w, h), Image.BICUBIC)


def apply_fx(img: Image.Image, cfg: dict) -> Image.Image:
    """Escurece, aplica vinheta e joga grão por cima. Tudo opcional.

    A ideia é tirar o aspecto cru da foto sem tampar a imagem: os valores padrão
    são discretos de propósito."""
    if not cfg or not cfg.get("enabled", True):
        return img

    darken = float(cfg.get("darken", 0) or 0)
    if darken > 0:
        img = ImageEnhance.Brightness(img).enhance(max(0.0, 1.0 - darken))

    saturacao = float(cfg.get("saturacao", 1.0) or 1.0)
    if saturacao != 1.0:
        img = ImageEnhance.Color(img).enhance(saturacao)

    vig = float(cfg.get("vignette", 0) or 0)
    if vig > 0:
        mask = _vignette_mask(
            img.width, img.height,
            float(cfg.get("vignette_size", 1.1)),
            float(cfg.get("vignette_feather", 2.2)),
        )
        escala = min(max(vig, 0.0), 1.0)
        sombra = mask.point(lambda v: int(v * escala))
        img = Image.composite(Image.new("RGB", img.size, (0, 0, 0)), img, sombra)

    grao = float(cfg.get("noise", 0) or 0)
    if grao > 0:
        # effect_noise gera ruído gaussiano em volta do cinza médio; em modo
        # overlay isso vira grão de filme, sem lavar a imagem.
        ruido = Image.effect_noise((img.width, img.height), grao).convert("RGB")
        forca = min(max(float(cfg.get("noise_amount", 0.5)), 0.0), 1.0)
        img = Image.blend(img, ImageChops.overlay(img, ruido), forca)

    return img


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        cur = ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if draw.textlength(trial, font=font) <= max_width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines


def _fit_text(draw, text, font_path, max_size, min_size, max_width, max_height):
    size = max_size
    while size >= min_size:
        font = _load_font(font_path, size)
        lines = _wrap_text(draw, text, font, max_width)
        line_h = font.getbbox("Ay")[3] + int(size * LINE_GAP)
        total_h = line_h * len(lines)
        widest = max((draw.textlength(ln, font=font) for ln in lines), default=0)
        if total_h <= max_height and widest <= max_width:
            return font, lines, line_h
        size -= 4
    font = _load_font(font_path, min_size)
    lines = _wrap_text(draw, text, font, max_width)
    line_h = font.getbbox("Ay")[3] + int(min_size * LINE_GAP)
    return font, lines, line_h


# Faixa vertical (fração da altura) onde o bloco de texto é centralizado, por papel.
_ANCHOR = {"title": 0.50, "point": 0.50, "engagement": 0.50, "cta": 0.50}
_SIZE_KEYS = {
    "title": ("title_max_size", "title_min_size", 84, 48),
    "point": ("point_max_size", "point_min_size", 78, 44),
    "engagement": ("engagement_max_size", "engagement_min_size", 70, 42),
    "bonus": ("bonus_max_size", "bonus_min_size", 70, 42),
    "cta": ("cta_max_size", "cta_min_size", 76, 44),
}


def draw_text(base: Image.Image, text: str, settings: dict, role: str = "point") -> Image.Image:
    text = strip_unrenderable(text)
    if not text:
        return base
    tcfg = settings.get("text", {})
    fcfg = settings.get("fonts", {})
    W, H = base.size
    # Margens iguais mantêm o bloco no centro real da tela. Se o operador
    # quiser uma zona segura diferente, ela pode ser configurada explicitamente
    # nos dois lados, sem reintroduzir o deslocamento para a esquerda.
    margin_left = int(tcfg.get("margin", 120))
    margin_right = int(tcfg.get("right_margin", margin_left))
    text_width = max(1, W - margin_left - margin_right)

    font_path = resolve_font_path(fcfg.get(role) or fcfg.get("hook", "auto"))
    kmax, kmin, dmax, dmin = _SIZE_KEYS.get(role, _SIZE_KEYS["point"])
    max_size = int(tcfg.get(kmax, dmax))
    min_size = int(tcfg.get(kmin, dmin))

    draw = ImageDraw.Draw(base)
    font, lines, line_h = _fit_text(
        draw, text, font_path, max_size, min_size, text_width, int(H * 0.7)
    )
    block_h = line_h * len(lines)
    anchor = _ANCHOR.get(role, 0.5)
    block_top = int(H * anchor) - block_h // 2

    color = tuple(tcfg.get("text_color", [255, 255, 255]))
    shadow = tuple(tcfg.get("shadow_color", [0, 0, 0]))
    # Contorno fino + sombra suave (visual "limpo", sem borda grossa).
    stroke = int(tcfg.get("stroke_width", 0)) or max(1, font.size // 32)
    off = max(2, font.size // 20)

    y = block_top
    for ln in lines:
        tw = draw.textlength(ln, font=font)
        x = margin_left + (text_width - tw) // 2
        # Sombra deslocada suave (dá leitura em imagem escura).
        draw.text((x + off, y + off), ln, font=font, fill=shadow)
        # Texto com contorno fino (garante leitura em imagem clara).
        draw.text(
            (x, y), ln, font=font, fill=color,
            stroke_width=stroke, stroke_fill=shadow,
        )
        y += line_h
    return base


def compose_slide(image_path: Path, settings: dict, text: str | None, role: str) -> Image.Image:
    canvas = settings.get("canvas", {})
    W = int(canvas.get("width", 1080))
    H = int(canvas.get("height", 1920))
    with Image.open(image_path) as im:
        base = crop_cover(im, W, H)
    base = apply_fx(base, settings.get("image_fx", {}))
    if text:
        base = draw_text(base, text, settings, role=role)
    return base


def render_replica(
    image_paths: list[Path],
    title: str,
    points: list[str],
    cta: str | None,
    settings: dict,
    out_dir: Path,
    bonus_after: int | None = None,
    bonus: str | None = None,
    include_title: bool = True,
    engagement_hook: str | None = None,
    engagement_kind: str | None = None,
    engagement_after: int = 2,
) -> list[str]:
    """Renderiza capa + conteúdo + hook de engajamento + CTA.

    ``engagement_hook`` entra depois de ``engagement_after`` itens, por padrão
    no quarto slide (capa + dois itens + hook). ``bonus``/``bonus_after`` são
    mantidos para consumidores antigos; quando o hook novo existe, o bônus
    legado não é duplicado.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    filenames: list[str] = []

    slides: list[tuple[str, str]] = []
    if include_title:
        slides.append((title, "title"))
    for i, pt in enumerate(points, start=1):
        slides.append((f"{i}. {pt}", "point"))
        if engagement_hook and engagement_after == i:
            slides.append((engagement_hook, "engagement"))
        elif not engagement_hook and bonus and bonus_after == i:
            slides.append((bonus, "bonus"))
    if engagement_hook is None and bonus and bonus_after is None:
        slides.append((bonus, "bonus"))
    if cta:
        slides.append((cta, "cta"))

    for idx, (text, role) in enumerate(slides):
        img_path = image_paths[idx % len(image_paths)]
        slide = compose_slide(img_path, settings, text, role)
        name = f"slide_{idx + 1:02d}.jpg"
        slide.save(out_dir / name, quality=92)
        filenames.append(name)
    return filenames
