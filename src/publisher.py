"""Publica (ou exporta) os posts aprovados.

Fluxo:
  - Lê cada pasta em output/aprovado/.
  - Modo padrão: EXPORTAR — copia os slides + caption para output/export/<post_id>/
    (fácil de mandar pro celular e postar manualmente, adicionando a música no app).
  - Modo --tiktok: envia via Content Posting API para a inbox do TikTok
    (requer credenciais no .env e imagens acessíveis por URL — ver tiktok_api.py).
  - Em ambos os casos, move a pasta para output/postado/ ao concluir.

Uso:
    python -m src.publisher                 # exporta para output/export/
    python -m src.publisher --export "E:/tiktok"   # exporta para pasta/pendrive
    python -m src.publisher --tiktok        # envia via API do TikTok (Fase 2)
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from . import config


def _iter_approved(approved_dir: Path):
    if not approved_dir.exists():
        return
    for d in sorted(approved_dir.iterdir()):
        if d.is_dir() and (d / "meta.json").exists():
            yield d


def _load_meta(post_dir: Path) -> dict:
    return json.loads((post_dir / "meta.json").read_text(encoding="utf-8"))


def export_post(post_dir: Path, export_root: Path) -> None:
    dest = export_root / post_dir.name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(post_dir, dest)
    meta = _load_meta(post_dir)
    print(f"  ✓ exportado: {dest}")
    if meta.get("musica"):
        print(f"    música p/ adicionar no app: {meta['musica']}")


def publish_tiktok(post_dir: Path) -> None:
    from . import tiktok_api

    meta = _load_meta(post_dir)
    caption = (post_dir / "caption.txt").read_text(encoding="utf-8")
    # ATENÇÃO: a API baixa as imagens por URL pública. É preciso hospedar os slides
    # e passar as URLs aqui. Ex.: subir para um bucket/servidor e montar a lista.
    image_urls = meta.get("image_urls", [])
    if not image_urls:
        raise RuntimeError(
            f"{post_dir.name}: sem 'image_urls' no meta.json. "
            "Hospede os slides publicamente e adicione as URLs, ou use o modo --export."
        )
    resp = tiktok_api.upload_photo_post(image_urls, caption, title=meta.get("hook", ""))
    print(f"  ✓ enviado ao TikTok (inbox): {resp}")
    print(f"    abra o app, adicione a música '{meta.get('musica','')}' e publique.")


def main() -> None:
    ap = argparse.ArgumentParser(description="Publica/exporta posts aprovados.")
    ap.add_argument("--tiktok", action="store_true", help="Enviar via API do TikTok.")
    ap.add_argument("--export", nargs="?", const="", default=None,
                    help="Exportar para uma pasta (padrão: output/export).")
    args = ap.parse_args()

    settings = config.load_settings()
    out_root = config.resolve_path(settings["paths"]["output"])
    approved = out_root / "aprovado"
    posted = out_root / "postado"
    posted.mkdir(parents=True, exist_ok=True)

    posts = list(_iter_approved(approved))
    if not posts:
        print(f"Nenhum post aprovado em: {approved}")
        return

    if args.tiktok:
        mode = "tiktok"
        export_root = None
    else:
        mode = "export"
        export_root = Path(args.export) if args.export else (out_root / "export")
        export_root.mkdir(parents=True, exist_ok=True)

    for post_dir in posts:
        print(f"[{mode}] {post_dir.name}")
        try:
            if mode == "tiktok":
                publish_tiktok(post_dir)
            else:
                export_post(post_dir, export_root)
        except Exception as exc:  # noqa: BLE001
            print(f"  ✗ falhou: {exc}")
            continue
        shutil.move(str(post_dir), str(posted / post_dir.name))

    print(f"\nConcluído. Postados/arquivados em: {posted}")


if __name__ == "__main__":
    main()
