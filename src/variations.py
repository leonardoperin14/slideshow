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

from . import config, content_engine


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


def extract_reference(
    client,
    model: str,
    images: list[Path],
    format_notes: str = "",
) -> dict:
    """Lê todos os slides e devolve o roteiro em ordem.

    Slides numerados viram ``points``. Um slide extra entre o segundo ponto e
    o restante da lista é classificado como ``engagement_hook`` para o novo
    formato; o CTA final nunca entra no conteúdo.
    """
    content = [{
        "type": "text",
        "text": (
            "Estes são slides de um carrossel do TikTok (lista numerada). "
            "Leia o texto de CADA slide e extraia o conteúdo mantendo a ordem. "
            "Responda SOMENTE em JSON: "
            '{"title": "texto da capa", "points": ["item 1", "item 2", ...], '
            '"engagement_hook": "texto do slide extra ou vazio", '
            '"engagement_kind": "share ou save"}. '
            "Não inclua o CTA final nos points. Preserve as ideias e a ordem "
            "dos itens; não resuma nem troque os pontos entre si."
        ),
    }]
    if format_notes:
        content[0]["text"] += (
            "\n\nNotas de formato já decodificadas (use só como estrutura):\n"
            + format_notes[:6000]
        )
    content += [_image_block(p) for p in images]
    msg = client.messages.create(
        model=model, max_tokens=2200,
        messages=[{"role": "user", "content": content}],
    )
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return _parse_json(text, expect="object")


# ------------------------------------------------------------------ variations
def _variation_prompt(
    template: dict,
    ref: dict | None,
    n: int,
    guide: dict | None = None,
) -> str:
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
            f"Itens na ordem: {json.dumps(ref.get('points', []), ensure_ascii=False)}\n"
            f"Hook de engajamento: {ref.get('engagement_hook', '')}\n"
        )

    guidance = content_engine.prompt_guidance(template, guide)

    return (
        f"Você é redator de conteúdo viral para TikTok (carrossel de lista numerada).\n"
        f"Idioma: {idioma}.\n\n"
        f"TEMA: {tema}\n"
        f"CONTEXTO/TOM: {contexto}\n"
        f"\n{guidance}\n"
        f"{ref_txt}\n"
        f"Gere EXATAMENTE {n} versões DIFERENTES sobre o mesmo tema. Cada versão deve "
        f"manter os mesmos pontos e a mesma ordem da referência, entre {smin} e {smax} "
        f"itens. Varie apenas a redação, exemplos e pequenos detalhes (nada de trocar "
        f"o conteúdo central ou repetir frases entre versões).\n"
        f"Cada versão retorna:\n"
        f'- "title": frase de capa curta e chamativa que anuncia a lista '
        f'(ex.: "5 táticas de manipulação que você não deveria saber:").\n'
        f'- "points": os mesmos itens da referência, na mesma ordem, condensados para 8–12 palavras; sem número na frente.\n'
        f'- "engagement_hook": texto visível do slide 4, com compartilhamento indireto ou salvamento com motivo concreto.\n'
        f'- "engagement_kind": "share" nas versões 1, 3, 5... e "save" nas versões 2, 4, 6...\n'
        f'- "bonus": mantenha vazio em posts novos; é aceito apenas como campo legado.\n'
        f'- "engagement_cta": pergunta ou ação curta para a legenda, sem substituir o slide 4.\n'
        f'- "cta": CTA final sutil, ligando a dor desta postagem ao resultado da oferta no link do perfil.\n'
        f'- "cta_legenda": convite diferente para a legenda, sem hashtags.\n'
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
    engagement_hook = str(
        item.get("engagement_hook") or item.get("bonus") or ""
    ).strip()
    engagement_kind = str(item.get("engagement_kind", "")).strip().casefold()
    if engagement_kind not in {"share", "save"}:
        engagement_kind = "share" if engagement_hook and "compart" in engagement_hook.casefold() else "save"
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
        "bonus": str(item.get("bonus", "")).strip(),
        "engagement_hook": engagement_hook,
        "engagement_kind": engagement_kind,
        "cta": str(item.get("cta", "")).strip(),
        "cta_legenda": str(item.get("cta_legenda", "")).strip(),
        "engagement_cta": str(item.get("engagement_cta", "")).strip(),
        "caption": str(item.get("caption", "")).strip(),
        "hashtags": hashtags,
    }


def _offline(template: dict, n: int, rng: random.Random) -> list[dict]:
    tema = template.get("tema", "seu tema")
    hb = template.get("hashtags_base", ["#fyp"])
    smin = int(template.get("slides", {}).get("min", 5))
    titulos = [
        "Como reconhecer esse padrão em segundos",
        f"{smin} sinais que aparecem nas suas conversas",
    ]
    out = []
    offline_points = [
        "A pessoa muda o ritmo quando você pede tempo para pensar.",
        f"Ela responde depressa quando você pede tempo para pensar.",
        f"O assunto muda quando você solicita um exemplo concreto.",
        f"Ela transforma sua dúvida em exagero para encerrar a conversa.",
        f"O elogio desaparece quando você coloca um limite claro.",
        f"Ela repete a mesma justificativa depois de ser questionada.",
        f"A reação fica maior quando você mantém a calma.",
    ]
    for i in range(n):
        k = smin
        out.append(_normalize({
            "title": titulos[i % len(titulos)],
            "points": offline_points[:k],
            "engagement_hook": (
                "Confira este padrão com alguém de confiança antes da próxima conversa"
                if i % 2 == 0 else
                "Salve para observar esse padrão na próxima conversa"
            ),
            "engagement_kind": "share" if i % 2 == 0 else "save",
            "cta": "Aprenda a reconhecer esses padrões no guia do link da bio",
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
        guide = content_engine.load_guide(template.get("content_engine"))

        ref = None
        if reference_dir:
            imgs = load_reference_images(reference_dir)
            if imgs:
                print(f"[variations] Lendo {len(imgs)} slide(s) de referência...")
                format_path = reference_dir / "formato.md"
                format_notes = (
                    format_path.read_text(encoding="utf-8")
                    if format_path.exists() else ""
                )
                ref = extract_reference(client, model, imgs, format_notes)
                print(f"[variations] Base extraída: {ref.get('title','')!r} "
                      f"({len(ref.get('points', []))} itens)")

        msg = client.messages.create(
            model=model, max_tokens=int(ai.get("max_tokens", 3000)),
            messages=[{
                "role": "user",
                "content": _variation_prompt(template, ref, n, guide),
            }],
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
