"""Integração com a Content Posting API do TikTok (Fase 2).

Fluxo usado: PHOTO + MEDIA_UPLOAD -> envia o carrossel para a CAIXA DE ENTRADA
(inbox) da conta. Você abre o app do TikTok, adiciona a música pré-selecionada e
publica. MEDIA_UPLOAD não publica sozinho, então não cai na restrição de "post
privado" que a API impõe a apps ainda não auditados.

Pré-requisitos:
  1. Criar um app em https://developers.tiktok.com/ e habilitar "Content Posting API".
  2. Escopos: video.upload / photo (conforme o portal). Autorizar sua conta (OAuth)
     e obter um ACCESS TOKEN.
  3. Preencher no .env: TIKTOK_CLIENT_KEY, TIKTOK_CLIENT_SECRET, TIKTOK_ACCESS_TOKEN.

Observação: a API de foto aceita imagens por URL pública (PULL_FROM_URL). Se você
for postar via API, as imagens precisam estar acessíveis por URL. Para começar sem
essa complexidade, use o modo de EXPORTAR (ver publisher.py --export).

Docs:
  https://developers.tiktok.com/doc/content-posting-api-reference-photo-post
"""
from __future__ import annotations

from pathlib import Path

import requests

from . import config

API_BASE = "https://open.tiktokapis.com/v2"


class TikTokNotConfigured(RuntimeError):
    pass


def _access_token() -> str:
    token = config.env("TIKTOK_ACCESS_TOKEN")
    if not token:
        raise TikTokNotConfigured(
            "TIKTOK_ACCESS_TOKEN não configurado no .env. "
            "Use o modo de exportar (publisher.py --export) ou configure a API."
        )
    return token


def upload_photo_post(image_urls: list[str], caption: str, title: str = "") -> dict:
    """Envia um carrossel de fotos para a inbox do TikTok (MEDIA_UPLOAD).

    image_urls: URLs públicas das imagens (o TikTok baixa delas via PULL_FROM_URL).
    Retorna o JSON de resposta da API.
    """
    token = _access_token()
    url = f"{API_BASE}/post/publish/content/init/"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
    }
    payload = {
        "post_info": {
            "title": title or caption[:90],
            "description": caption,
        },
        "source_info": {
            "source": "PULL_FROM_URL",
            "photo_cover_index": 0,
            "photo_images": image_urls,
        },
        "post_mode": "MEDIA_UPLOAD",  # vai para a inbox; você finaliza no app
        "media_type": "PHOTO",
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    return resp.json()
