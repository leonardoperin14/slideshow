"""Orquestrador: lê um template, gera N versões (lista numerada) e grava em
output/para_revisar/.

Uso:
    python -m src.generate --template config/template_exemplo.yaml
    python -m src.generate --template config/template_exemplo.yaml --replicas 5 --seed 42
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import unicodedata
from datetime import datetime
from pathlib import Path

from . import compose, config, selector, variations


def load_content(path: Path) -> list[dict]:
    """Lê um arquivo de conteúdo (JSON) escrito pelo Claude Code.
    Aceita {"posts": [...]} ou uma lista [...] direta."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    posts = data.get("posts", data) if isinstance(data, dict) else data
    if not isinstance(posts, list):
        raise ValueError("Conteúdo inválido: esperava uma lista de posts.")
    return posts


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "post"


def build_caption(caption: str, hashtags: list[str], cta_legenda: str = "") -> str:
    corpo = "\n".join(x for x in (caption, cta_legenda) if x)
    return f"{corpo}\n\n{' '.join(hashtags)}".strip()


def _pick(lista: list, i: int) -> str:
    """Rotaciona uma lista de frases pelo índice do post (sem repetir seguido)."""
    return str(lista[i % len(lista)]) if lista else ""


_OFERTA_RE = re.compile(r"\b(bio|teste|quiz|link)\b", re.IGNORECASE)


def _aponta_pra_oferta(texto: str) -> bool:
    """O CTA escrito já manda a pessoa pro quiz do link da bio?"""
    return bool(_OFERTA_RE.search(texto or ""))


def oferta_ativa(template: dict, oferta: dict) -> bool:
    """A oferta (quiz do link da bio) vale para o template?

    Ligada por padrão; um template desliga com `oferta: false`."""
    return bool(oferta.get("ativo", True)) and bool(template.get("oferta", True))


def _normalize_post(post: dict, template: dict) -> dict:
    """Garante os campos esperados e mescla hashtags base."""
    hb = template.get("hashtags_base", [])
    points = post.get("points") or []
    points = [re.sub(r"^\s*\d+[\.\)]\s*", "", str(p)).strip() for p in points]
    hashtags = post.get("hashtags") or list(hb)
    for h in hb:
        if h not in hashtags:
            hashtags.append(h)
    hashtags = ["#" + str(h).lstrip("#") for h in hashtags if str(h).strip()]
    return {
        "title": str(post.get("title", "")).strip(),
        "points": [p for p in points if p],
        "cta": str(post.get("cta", "")).strip(),
        "isca": str(post.get("isca", "")).strip(),
        "cta_legenda": str(post.get("cta_legenda", "")).strip(),
        "caption": str(post.get("caption", "")).strip(),
        "hashtags": hashtags,
    }


