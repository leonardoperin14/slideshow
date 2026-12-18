"""Carrega configuração global (settings.yaml) e templates de post."""
from __future__ import annotations

import os
from pathlib import Path

import yaml

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:  # dotenv é opcional
    pass

# Raiz do projeto = pasta que contém "src/".
ROOT = Path(__file__).resolve().parent.parent


def _read_yaml(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def load_settings(path: str | Path = "config/settings.yaml") -> dict:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    return _read_yaml(p)


def load_oferta(path: str | Path = "config/oferta.yaml") -> dict:
    """Oferta central usada como CTA e linha de conversão dos posts.

    Se o arquivo não existir, devolve {} e o pipeline volta a usar os `ctas`
    escritos no próprio template."""
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        return {}
    return _read_yaml(p)


def load_template_oferta(
    template: dict,
    default_path: str | Path = "config/oferta.yaml",
) -> dict:
    """Resolve a oferta global ou específica do template.

    ``oferta: true`` (ou ausente) preserva o comportamento atual. Para um
    nicho futuro, o template pode apontar para um YAML próprio com
    ``oferta: config/oferta-relacionamentos.yaml`` ou fornecer um mapa inline.
    ``oferta: false`` desliga o CTA comercial.
    """
    value = template.get("oferta", True)
    if value is False or (
        isinstance(value, str)
        and value.strip().casefold() in {"false", "no", "nao", "não"}
    ):
        return {}
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value.strip().casefold() not in {"true", "yes", "sim"}:
        return load_oferta(value)
    return load_oferta(default_path)


def load_template(path: str | Path) -> dict:
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        raise FileNotFoundError(f"Template não encontrado: {p}")
    return _read_yaml(p)


def resolve_path(rel: str | Path) -> Path:
    """Resolve um caminho relativo à raiz do projeto."""
    p = Path(rel)
    return p if p.is_absolute() else ROOT / p


def env(name: str, default: str | None = None) -> str | None:
    return os.environ.get(name, default)
