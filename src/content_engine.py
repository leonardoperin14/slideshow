"""Regras de geração e controle de qualidade para o motor de conteúdo.

O guia em ``config/content_engine.yaml`` concentra o que foi observado nos
posts de melhor desempenho. A IA recebe as regras como contexto; o renderizador
usa a mesma fonte para descartar candidatos estruturalmente fracos antes de
gravá-los em ``output/para_revisar``.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from . import config

DEFAULT_GUIDE = "config/content_engine.yaml"


def load_guide(path: str | Path | None = None) -> dict[str, Any]:
    """Carrega o guia do motor; a ausência do arquivo não quebra o pipeline."""
    raw = path or DEFAULT_GUIDE
    guide_path = Path(raw)
    if not guide_path.is_absolute():
        guide_path = config.resolve_path(guide_path)
    if not guide_path.exists():
        return {}
    with guide_path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _words(value: str) -> list[str]:
    return re.findall(r"\b[\wÀ-ÿ]+\b", str(value or ""), flags=re.UNICODE)


def _normal(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().casefold())


def _contains_any(text: str, terms: list[str]) -> bool:
    normalized = _normal(text)
    return any(re.search(rf"\b{re.escape(term.casefold())}\b", normalized)
               for term in terms)


def prompt_guidance(template: dict, guide: dict[str, Any] | None = None) -> str:
    """Converte o guia em instruções compactas para a IA de copy."""
    guide = guide or {}
    benchmark = guide.get("benchmark", {})
    rules = guide.get("rules", {})
    qa = guide.get("qa", {})
    preferred = benchmark.get("preferred_items", [5, 7])
    target = benchmark.get("point_target_words", [8, 12])
    lines = [
        "GUIA DE PADRÕES DO MOTOR (use como direção, não como texto para copiar):",
        f"- Itens preferidos: {preferred[0]} a {preferred[-1]}; respeite o intervalo do template.",
        f"- Comprimento alvo por item: {target[0]} a {target[-1]} palavras; uma ideia por tela.",
        "- Roteiro obrigatório: capa/hook, dois pontos, hook de engajamento no slide 4, restante dos pontos e CTA final.",
        "- Hook: promessa específica, autorreferente e fácil de reconhecer ou testar.",
        "- Corpo: preserve as mesmas ideias e a ordem da referência; reescreva apenas frases, exemplos e detalhes.",
        "- Engajamento: alterne compartilhamento indireto e salvamento com motivo concreto; não escreva 'clique para compartilhar'.",
        "- Compartilhamento: use apenas caminhos e resultados confirmados no app; se não houver confirmação, use curiosidade social sem inventar uma função.",
        "- CTA comercial: somente no último slide; conecte a dor percebida ao resultado da oferta e ao link do perfil.",
        "- Ética: reconhecimento e defesa; não ensinar coerção, abuso ou diagnóstico.",
        "Não copie frases, imagens ou CTA das referências; preserve a sequência das ideias e gere redação nova.",
    ]
    for item in rules.get("prioritize", [])[:8]:
        lines.append(f"- Priorize: {item.get('instruction', '')}")
    for item in rules.get("discard", [])[:8]:
        lines.append(f"- Descartar: {item.get('instruction', '')}")
    if qa.get("warn_absolute_words"):
        words = ", ".join(str(x) for x in qa["warn_absolute_words"])
        lines.append(f"- Revise afirmações absolutas ou clínicas, especialmente: {words}.")
    return "\n".join(lines)


def evaluate_post(
    post: dict[str, Any],
    template: dict[str, Any],
    guide: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Avalia uma candidata e retorna score, status, falhas e avisos.

    ``descartar`` é deliberadamente conservador: só ocorre por falha estrutural
    ou por score abaixo do mínimo configurado. A revisão humana continua sendo
    obrigatória para tom, factualidade e adequação comercial.
    """
    guide = guide or {}
    benchmark = guide.get("benchmark", {})
    qa_cfg = guide.get("qa", {})
    points = [str(p).strip() for p in (post.get("points") or []) if str(p).strip()]
    s_cfg = template.get("slides") or {}
    smin = int(s_cfg.get("min", 5))
    smax = int(s_cfg.get("max", 7))
    score = 100
    hard_fail: list[str] = []
    warnings: list[str] = []

    if not post.get("title", "").strip():
        hard_fail.append("capa_sem_titulo")
    if not (smin <= len(points) <= smax):
        hard_fail.append(f"quantidade_de_itens_fora_do_template:{len(points)}")
    if len(set(_normal(p) for p in points)) != len(points):
        hard_fail.append("itens_repetidos")

    title_words = len(_words(post.get("title", "")))
    title_max = int(benchmark.get("title_max_words", 12))
    if title_words > title_max:
        score -= 12
        warnings.append("capa_longa")
    hook_words = qa_cfg.get("hook_words", [])
    if hook_words and not _contains_any(post.get("title", ""), hook_words):
        score -= 10
        warnings.append("capa_sem_marcador_de_promessa")

    target = benchmark.get("point_target_words", [8, 12])
    soft_max = int(benchmark.get("point_soft_max_words", 16))
    hard_max = int(benchmark.get("point_hard_max_words", 24))
    observable_terms = [
        "quem", "quando", "se", "faz", "diz", "muda", "evita", "responde",
        "olha", "silêncio", "ritmo", "pergunta", "interrompe", "decide",
        "conversa", "reação", "comportamento",
    ]
    observable = 0
    risky = qa_cfg.get("warn_absolute_words", [])
    for point in points:
        count = len(_words(point))
        if count > hard_max:
            hard_fail.append(f"item_longo:{count}_palavras")
        elif count > soft_max:
            score -= 7
            warnings.append("item_acima_do_limite_suave")
        elif count < int(target[0]):
            score -= 2
            warnings.append("item_curto_demais")
        if _contains_any(point, observable_terms):
            observable += 1
        if risky and _contains_any(point, risky):
            score -= 5
            warnings.append("afirmacao_absoluta_ou_clinica")
        if re.search(r"https?://|link da bio|siga|me segue", point, re.I):
            score -= 8
            warnings.append("cta_ou_url_dentro_do_item")

    if points and observable < max(1, (len(points) + 1) // 2):
        score -= 12
        warnings.append("poucos_comportamentos_observaveis")

    engagement_hook = str(post.get("engagement_hook", "")).strip()
    engagement_kind = str(post.get("engagement_kind", "")).strip().casefold()
    if template.get("engagement_slide", True) and not engagement_hook:
        hard_fail.append("hook_engajamento_ausente")
    if engagement_hook:
        engagement_words = len(_words(engagement_hook))
        if engagement_words > 20:
            score -= 8
            warnings.append("hook_engajamento_longo")
        if engagement_kind not in {"share", "save"}:
            score -= 4
            warnings.append("tipo_de_engajamento_ausente")
        if engagement_kind == "share" and re.search(
            r"\b(clique|aperte|toque)\s+(para|em)\s+compartilhar\b",
            engagement_hook,
            re.I,
        ):
            score -= 8
            warnings.append("pedido_direto_de_compartilhamento")

    text_blob = " ".join(
        str(post.get(key, ""))
        for key in ("caption", "engagement_hook", "engagement_cta", "cta_legenda")
    )
    engagement_terms = qa_cfg.get("engagement_words", [])
    if engagement_terms and not _contains_any(text_blob, engagement_terms):
        score -= 8
        warnings.append("sem_acao_de_engajamento")

    if template.get("usar_cta", True) and not str(post.get("cta", "")).strip():
        score -= 6
        warnings.append("cta_final_ausente")
    if str(post.get("cta", "")).strip() and not any(
        re.search(pattern, str(post.get("cta", "")), re.I)
        for pattern in (r"link", r"bio", r"guia", r"acesse", r"conheça")
    ):
        score -= 5
        warnings.append("cta_sem_destino_claro")

    minimum = int(qa_cfg.get("min_score", 70))
    score = max(0, min(100, score))
    status = "descartar" if hard_fail or score < minimum else "aprovavel"
    return {
        "score": score,
        "status": status,
        "hard_fail": hard_fail,
        "warnings": sorted(set(warnings)),
        "n_points": len(points),
        "title_words": title_words,
        "point_words": [len(_words(p)) for p in points],
        "engagement_kind": engagement_kind,
        "engagement_words": len(_words(engagement_hook)),
    }


if __name__ == "__main__":
    guide = load_guide()
    print(prompt_guidance({}, guide))
