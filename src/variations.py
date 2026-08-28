"""Gera N versões de um post de LISTA NUMERADA (título + itens) sobre o mesmo
tema. O conteúdo base vem de SLIDES DE REFERÊNCIA (imagens): a IA lê os textos
das imagens (visão) e cria variações reescritas no mesmo tema/estilo.

Sem ANTHROPIC_API_KEY, cai para um gerador offline simples (só para testar o
layout — não lê referências)."""
from __future__ import annotations

import base64
import json
import mimetypes
import random
import re
from pathlib import Path

from . import config


# ---------------------------------------------------------------- parsing utils
def _parse_json(text: str, expect: str = "array"):
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    o, c = ("[", "]") if expect == "array" else ("{", "}")
    start, end = text.find(o), text.rfind(c)
    if start == -1 or end == -1:
        raise ValueError("JSON não encontrado na resposta da IA.")
    return json.loads(text[start : end + 1])


def _image_block(path: Path) -> dict:
    mime = mimetypes.guess_type(str(path))[0] or "image/png"
    data = base64.standard_b64encode(path.read_bytes()).decode()
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": mime, "data": data},
    }


# ------------------------------------------------------------------ reference IO
def load_reference_images(ref_dir: Path) -> list[Path]:
    exts = {".jpg", ".jpeg", ".png", ".webp"}
    if not ref_dir.exists():
        return []
    return [p for p in sorted(ref_dir.iterdir())
            if p.is_file() and p.suffix.lower() in exts]


def extract_reference(client, model: str, images: list[Path]) -> dict:
    """Lê os slides de referência e devolve {title, points:[...]}."""
    content = [{
        "type": "text",
        "text": (
            "Estes são slides de um carrossel do TikTok (lista numerada). "
            "Leia o texto de CADA slide e extraia o conteúdo. "
            "Responda SOMENTE em JSON: "
            '{"title": "texto da capa", "points": ["item 1", "item 2", ...]}. '
            "Não inclua o CTA de seguir/salvar nos points."
        ),
    }]
    content += [_image_block(p) for p in images]
    msg = client.messages.create(
        model=model, max_tokens=1500,
        messages=[{"role": "user", "content": content}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return _parse_json(text, expect="object")


# ------------------------------------------------------------------ variations
def _variation_prompt(template: dict, ref: dict | None, n: int) -> str:
    tema = template.get("tema", "")
    contexto = template.get("contexto", "")
    idioma = template.get("idioma", "pt-BR")
    hashtags_base = template.get("hashtags_base", [])
    smin = int(template.get("slides", {}).get("min", 5))
    smax = int(template.get("slides", {}).get("max", 7))

    ref_txt = ""
    if ref:
        ref_txt = (
            "\nPOST DE REFERÊNCIA (use como base de estilo e assunto, NÃO copie igual):\n"
            f"Título: {ref.get('title','')}\n"
            f"Itens: {json.dumps(ref.get('points', []), ensure_ascii=False)}\n"
        )

    return (
        f"Você é redator de conteúdo viral para TikTok (carrossel de lista numerada).\n"
        f"Idioma: {idioma}.\n\n"
        f"TEMA: {tema}\n"
        f"CONTEXTO/TOM: {contexto}\n"
        f"{ref_txt}\n"
        f"Gere EXATAMENTE {n} versões DIFERENTES sobre o mesmo tema. Cada versão deve ter "
        f"entre {smin} e {smax} itens, todos reescritos com ângulo/exemplos próprios "
        f"(nada de repetir frases entre versões).\n"
        f"Cada versão retorna:\n"
        f'- "title": frase de capa curta e chamativa que anuncia a lista '
        f'(ex.: "5 táticas de manipulação que você não deveria saber:").\n'
        f'- "points": lista de itens curtos (cada um cabe em ~3 linhas), sem o número na frente.\n'
        f'- "caption": legenda do post (1-2 frases), sem hashtags.\n'
        f'- "hashtags": 3 a 6 hashtags (inclua quando fizer sentido: {hashtags_base}).\n\n'
        f"Responda SOMENTE com um array JSON de {n} objetos, sem markdown."
    )


def _normalize(item: dict, template: dict) -> dict:
    hashtags_base = template.get("hashtags_base", [])
    points = item.get("points") or []
    if isinstance(points, str):
        points = [p.strip() for p in points.split("\n") if p.strip()]
    # remove numeração se a IA colocou ("1. ", "2) "...)
    points = [re.sub(r"^\s*\d+[\.\)]\s*", "", str(p)).strip() for p in points]
    hashtags = item.get("hashtags") or []
    if isinstance(hashtags, str):
        hashtags = hashtags.split()
    for h in hashtags_base:
        if h not in hashtags:
            hashtags.append(h)
    hashtags = ["#" + str(h).lstrip("#") for h in hashtags if str(h).strip()]
    return {
        "title": str(item.get("title", "")).strip(),
        "points": [p for p in points if p],
        "caption": str(item.get("caption", "")).strip(),
        "hashtags": hashtags,
    }


def _offline(template: dict, n: int, rng: random.Random) -> list[dict]:
    tema = template.get("tema", "seu tema")
    hb = template.get("hashtags_base", ["#fyp"])
    smin = int(template.get("slides", {}).get("min", 5))
    titulos = [
        f"{k} coisas sobre {tema} que quase ninguém sabe:" for k in (smin, smin + 1)
    ] + [f"A verdade sobre {tema} em {smin} pontos:"]
    out = []
    for i in range(n):
        k = smin + (i % 2)
        out.append(_normalize({
            "title": titulos[i % len(titulos)],
            "points": [f"Ponto {j+1} sobre {tema} (texto de exemplo offline)."
                       for j in range(k)],
            "caption": f"Tudo sobre {tema}. Deslize até o final!",
            "hashtags": list(hb),
        }, template))
    return out


def generate_variations(template, n, settings, seed=None, reference_dir: Path | None = None):
    rng = random.Random(seed)
    ai = settings.get("ai", {})
    api_key = config.env("ANTHROPIC_API_KEY")

    if not ai.get("enabled", True) or not api_key:
        if reference_dir and load_reference_images(reference_dir):
            print("[variations] AVISO: há referências, mas sem ANTHROPIC_API_KEY "
                  "não dá para lê-las. Usando gerador offline (só para testar layout).")
        return _offline(template, n, rng)

    try:
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        model = ai.get("model", "claude-opus-4-8")

        ref = None
        if reference_dir:
            imgs = load_reference_images(reference_dir)
            if imgs:
                print(f"[variations] Lendo {len(imgs)} slide(s) de referência...")
                ref = extract_reference(client, model, imgs)
                print(f"[variations] Base extraída: {ref.get('title','')!r} "
                      f"({len(ref.get('points', []))} itens)")

        msg = client.messages.create(
            model=model, max_tokens=int(ai.get("max_tokens", 3000)),
            messages=[{"role": "user", "content": _variation_prompt(template, ref, n)}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        items = _parse_json(text, expect="array")
        variations = [_normalize(it, template) for it in items[:n]]
        if len(variations) < n:
            variations += _offline(template, n - len(variations), rng)
        return variations
    except Exception as exc:  # noqa: BLE001
        print(f"[variations] IA indisponível ({exc}); usando gerador offline.")
        return _offline(template, n, rng)
