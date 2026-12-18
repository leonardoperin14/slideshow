"""Fila de postagem: prepara os posts aprovados para o upload automático no
TikTok Studio (feito pelo Claude Code via navegador) e registra o que já foi.

Por que existe: o upload do navegador precisa de caminhos ABSOLUTOS dos slides,
da legenda em uma linha só e de um limite de tamanho (o uploader aceita até
~10 MB por vez). Este módulo entrega isso mastigado e cuida do estado
(aprovado -> postado), pra ninguém postar duas vezes o mesmo post.

Uso:
    python -m src.fila                          # lista o que está aprovado
    python -m src.fila --proximo                # JSON do próximo post a subir
    python -m src.fila --proximo --leve         # idem, comprimindo os slides
    python -m src.fila --marcar-postado <id>    # move p/ output/postado
    python -m src.fila --marcar-postado <id> --agendado "2026-08-09 18:00"
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

from . import config

# Limite do uploader do navegador (10 MB por chamada); deixo folga de segurança.
LIMITE_UPLOAD_MB = 9.0


def _out_root() -> Path:
    settings = config.load_settings()
    return config.resolve_path(settings["paths"]["output"])


def _posts_aprovados() -> list[Path]:
    aprovado = _out_root() / "aprovado"
    if not aprovado.exists():
        return []
    return sorted(d for d in aprovado.iterdir()
                  if d.is_dir() and (d / "meta.json").exists())


def _meta(post_dir: Path) -> dict:
    return json.loads((post_dir / "meta.json").read_text(encoding="utf-8"))


def _slides(post_dir: Path) -> list[Path]:
    return sorted(post_dir.glob("slide_*.jpg"))


def _mb(paths: list[Path]) -> float:
    return sum(p.stat().st_size for p in paths) / (1024 * 1024)


def comprimir(post_dir: Path, alvo_mb: float = LIMITE_UPLOAD_MB) -> list[Path]:
    """Gera uma cópia mais leve dos slides em <post_dir>/upload/ até caber no
    limite do uploader. Mantém 1080x1920; só mexe na qualidade do JPEG."""
    from PIL import Image

    slides = _slides(post_dir)
    if not slides:
        return []
    dest = post_dir / "upload"
    dest.mkdir(exist_ok=True)

    for qualidade in (85, 75, 65, 55):
        saidas = []
        for s in slides:
            out = dest / s.name
            with Image.open(s) as im:
                im.convert("RGB").save(out, "JPEG", quality=qualidade, optimize=True)
            saidas.append(out)
        if _mb(saidas) <= alvo_mb:
            return saidas
    return saidas  # melhor esforço: devolve a versão mais comprimida


def preparar(post_dir: Path, leve: bool = False) -> dict:
    meta = _meta(post_dir)
    caption = (post_dir / "caption.txt").read_text(encoding="utf-8").strip()
    slides = _slides(post_dir)
    tamanho = _mb(slides)

    if leve or tamanho > LIMITE_UPLOAD_MB:
        slides = comprimir(post_dir)
        tamanho = _mb(slides)

    return {
        "post_id": meta.get("post_id", post_dir.name),
        "pasta": str(post_dir),
        "slides": [str(p) for p in slides],
        "n_slides": len(slides),
        "tamanho_mb": round(tamanho, 2),
        "cabe_no_upload": tamanho <= LIMITE_UPLOAD_MB,
        # O TikTok Studio tem um campo de legenda só; \n vira quebra de linha.
        "caption": caption,
        "caption_1linha": caption.replace("\n", " ").strip(),
        "title": meta.get("title", ""),
        "cta": meta.get("cta", ""),
        "musica": meta.get("musica", ""),
        "oferta": meta.get("oferta", ""),
    }


def marcar_postado(
    post_id: str,
    agendado: str = "",
    url: str = "",
    status: str = "postado",
) -> Path:
    aprovado = _out_root() / "aprovado" / post_id
    if not aprovado.exists():
        raise FileNotFoundError(f"Post aprovado não encontrado: {aprovado}")

    meta_path = aprovado / "meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["status"] = "agendado" if agendado else status
    meta["postado_em"] = datetime.now().isoformat(timespec="seconds")
    if agendado:
        meta["agendado_para"] = agendado
    if url:
        meta["url_publicada"] = url
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    # A pasta upload/ é só material temporário do uploader.
    shutil.rmtree(aprovado / "upload", ignore_errors=True)

    postado = _out_root() / "postado"
    postado.mkdir(parents=True, exist_ok=True)
    destino = postado / post_id
    if destino.exists():
        shutil.rmtree(destino)
    shutil.move(str(aprovado), str(destino))
    return destino


def main() -> None:
    ap = argparse.ArgumentParser(description="Fila de postagem do TikTok.")
    ap.add_argument("--proximo", action="store_true",
                    help="Imprime o JSON do próximo post aprovado (pro uploader).")
    ap.add_argument("--leve", action="store_true",
                    help="Comprime os slides antes de subir.")
    ap.add_argument("--marcar-postado", metavar="POST_ID", default=None,
                    help="Move o post de aprovado/ para postado/.")
    ap.add_argument("--agendado", default="",
                    help="Data/hora do agendamento (só registra no meta.json).")
    ap.add_argument("--url", default="", help="URL do post publicado, se tiver.")
    args = ap.parse_args()

    if args.marcar_postado:
        destino = marcar_postado(args.marcar_postado, args.agendado, args.url)
        estado = f"agendado para {args.agendado}" if args.agendado else "postado"
        print(f"✓ {args.marcar_postado}: {estado}. Arquivado em {destino}")
        return

    posts = _posts_aprovados()
    if not posts:
        print("Nenhum post aprovado em output/aprovado/.")
        print("Revise output/para_revisar/ e mova as pastas boas pra lá.")
        return

    if args.proximo:
        print(json.dumps(preparar(posts[0], leve=args.leve),
                         ensure_ascii=False, indent=2))
        return

    print(f"{len(posts)} post(s) aprovado(s) na fila:\n")
    for i, d in enumerate(posts, 1):
        meta = _meta(d)
        slides = _slides(d)
        print(f"{i}. {d.name}")
        print(f"   {meta.get('title', '')}")
        print(f"   {len(slides)} slides, {_mb(slides):.1f} MB | música: "
              f"{meta.get('musica', '-')}")


if __name__ == "__main__":
    main()
