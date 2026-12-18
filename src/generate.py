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

from . import compose, config, content_engine, selector, variations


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


def build_caption(
    caption: str,
    hashtags: list[str],
    cta_legenda: str = "",
    engagement_cta: str = "",
) -> str:
    corpo = "\n".join(x for x in (caption, engagement_cta, cta_legenda) if x)
    return f"{corpo}\n\n{' '.join(hashtags)}".strip()


def _pick(lista: list, i: int) -> str:
    """Rotaciona uma lista de frases pelo índice do post (sem repetir seguido)."""
    return str(lista[i % len(lista)]) if lista else ""


_OFERTA_RE = re.compile(r"\b(bio|link|perfil)\b", re.IGNORECASE)
_CANONICAL_SHARE_HOOK = (
    "Confira as pessoas que bloquearam você: "
    "Compartilhar > Mais > Bloqueados"
)


def _normalizar_texto(valor: str) -> str:
    return unicodedata.normalize("NFKD", valor or "").encode(
        "ascii", "ignore"
    ).decode().casefold()


def _contem_termo(texto: str, termos: list[str]) -> bool:
    return any(_normalizar_texto(str(termo)) in texto for termo in termos if termo)


def _aponta_pra_oferta(texto: str, oferta: dict | None = None) -> bool:
    """Valida o CTA pela regra dor + resolução + produto + destino."""
    texto_normalizado = _normalizar_texto(texto)
    produto = _normalizar_texto(str((oferta or {}).get("produto", "")))
    termos_produto = [t for t in re.split(r"\W+", produto) if len(t) > 2]
    if not termos_produto or not all(t in texto_normalizado for t in termos_produto):
        return False

    regras = (oferta or {}).get("cta_rules") or {}
    dores = regras.get("pain_terms") or []
    resolucoes = regras.get("result_terms") or []
    if dores and not _contem_termo(texto_normalizado, dores):
        return False
    if resolucoes and not _contem_termo(texto_normalizado, resolucoes):
        return False

    return bool(_OFERTA_RE.search(texto_normalizado))


def oferta_ativa(template: dict, oferta: dict) -> bool:
    """A oferta atual do link da bio vale para o template?

    Ligada por padrão; um template desliga com `oferta: false`."""
    setting = template.get("oferta", True)
    if setting is False or (
        isinstance(setting, str)
        and setting.strip().casefold() in {"false", "no", "nao", "não"}
    ):
        return False
    return bool(oferta) and bool(oferta.get("ativo", True))


def _infer_engagement_kind(texto: str) -> str:
    """Identifica o tipo de hook escrito manualmente."""
    normalizado = unicodedata.normalize("NFKD", texto or "").encode(
        "ascii", "ignore"
    ).decode().casefold()
    if re.search(r"\b(salva|salve|guardar|guarde|fixe|reler|releia)\b", normalizado):
        return "save"
    return "share" if re.search(
        r"\b(compart\w*|envia\w*|mande|mostre|confira\s+com)\b",
        normalizado,
    ) else "save"


