"""Postagem no TikTok pela API da Zernio (alternativa ao navegador).

Por que existe: o fluxo do TikTok Studio pelo navegador funciona, mas custa uma
sessão inteira de cliques por post. A Zernio é um intermediário que já tem o app
auditado no TikTok, então dá pra subir carrossel de foto por HTTP.

Fluxo de um post:
  1. presign  -> POST /media/presign devolve uploadUrl + publicUrl
  2. upload   -> PUT do slide direto no uploadUrl (sem auth)
  3. criar    -> POST /posts com os publicUrl em mediaItems

Dois modos de entrega:
  --publicar / --agendar : DIRECT_POST. Vai pro ar sozinho. Não dá pra escolher
                           som dos Favoritos; só `autoAddMusic` (o TikTok
                           escolhe) ou nenhum som.
  --rascunho             : manda pra caixa de entrada do app (post_mode
                           MEDIA_UPLOAD). Você abre o TikTok, põe o som de
                           `meta.json["som"]` e publica. Não aceita agendamento.

Uso:
    python -m src.zernio --contas                    # o que está conectado
    python -m src.zernio --conectar                  # URL de OAuth do TikTok
    python -m src.zernio --proximo --dry-run         # mostra o payload, não envia
    python -m src.zernio --proximo --rascunho        # manda pra inbox do app
    python -m src.zernio --proximo --agendar "2026-08-13 12:00"
    python -m src.zernio --post <post_id> --publicar
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import re
from datetime import datetime
from pathlib import Path

import requests

from . import config, fila

API_BASE = "https://zernio.com/api/v1"
TIMEZONE = "America/Sao_Paulo"
# TikTok trunca o título do carrossel em 90 caracteres e remove as hashtags dele.
TITULO_MAX = 90
# Limite do TikTok por imagem. Os slides ficam em ~0,9 MB, mas vale checar.
IMAGEM_MAX_MB = 20.0


class ZernioNaoConfigurado(RuntimeError):
    pass


def _key() -> str:
    key = config.env("ZERNIO_API_KEY")
    if not key:
        raise ZernioNaoConfigurado(
            "ZERNIO_API_KEY não está no .env. Pegue a chave em zernio.com e "
            "copie .env.example para .env."
        )
    return key


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_key()}",
        "Content-Type": "application/json",
    }


def _get(path: str, **params) -> dict:
    r = requests.get(f"{API_BASE}{path}", headers=_headers(),
                     params=params or None, timeout=60)
    r.raise_for_status()
    return r.json()


def _post(path: str, payload: dict) -> dict:
    r = requests.post(f"{API_BASE}{path}", headers=_headers(),
                      json=payload, timeout=120)
    if r.status_code >= 400:
        # A Zernio devolve o motivo no corpo; sem isso o erro vira só "400".
        raise RuntimeError(f"POST {path} -> {r.status_code}: {r.text}")
    return r.json()


# --------------------------------------------------------------------------- #
# Contas
# --------------------------------------------------------------------------- #

def listar_contas() -> list[dict]:
    return _get("/accounts").get("accounts", [])


def conta_tiktok(perfil: str = "") -> dict:
    """Seleciona a conta do post pelo @ do perfil; nunca adivinha entre várias."""
    contas = [c for c in listar_contas() if c.get("platform") == "tiktok"]
    if not contas:
        raise ZernioNaoConfigurado(
            "Nenhuma conta do TikTok conectada na Zernio.\n"
            "Rode: python -m src.zernio --conectar\n"
            "Abra a URL no navegador, autorize e rode --contas pra confirmar."
        )
    if perfil:
        esperado = perfil.strip().lstrip("@").casefold()
        correspondentes = [
            c for c in contas
            if str(c.get("username", "")).strip().lstrip("@").casefold() == esperado
        ]
        if len(correspondentes) == 1:
            return correspondentes[0]
        if not correspondentes:
            conectadas = ", ".join(f"@{c.get('username', '?')}" for c in contas)
            raise ZernioNaoConfigurado(
                f"O post está marcado para {perfil}, mas essa conta não foi encontrada. "
                f"Contas TikTok conectadas: {conectadas or '(sem usuário identificado)'}."
            )
        raise ZernioNaoConfigurado(
            f"Mais de uma conta TikTok corresponde a {perfil}; selecione uma conta única."
        )
    if len(contas) > 1:
        raise ZernioNaoConfigurado(
            "Há mais de uma conta TikTok conectada e este post não tem 'perfil' "
            "em meta.json. Informe o perfil antes de enviar."
        )
    return contas[0]


def url_conexao(profile_id: str = "") -> str:
    profile_id = profile_id or config.env("ZERNIO_PROFILE_ID") or ""
    if not profile_id:
        perfis = _get("/profiles").get("profiles", [])
        if not perfis:
            raise ZernioNaoConfigurado("Nenhum profile na conta Zernio.")
        profile_id = perfis[0]["_id"]
    return _get("/connect/tiktok", profileId=profile_id)["authUrl"]


def creator_info(account_id: str) -> dict:
    """Níveis de privacidade que a conta aceita. Mandar um valor fora da lista
    faz o post falhar do lado do TikTok."""
    return _get(f"/accounts/{account_id}/tiktok/creator-info")


# --------------------------------------------------------------------------- #
# Mídia
# --------------------------------------------------------------------------- #

def subir_imagem(caminho: Path) -> str:
    """presign + PUT. Devolve a URL pública (vale 7 dias no storage da Zernio)."""
    tamanho = caminho.stat().st_size
    mb = tamanho / (1024 * 1024)
    if mb > IMAGEM_MAX_MB:
        raise RuntimeError(
            f"{caminho.name}: {mb:.1f} MB passa do limite de {IMAGEM_MAX_MB} MB "
            "por imagem do TikTok. Rode com --leve."
        )
    content_type = mimetypes.guess_type(caminho.name)[0] or "image/jpeg"

    presign = _post("/media/presign", {
        "filename": caminho.name,
        "contentType": content_type,
        "size": tamanho,
    })

    with open(caminho, "rb") as fh:
        put = requests.put(presign["uploadUrl"], data=fh,
                           headers={"Content-Type": content_type}, timeout=300)
    put.raise_for_status()
    return presign["publicUrl"]


# --------------------------------------------------------------------------- #
# Post
# --------------------------------------------------------------------------- #

def _titulo(meta: dict) -> str:
    """O `content` vira o título do carrossel: sem hashtag e até 90 chars."""
    bruto = (meta.get("title") or meta.get("hook") or "").strip()
    bruto = re.sub(r"#\S+", "", bruto).strip()
    if len(bruto) <= TITULO_MAX:
        return bruto
    return bruto[:TITULO_MAX - 1].rstrip() + "…"


def _quando(agendar: str) -> str:
    """'2026-08-13 12:00' -> ISO 8601 que a Zernio aceita em scheduledFor."""
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(agendar, fmt).isoformat(timespec="seconds")
        except ValueError:
            continue
    raise ValueError(f"Data não reconhecida: {agendar!r} (use 'AAAA-MM-DD HH:MM').")


def montar_payload(preparado: dict, meta: dict, account_id: str, *,
                   rascunho: bool = False, agendar: str = "",
                   privacidade: str = "PUBLIC_TO_EVERYONE",
                   auto_musica: bool = False,
                   image_urls: list[str] | None = None) -> dict:
    tiktok = {
        "contentPreviewConfirmed": True,   # exigência legal do TikTok
        "expressConsentGiven": True,       # idem
        "mediaType": "photo",
        "photoCoverIndex": 0,
        "description": preparado["caption"],   # legenda de verdade (até 4000)
    }
    if rascunho:
        # Caixa de entrada do app: quem define privacidade e som é você, no
        # TikTok. Mandar privacyLevel aqui não tem efeito.
        tiktok["draft"] = True
    else:
        tiktok["privacyLevel"] = privacidade
        tiktok["allowComment"] = True
        tiktok["autoAddMusic"] = auto_musica

    payload = {
        "content": _titulo(meta),
        "mediaItems": [{"type": "image", "url": u} for u in (image_urls or [])],
        "platforms": [{"platform": "tiktok", "accountId": account_id}],
        "tiktokSettings": tiktok,
    }
    if rascunho:
        # Para TikTok, o rascunho que chega ao app é o envio imediato com a
        # marca de draft dentro de tiktokSettings. `isDraft` no nível principal
        # cria apenas um rascunho interno da Zernio, sem entregar à inbox.
        payload["publishNow"] = True
    elif agendar:
        payload["scheduledFor"] = _quando(agendar)
        payload["timezone"] = TIMEZONE
    else:
        payload["publishNow"] = True
    return payload


def enviar(post_dir: Path, *, rascunho: bool = False, agendar: str = "",
           leve: bool = False, auto_musica: bool = False,
           privacidade: str = "PUBLIC_TO_EVERYONE", dry_run: bool = False) -> dict:
    preparado = fila.preparar(post_dir, leve=leve)
    meta = json.loads((post_dir / "meta.json").read_text(encoding="utf-8"))
    slides = [Path(p) for p in preparado["slides"]]

    if dry_run:
        payload = montar_payload(
            preparado, meta, "<accountId>", rascunho=rascunho, agendar=agendar,
            privacidade=privacidade, auto_musica=auto_musica,
            image_urls=[f"<url do {s.name}>" for s in slides],
        )
        return {"dry_run": True, "post_id": preparado["post_id"], "payload": payload}

    conta = conta_tiktok(str(meta.get("perfil") or ""))
    account_id = conta.get("_id") or conta.get("id")

    if not rascunho:
        permitidos = creator_info(account_id)
        opcoes = (permitidos.get("privacyLevelOptions")
                  or permitidos.get("privacy_level_options") or [])
        if opcoes and privacidade not in opcoes:
            raise RuntimeError(
                f"A conta não aceita privacidade {privacidade}. Opções: {opcoes}"
            )

    print(f"  subindo {len(slides)} slides ({preparado['tamanho_mb']} MB)...")
    urls = []
    for i, s in enumerate(slides, 1):
        urls.append(subir_imagem(s))
        print(f"    {i}/{len(slides)} {s.name}")

    payload = montar_payload(preparado, meta, account_id, rascunho=rascunho,
                             agendar=agendar, privacidade=privacidade,
                             auto_musica=auto_musica, image_urls=urls)
    resp = _post("/posts", payload)
    return {"post_id": preparado["post_id"], "resposta": resp}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def _achar_post(post_id: str) -> Path:
    aprovado = config.resolve_path(
        config.load_settings()["paths"]["output"]) / "aprovado" / post_id
    if not aprovado.exists():
        raise FileNotFoundError(f"Post não encontrado em aprovado/: {post_id}")
    return aprovado


def main() -> None:
    ap = argparse.ArgumentParser(description="Posta no TikTok pela API da Zernio.")
    ap.add_argument("--contas", action="store_true", help="Lista contas conectadas.")
    ap.add_argument("--conectar", action="store_true", help="Imprime a URL de OAuth.")
    ap.add_argument("--proximo", action="store_true", help="Primeiro post da fila.")
    ap.add_argument("--post", metavar="POST_ID", help="Um post específico.")
    ap.add_argument("--rascunho", action="store_true",
                    help="Manda pra caixa de entrada do app (você põe o som).")
    ap.add_argument("--publicar", action="store_true", help="Publica na hora.")
    ap.add_argument("--agendar", metavar="'AAAA-MM-DD HH:MM'", default="")
    ap.add_argument("--auto-musica", action="store_true",
                    help="Deixa o TikTok escolher a trilha (só no modo direto).")
    ap.add_argument("--privacidade", default="PUBLIC_TO_EVERYONE",
                    choices=["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS",
                             "SELF_ONLY"],
                    help="SELF_ONLY serve pra testar sem expor no feed.")
    ap.add_argument("--leve", action="store_true", help="Comprime os slides antes.")
    ap.add_argument("--dry-run", action="store_true",
                    help="Monta o payload e mostra, sem enviar nada.")
    ap.add_argument("--arquivar", action="store_true",
                    help="Move o post pra output/postado/ depois de enviar.")
    args = ap.parse_args()

    if args.conectar:
        print(url_conexao())
        print("\nAbra no navegador, autorize e depois rode: "
              "python -m src.zernio --contas")
        return

    if args.contas:
        contas = listar_contas()
        if not contas:
            print("Nenhuma conta conectada. Rode: python -m src.zernio --conectar")
            return
        for c in contas:
            print(f"- {c.get('platform')}: @{c.get('username', '?')} "
                  f"(id {c.get('_id') or c.get('id')})")
        return

    if args.post:
        post_dir = _achar_post(args.post)
    elif args.proximo:
        posts = fila._posts_aprovados()
        if not posts:
            print("Nenhum post aprovado em output/aprovado/.")
            return
        post_dir = posts[0]
    else:
        ap.error("escolha --proximo, --post <id>, --contas ou --conectar")

    if not (args.rascunho or args.publicar or args.agendar or args.dry_run):
        ap.error("escolha o modo: --rascunho, --publicar, --agendar ou --dry-run")

    print(f"[zernio] {post_dir.name}")
    resultado = enviar(post_dir, rascunho=args.rascunho, agendar=args.agendar,
                       leve=args.leve, auto_musica=args.auto_musica,
                       privacidade=args.privacidade, dry_run=args.dry_run)
    print(json.dumps(resultado, ensure_ascii=False, indent=2))

    if args.arquivar and not args.dry_run:
        resposta = resultado.get("resposta", {})
        post_result = resposta.get("post", {})
        falhou = post_result.get("status") == "failed" or bool(
            resposta.get("error")
        )
        if falhou:
            print("! envio falhou; post mantido fora da fila para revisão.")
        else:
            status = "rascunho_enviado" if args.rascunho else "postado"
            destino = fila.marcar_postado(
                post_dir.name, agendado=args.agendar, status=status
            )
            print(f"✓ arquivado em {destino}")


if __name__ == "__main__":
    main()
