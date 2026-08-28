"""Ingestão de um post de referência a partir do LINK (em vez de prints manuais).

Baixa os slides do post e a legenda para `references/<slug>/`, junto com um
`source.json` descrevendo a origem. Depois disso o fluxo é o mesmo de sempre:
o Claude Code lê as imagens baixadas, escreve as variações e o Python renderiza
com as SUAS imagens e o SEU texto.

Não precisa de navegador: tenta uma API pública, depois o yt-dlp, depois o HTML cru.

Uso:
    python -m src.ingest "https://www.tiktok.com/@user/photo/123..."
    python -m src.ingest "<url>" --nome manipulacao
    python -m src.ingest "<url>" --cookies chrome      # se pedir login
    python -m src.ingest "<url>" --modo ytdlp          # força um backend
    python -m src.ingest "<url>" --html pagina_salva.html   # página salva na mão
    python -m src.ingest --nome meutema --urls urls.txt      # lista de URLs de imagem
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterator

import requests

from . import config

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)
HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}


class IngestError(RuntimeError):
    """Falha ao obter o post (bloqueio, link inválido, post sem imagens...)."""


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "post"


def slug_from_url(url: str) -> str:
    """Nome de pasta a partir do link (ex.: tiktok-@fulano-7412345678)."""
    m = re.search(r"tiktok\.com/@([\w.\-]+)/(?:photo|video)/(\d+)", url)
    if m:
        return slugify(f"tiktok-{m.group(1)}-{m.group(2)}")
    m = re.search(r"instagram\.com/(?:p|reel)/([\w\-]+)", url)
    if m:
        return slugify(f"instagram-{m.group(1)}")
    m = re.search(r"/(\d{8,})", url)
    if m:
        return slugify(f"post-{m.group(1)}")
    return slugify(re.sub(r"^https?://(www\.)?", "", url))[:60]


def _walk(obj: Any) -> Iterator[Any]:
    """Percorre recursivamente dicts/listas de um JSON."""
    yield obj
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


# --------------------------------------------------------------------------- #
# Download da página
# --------------------------------------------------------------------------- #
def fetch_html(url: str, timeout: int = 30) -> str:
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
    except requests.RequestException as exc:
        raise IngestError(f"Não consegui acessar o link: {exc}") from exc
    if r.status_code != 200:
        raise IngestError(f"O site respondeu HTTP {r.status_code} para {url}")
    return r.text


# --------------------------------------------------------------------------- #
# Extração
# --------------------------------------------------------------------------- #
_SCRIPT_IDS = ("__UNIVERSAL_DATA_FOR_REHYDRATION__", "SIGI_STATE", "__NEXT_DATA__")


def _embedded_json(html: str) -> list[dict]:
    """Extrai os blobs JSON que o TikTok/Instagram embutem na página."""
    blobs: list[dict] = []
    for sid in _SCRIPT_IDS:
        for m in re.finditer(
            rf'<script[^>]+id="{sid}"[^>]*>(.*?)</script>', html, re.DOTALL
        ):
            try:
                blobs.append(json.loads(m.group(1)))
            except json.JSONDecodeError:
                pass
    return blobs


def extract_post(html: str) -> dict:
    """Retorna {image_urls, caption, autor, musica} a partir do HTML do post."""
    for blob in _embedded_json(html):
        for node in _walk(blob):
            if not isinstance(node, dict) or "imagePost" not in node:
                continue
            image_post = node.get("imagePost") or {}
            urls: list[str] = []
            for img in image_post.get("images") or []:
                url_list = ((img or {}).get("imageURL") or {}).get("urlList") or []
                if url_list:
                    urls.append(url_list[0])
            if not urls:
                continue
            music = node.get("music") or {}
            author = node.get("author") or {}
            return {
                "image_urls": urls,
                "caption": (node.get("desc") or image_post.get("title") or "").strip(),
                "autor": author.get("uniqueId") or author.get("nickname") or "",
                "musica": " - ".join(
                    x for x in (music.get("title"), music.get("authorName")) if x
                ),
            }

    # Fallback genérico: og:image (normalmente só a capa).
    ogs = re.findall(
        r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html
    ) or re.findall(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', html)
    if ogs:
        desc = re.search(
            r'<meta[^>]+property="og:description"[^>]+content="([^"]*)"', html
        )
        return {
            "image_urls": list(dict.fromkeys(ogs)),
            "caption": (desc.group(1) if desc else "").strip(),
            "autor": "",
            "musica": "",
        }

    raise IngestError(
        "Não achei os slides no HTML. O site provavelmente exigiu login/captcha.\n"
        "Use o modo navegador (veja /clonar-post) ou salve a página e rode com --html."
    )


# --------------------------------------------------------------------------- #
# Backends (tentados em ordem por `--modo auto`)
# --------------------------------------------------------------------------- #
TIKWM_API = "https://www.tikwm.com/api/"


def _api_url() -> str:
    """Endpoint da API pública (trocável em settings.yaml: ingest.api_url)."""
    try:
        return config.load_settings().get("ingest", {}).get("api_url") or TIKWM_API
    except Exception:
        return TIKWM_API


def via_api(url: str, **_) -> dict:
    """API pública (tikwm): resolve o post sem navegador e sem login.

    É o ÚNICO caminho sem navegador que funciona pra carrossel do TikTok: o site
    responde com um desafio WAF em JavaScript pra qualquer requisição direta.
    Em troca, o link do post (público) passa por um servidor de terceiros.
    """
    try:
        r = requests.get(
            _api_url(), params={"url": url, "hd": 1}, headers=HEADERS, timeout=40
        )
        r.raise_for_status()
        payload = r.json()
    except (requests.RequestException, ValueError) as exc:
        raise IngestError(f"API pública indisponível: {exc}") from exc

    if payload.get("code") != 0:
        raise IngestError(f"API pública recusou o link: {payload.get('msg')}")

    data = payload.get("data") or {}
    images = [u for u in (data.get("images") or []) if u]
    if not images:
        raise IngestError(
            "A API respondeu, mas esse link não é um carrossel de fotos "
            "(parece ser vídeo). Use um post em Photo Mode."
        )
    music = data.get("music_info") or {}
    author = data.get("author") or {}
    return {
        "image_urls": images,
        "caption": (data.get("title") or "").strip(),
        "autor": author.get("unique_id") or author.get("nickname") or "",
        "musica": " - ".join(
            x for x in (music.get("title"), music.get("author")) if x
        ),
    }


def _images_from_ytdlp_info(info: dict) -> list[str]:
    """Acha as URLs dos slides no JSON do yt-dlp (formato varia por versão)."""
    for node in _walk(info):
        if isinstance(node, dict) and "imagePost" in node:
            urls = [
                (((img or {}).get("imageURL") or {}).get("urlList") or [None])[0]
                for img in (node["imagePost"] or {}).get("images") or []
            ]
            urls = [u for u in urls if u]
            if urls:
                return urls
    # Fallback: posts de foto viram "entries" (uma por slide) em algumas versões.
    urls = []
    for entry in info.get("entries") or []:
        u = entry.get("url") or (entry.get("thumbnails") or [{}])[-1].get("url")
        if u:
            urls.append(u)
    return urls


def via_ytdlp(url: str, cookies: str | None = None, **_) -> dict:
    """yt-dlp com os cookies do navegador. Serve pra Instagram e afins.

    Não resolve carrossel do TikTok: o extrator só reconhece URLs `/video/` e não
    trata `imagePost`. Fica aqui como rede de segurança pros outros sites.
    """
    # O mesmo id funciona em /video/; sem isso o yt-dlp recusa o link direto.
    url = re.sub(r"(tiktok\.com/@[\w.\-]+)/photo/", r"\1/video/", url)
    cmd = [sys.executable, "-m", "yt_dlp", "--dump-single-json",
           "--no-warnings", "--skip-download", url]
    if cookies:
        cmd[-1:-1] = ["--cookies-from-browser", cookies]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    except FileNotFoundError as exc:
        raise IngestError("yt-dlp não instalado (pip install yt-dlp).") from exc
    except subprocess.TimeoutExpired as exc:
        raise IngestError("yt-dlp demorou demais.") from exc
    if proc.returncode != 0 or not proc.stdout.strip():
        msg = (proc.stderr or "").strip().splitlines()
        raise IngestError(f"yt-dlp falhou: {msg[-1] if msg else 'sem saída'}")

    info = json.loads(proc.stdout)
    urls = _images_from_ytdlp_info(info)
    if not urls:
        raise IngestError(
            "yt-dlp abriu o link mas não achou slides (provavelmente é vídeo, "
            "não carrossel de fotos)."
        )
    return {
        "image_urls": urls,
        "caption": (info.get("description") or info.get("title") or "").strip(),
        "autor": info.get("uploader") or info.get("uploader_id") or "",
        "musica": info.get("track") or "",
    }


def via_http(url: str, **_) -> dict:
    """HTML cru da página. Funciona em sites abertos; o TikTok sempre bloqueia."""
    return extract_post(fetch_html(url))


BACKENDS = {"api": via_api, "ytdlp": via_ytdlp, "http": via_http}
ORDEM_AUTO = ("api", "ytdlp", "http")


def resolve_post(url: str, modo: str = "auto", cookies: str | None = None) -> dict:
    """Tenta os backends em ordem até um devolver os slides."""
    nomes = ORDEM_AUTO if modo == "auto" else (modo,)
    erros: list[str] = []
    for nome in nomes:
        print(f"[ingest] tentando backend '{nome}'...")
        try:
            data = BACKENDS[nome](url, cookies=cookies)
            print(f"[ingest] backend '{nome}' achou {len(data['image_urls'])} slide(s).")
            data["backend"] = nome
            return data
        except IngestError as exc:
            print(f"[ingest]   {nome}: {exc}".replace("\n", " "))
            erros.append(f"{nome}: {exc}")
    raise IngestError(
        "Nenhum backend conseguiu ler o post.\n  " + "\n  ".join(erros)
        + "\n\nSaídas: --cookies chrome (se pedir login), --html <pagina salva>, "
        "--urls <lista.txt>, ou o modo navegador do /clonar-post."
    )


# --------------------------------------------------------------------------- #
# Gravação
# --------------------------------------------------------------------------- #
def _ext_from(url: str, content_type: str) -> str:
    if "png" in content_type:
        return ".png"
    if "webp" in content_type:
        return ".webp"
    if "jpeg" in content_type or "jpg" in content_type:
        return ".jpg"
    m = re.search(r"\.(jpe?g|png|webp)(?:\?|$)", url, re.I)
    return f".{m.group(1).lower()}" if m else ".jpg"


def download_images(urls: list[str], dest: Path, referer: str | None = None) -> list[str]:
    """Baixa as imagens em ordem para `dest/slide_NN.<ext>`."""
    dest.mkdir(parents=True, exist_ok=True)
    headers = dict(HEADERS)
    if referer:
        headers["Referer"] = referer
    saved: list[str] = []
    for i, url in enumerate(urls, start=1):
        try:
            r = requests.get(url, headers=headers, timeout=60)
            r.raise_for_status()
        except requests.RequestException as exc:
            print(f"  ! slide {i:02d}: falhou ({exc})")
            continue
        name = f"slide_{i:02d}{_ext_from(url, r.headers.get('Content-Type', ''))}"
        (dest / name).write_bytes(r.content)
        saved.append(name)
        print(f"  ✓ {name}  ({len(r.content) // 1024} KB)")
    if not saved:
        raise IngestError("Nenhuma imagem foi baixada (URLs expiradas ou bloqueadas).")
    return saved


def ingest(
    url: str | None,
    nome: str | None = None,
    html_file: str | None = None,
    urls_file: str | None = None,
    modo: str = "auto",
    cookies: str | None = None,
) -> Path:
    """Baixa o post para references/<slug>/ e devolve a pasta criada."""
    settings = config.load_settings()
    refs_root = config.resolve_path(settings.get("paths", {}).get("references", "references"))

    if urls_file:
        image_urls = [
            ln.strip() for ln in Path(urls_file).read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        data = {"image_urls": image_urls, "caption": "", "autor": "", "musica": "",
                "backend": "urls"}
    elif html_file:
        data = extract_post(Path(html_file).read_text(encoding="utf-8", errors="ignore"))
        data["backend"] = "html"
    else:
        data = resolve_post(url or "", modo=modo, cookies=cookies)

    slug = slugify(nome) if nome else slug_from_url(url or urls_file or "post")
    dest = refs_root / slug
    print(f"[ingest] {len(data['image_urls'])} slide(s) -> {dest}")
    saved = download_images(data["image_urls"], dest, referer=url)

    source = {
        "url": url,
        "slug": slug,
        "backend": data.get("backend", ""),
        "autor": data.get("autor", ""),
        "caption_original": data.get("caption", ""),
        "musica_original": data.get("musica", ""),
        "n_slides": len(saved),
        "arquivos": saved,
    }
    (dest / "source.json").write_text(
        json.dumps(source, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[ingest] OK: {dest}  ({len(saved)} slides + source.json)")
    return dest


def main() -> None:
    ap = argparse.ArgumentParser(description="Baixa um post de referência pelo link.")
    ap.add_argument("url", nargs="?", help="Link do post (TikTok/Instagram/etc).")
    ap.add_argument("--nome", default=None, help="Nome da pasta em references/.")
    ap.add_argument("--html", default=None, help="HTML salvo da página (fallback).")
    ap.add_argument("--urls", default=None, help="Arquivo .txt com URLs das imagens.")
    ap.add_argument("--modo", default="auto", choices=["auto", *BACKENDS],
                    help="Backend a usar (padrão: auto = tenta todos em ordem).")
    ap.add_argument("--cookies", default=None, metavar="NAVEGADOR",
                    help="Usa os cookies do navegador no yt-dlp (ex.: chrome, firefox).")
    args = ap.parse_args()
    if not (args.url or args.html or args.urls):
        ap.error("informe o link, --html ou --urls")
    try:
        ingest(args.url, args.nome, args.html, args.urls, args.modo, args.cookies)
    except IngestError as exc:
        raise SystemExit(f"[ingest] ERRO: {exc}")


if __name__ == "__main__":
    main()