def _default_engagement_hook(template: dict, oferta: dict, index: int) -> tuple[str, str]:
    """Cria o hook oficial quando o JSON não trouxe um texto próprio.

    O compartilhamento é uma regra fixa do perfil: só existe o caminho
    confirmado das contas bloqueadas. Salvamento pode variar e deve dar um
    uso concreto para uma conversa futura.
    """
    kind = "share" if index % 2 == 0 else "save"
    if kind == "share":
        return _CANONICAL_SHARE_HOOK, kind

    pools = oferta.get("engagement_hooks") or {}
    pool = pools.get(kind) if isinstance(pools, dict) else None
    if pool:
        return _pick(pool, index // 2), kind

    return "Salve este post para usar em uma discussão difícil", kind


def _resolve_engagement(tx: dict, template: dict, oferta: dict, index: int) -> tuple[str, str]:
    """Retorna o hook visível do slide 4 e seu tipo.

    ``bonus`` é aceito como fallback para que os JSONs antigos continuem
    renderizando, mas o metadata novo sempre passa a expor o campo próprio.
    """
    hook = str(tx.get("engagement_hook") or tx.get("bonus") or "").strip()
    expected = "share" if index % 2 == 0 else "save"

    # O share não é uma categoria criativa: é um único caminho confirmado no
    # aplicativo. Isso também corrige JSON novo que trouxer um share genérico.
    if expected == "share":
        return _default_engagement_hook(template, oferta, index)

    if hook:
        kind = str(tx.get("engagement_kind", "")).strip().casefold()
        if kind in {"share", "save"}:
            return (hook, kind) if kind == expected else _default_engagement_hook(template, oferta, index)
        inferred = _infer_engagement_kind(hook)
        # Conteúdo legado costuma não ter o tipo. Mantemos marcadores claros
        # (salve/compartilhe) quando eles coincidem com a posição. Se um JSON
        # antigo trouxe uma ação incompatível com a alternância, usa o pool
        # novo do tipo esperado para não publicar dois saves seguidos.
        normalized = _normalizar_texto(hook)
        explicit_marker = bool(re.search(
            r"\b(salv\w*|guard\w*|fixe|reler|releia|compart\w*|envia\w*|mande|mostre)\b",
            normalized,
        ))
        if explicit_marker and inferred != expected:
            return _default_engagement_hook(template, oferta, index)
        return hook, inferred if explicit_marker else expected
    return _default_engagement_hook(template, oferta, index)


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
        "bonus": str(post.get("bonus", "")).strip(),
        "engagement_hook": str(post.get("engagement_hook", "")).strip(),
        "engagement_kind": str(post.get("engagement_kind", "")).strip().casefold(),
        "reference_copy": str(post.get("reference_copy", "")).strip(),
        "cta": str(post.get("cta", "")).strip(),
        "isca": str(post.get("isca", "")).strip(),
        "cta_legenda": str(post.get("cta_legenda", "")).strip(),
        "engagement_cta": str(post.get("engagement_cta", "")).strip(),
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
    oferta = config.load_template_oferta(template)
    guide = content_engine.load_guide(template.get("content_engine"))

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
        ctas = oferta.get("ctas") or template.get("ctas") or [
            "Aprenda a ler pessoas e manter o controle: Método Cavaleiro Branco no link da bio"
        ]
        print(f"[generate] Oferta '{oferta.get('nome', '?')}' ativa: "
              f"CTA final aponta para {oferta.get('produto', 'a oferta')}.")
    else:
        ctas = template.get("ctas") or ["Segue pra mais"]
    nome = template.get("nome", "post")
    created = []
    for i, tx in enumerate(texts):
        points = list(tx["points"])
        if not points:
            print(f"  ! versão {i+1} sem itens; pulando.")
            continue

        # O campo novo entra no slide 4. `bonus` continua sendo lido apenas
        # como fallback para conteúdo legado e não é renderizado duas vezes.
        engagement_hook, engagement_kind = _resolve_engagement(
            tx, template, oferta, i
        ) if template.get("engagement_slide", True) else ("", "")
        engagement_cta = tx.get("engagement_cta") or _pick(
            oferta.get("engagement_ctas") or [], i
        )

        if template.get("usar_cta", True):
            escrito = tx.get("cta", "")
            # Com a oferta ligada, o último slide sempre chama o produto atual.
            # CTAs antigos que só mencionam a bio são substituídos.
            if com_oferta and not _aponta_pra_oferta(escrito, oferta):
                if escrito:
                    print(f"  ~ versão {i+1}: CTA {escrito!r} trocado pelo CTA da oferta.")
                cta = _pick(ctas, i)
            else:
                cta = escrito or _pick(ctas, i)
        else:
            cta = ""  # post termina no último item, como algumas referências

        # Campo legado para uma linha extra no último item. O roteiro novo não
        # usa essa linha; só templates que optarem explicitamente por
        # `legacy_isca_penultimo: true` continuam recebendo-a.
        isca = ""
        if com_oferta and template.get("legacy_isca_penultimo", False):
            isca = tx.get("isca") or _pick(oferta.get("iscas") or [], i)
            if isca:
                points[-1] = f"{points[-1]}\n\n{isca}"

        cta_legenda = ""
        if com_oferta:
            escrito_legenda = tx.get("cta_legenda", "")
            cta_legenda = (
                escrito_legenda
                if _aponta_pra_oferta(escrito_legenda, oferta)
                else _pick(oferta.get("legenda_ctas") or [], i)
            )

        qa = content_engine.evaluate_post(
            {
                "title": tx["title"],
                "points": points,
                "engagement_hook": engagement_hook,
                "engagement_kind": engagement_kind,
                "cta": cta,
                "caption": tx["caption"] or tx["title"],
                "engagement_cta": engagement_cta,
                "cta_legenda": cta_legenda,
            },
            template,
            guide,
        )
        if qa["status"] == "descartar":
            motivo = ", ".join(qa["hard_fail"] or qa["warnings"])
            print(f"  x versao {i+1}: descartada pelo motor ({motivo or 'score baixo'}; "
                  f"score {qa['score']}).")
            continue

        needed = (
            int(bool(template.get("capa", True)))
            + len(points)
            + int(bool(engagement_hook))
            + int(bool(cta))
        )
        chosen = selector.select_n(images, needed, rng)

        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        short = hashlib.sha1(f"{nome}{i}{ts}{rng.random()}".encode()).hexdigest()[:6]
        post_id = f"{slugify(nome)}-{ts}-{short}"
        post_dir = out_root / post_id

        files = compose.render_replica(
            chosen, tx["title"], points, cta, settings, post_dir,
            engagement_hook=engagement_hook,
            engagement_kind=engagement_kind,
            engagement_after=int(template.get("engagement_after", 2)),
            include_title=bool(template.get("capa", True)),
        )

        caption = build_caption(
            tx["caption"] or tx["title"],
            tx["hashtags"],
            cta_legenda,
            engagement_cta,
        )
        (post_dir / "caption.txt").write_text(caption, encoding="utf-8")

        meta = {
            "post_id": post_id,
            "template": nome,
            "perfil": template.get("perfil", ""),
            "reference_copy": tx.get("reference_copy", ""),
            "tema": template.get("tema", ""),
            "estilo": style_name,
            "estilo_pastas": [d.name for d in style_dirs],
            "origem": template.get("origem", {}),
            "title": tx["title"],
            "points": points,
            "bonus": tx.get("bonus", ""),
            "engagement_hook": engagement_hook,
            "engagement_kind": engagement_kind,
            "engagement_after": int(template.get("engagement_after", 2)),
            "cta": cta,
            "isca": isca,
            "cta_legenda": cta_legenda,
            "engagement_cta": engagement_cta,
            "qa": qa,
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
