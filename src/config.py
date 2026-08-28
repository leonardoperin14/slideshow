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
    """Oferta central (quiz do link da bio) usada como CTA de todos os posts.

    Se o arquivo não existir, devolve {} e o pipeline volta a usar os `ctas`
    escritos no próprio template."""
    p = Path(path)
    if not p.is_absolute():
        p = ROOT / p
    if not p.exists():
        return {}
    return _read_yaml(p)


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