def generate(
    template_path: str,
    replicas: int | None,
    seed: int | None,
    content_path: str | None = None,
) -> Path:
    settings = config.load_settings()
    template = config.load_template(template_path)
    oferta = config.load_oferta()

    # O template pode sobrescrever o tratamento de imagem do settings.
    if template.get("image_fx"):
        settings = {**settings,
                    "image_fx": {**settings.get("image_fx", {}), **template["image_fx"]}}

    estilo = template.get("estilo", "")
    style_dirs = selector.resolve_style_dirs(estilo, settings)
    images = selector.list_images_multi(style_dirs)
    style_name = estilo if isinstance(estilo, str) else ", ".join(estilo)
    print(f"[generate] Estilo '{style_name}': {len(images)} imagens "
          f"({', '.join(d.name for d in style_dirs)}).")
    if not images:
        raise ValueError(f"Nenhuma imagem encontrada para o estilo '{style_name}'.")

    rng = random.Random(seed)

    if content_path:
        # Modo principal: textos escritos pelo Claude Code (sem API).
        raw = load_content(config.resolve_path(content_path))
        texts = [_normalize_post(p, template) for p in raw]
        print(f"[generate] Conteúdo carregado: {len(texts)} post(s) de {content_path}")
    else:
        # Fallback: gerador (offline ou API, conforme settings).
        reference_dir = None
        if template.get("referencia"):
            reference_dir = config.resolve_path("references") / template["referencia"]
        n = replicas if replicas is not None else int(template.get("replicas", 3))
        print(f"[generate] Gerando {n} versão(ões) (modo fallback)...")
        texts = variations.generate_variations(
            template, n, settings, seed=seed, reference_dir=reference_dir
        )

    out_root = config.resolve_path(settings["paths"]["output"]) / "para_revisar"
    out_root.mkdir(parents=True, exist_ok=True)

    com_oferta = oferta_ativa(template, oferta)
    if com_oferta:
        ctas = oferta.get("ctas") or template.get("ctas") or ["Faz o teste do link da bio"]
        print(f"[generate] Oferta '{oferta.get('nome', '?')}' ativa: "
              f"CTA final aponta pro link da bio.")
    else:
        ctas = template.get("ctas") or ["Segue pra mais"]
    nome = template.get("nome", "post")
    created = []
    for i, tx in enumerate(texts):
        points = list(tx["points"])
        if not points:
            print(f"  ! versão {i+1} sem itens; pulando.")
            continue

        if template.get("usar_cta", True):
            escrito = tx.get("cta", "")
            # Com a oferta ligada, o último slide é sempre a chamada pro quiz.
            # O texto do JSON só vale se ele já apontar pra bio/teste.
            if com_oferta and not _aponta_pra_oferta(escrito):
                if escrito:
                    print(f"  ~ versão {i+1}: CTA {escrito!r} trocado pelo CTA da oferta.")
                cta = _pick(ctas, i)
            else:
                cta = escrito or _pick(ctas, i)
        else:
            cta = ""  # post termina no último item, como algumas referências

        # Isca no penúltimo slide (último item da lista): deixa a pergunta que
        # só o quiz responde, pra pessoa chegar no CTA final já curiosa.
        isca = ""
        if com_oferta and template.get("isca_penultimo", True):
            isca = tx.get("isca") or _pick(oferta.get("iscas") or [], i)
            if isca:
                points[-1] = f"{points[-1]}\n\n{isca}"

        cta_legenda = ""
        if com_oferta:
            cta_legenda = tx.get("cta_legenda") or _pick(oferta.get("legenda_ctas") or [], i)

        needed = len(points) + (2 if cta else 1)  # capa + itens + (cta)
        chosen = selector.select_n(images, needed, rng)

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        short = hashlib.sha1(f"{nome}{i}{ts}{rng.random()}".encode()).hexdigest()[:6]
        post_id = f"{slugify(nome)}-{ts}-{short}"
        post_dir = out_root / post_id

        files = compose.render_replica(
            chosen, tx["title"], points, cta, settings, post_dir
        )

        caption = build_caption(tx["caption"] or tx["title"], tx["hashtags"], cta_legenda)
        (post_dir / "caption.txt").write_text(caption, encoding="utf-8")

        meta = {
            "post_id": post_id,
            "template": nome,
            "tema": template.get("tema", ""),
            "estilo": style_name,
            "estilo_pastas": [d.name for d in style_dirs],
            "origem": template.get("origem", {}),
            "title": tx["title"],
            "points": points,
            "cta": cta,
            "isca": isca,
            "cta_legenda": cta_legenda,
            "oferta": oferta.get("nome", "") if com_oferta else "",
            "caption": tx["caption"],
            "hashtags": tx["hashtags"],
            "musica": template.get("musica", ""),
            "slides": files,
            "imagens_origem": [f"{p.parent.name}/{p.name}" for p in chosen],
            "criado_em": datetime.now().isoformat(timespec="seconds"),
            "status": "para_revisar",
        }
        (post_dir / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        created.append(post_dir)
        print(f"  ✓ {post_id}  ({len(files)} slides)  título: {tx['title']!r}")

    print(f"\n[generate] {len(created)} post(s) em: {out_root}")
    print("Revise e mova as pastas aprovadas para output/aprovado/.")
    return out_root


def main() -> None:
    ap = argparse.ArgumentParser(description="Gera versões de slideshow para revisão.")
    ap.add_argument("--template", required=True)
    ap.add_argument("--content", default=None,
                    help="JSON com os textos (escrito pelo Claude Code).")
    ap.add_argument("--replicas", type=int, default=None)
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()
    generate(args.template, args.replicas, args.seed, content_path=args.content)


if __name__ == "__main__":
    main()
