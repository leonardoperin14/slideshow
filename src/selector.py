"""Seleção de imagens das pastas de estilo (styles/ e banco de imagens/)."""
from __future__ import annotations

import random
from pathlib import Path

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".jfif", ".avif"}


def list_images(style_dir: Path) -> list[Path]:
    """Lista as imagens de uma pasta de estilo (ordenadas)."""
    if not style_dir.exists():
        raise FileNotFoundError(f"Pasta de estilo não encontrada: {style_dir}")
    imgs = [
        p for p in sorted(style_dir.iterdir())
        if p.is_file()
        and p.suffix.lower() in IMAGE_EXTS
        # Folhas de contato e prévias são artefatos de revisão, não fundos.
        and not p.name.casefold().startswith(("contact-sheet", "post-preview"))
    ]
    return imgs


def style_roots(settings: dict) -> list[Path]:
    """Pastas-raiz onde procurar um estilo, em ordem de prioridade."""
    from . import config

    paths = settings.get("paths", {})
    roots = [paths.get("styles", "styles")]
    bank = paths.get("image_bank")
    if bank:
        roots.append(bank)
    return [config.resolve_path(r) for r in roots]


def available_styles(settings: dict) -> dict[str, Path]:
    """Todos os estilos disponíveis (nome da pasta -> caminho), de todas as raízes."""
    found: dict[str, Path] = {}
    for root in style_roots(settings):
        if not root.exists():
            continue
        for d in sorted(root.iterdir()):
            if d.is_dir() and d.name not in found and list_images(d):
                found[d.name] = d
    return found


def resolve_style_dirs(estilo: str | list[str], settings: dict) -> list[Path]:
    """Resolve o campo `estilo` do template (nome ou lista de nomes) em pastas.

    Procura em `paths.styles` e depois em `paths.image_bank`. Aceita também um
    caminho relativo à raiz do projeto (ex.: "banco de imagems/pinterest-anime").
    """
    names = [estilo] if isinstance(estilo, str) else list(estilo or [])
    names = [str(n).strip() for n in names if str(n).strip()]
    if not names:
        raise ValueError("Template sem 'estilo'. Defina o nome da pasta de imagens.")

    roots = style_roots(settings)
    dirs: list[Path] = []
    for name in names:
        for root in roots:
            cand = root / name
            if cand.is_dir():
                dirs.append(cand)
                break
        else:
            from . import config

            direto = config.resolve_path(name)
            if direto.is_dir():
                dirs.append(direto)
                continue
            disponiveis = ", ".join(available_styles(settings)) or "(nenhum)"
            raise FileNotFoundError(
                f"Estilo '{name}' não encontrado em {[str(r) for r in roots]}.\n"
                f"Estilos disponíveis: {disponiveis}"
            )
    return dirs


def list_images_multi(dirs: list[Path]) -> list[Path]:
    """Junta as imagens de várias pastas de estilo, sem duplicar."""
    imgs: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        for p in list_images(d):
            key = str(p.resolve()).lower()
            if key not in seen:
                seen.add(key)
                imgs.append(p)
    return imgs


def select_n(images: list[Path], k: int, rng: random.Random) -> list[Path]:
    """Escolhe K imagens (uma por slide), embaralhadas. Sem repetição quando há
    imagens suficientes; se faltarem, completa reutilizando (com aviso)."""
    if not images:
        raise ValueError("A pasta de estilo não tem imagens.")
    if k <= len(images):
        return rng.sample(images, k)
    print(f"[selector] AVISO: {k} slides mas só {len(images)} imagens no estilo; "
          f"algumas serão reutilizadas.")
    chosen = images[:]
    rng.shuffle(chosen)
    while len(chosen) < k:
        chosen.append(rng.choice(images))
    return chosen


def main() -> None:
    """`python -m src.selector` lista os estilos disponíveis e quantas imagens têm."""
    from . import config

    settings = config.load_settings()
    estilos = available_styles(settings)
    if not estilos:
        print("Nenhum estilo encontrado. Crie pastas em styles/ ou no banco de imagens.")
        return
    print(f"{len(estilos)} estilo(s) disponível(is):\n")
    for name, path in estilos.items():
        print(f"  {name:<34} {len(list_images(path)):>3} imagens   ({path.parent.name}/)")


if __name__ == "__main__":
    main()
