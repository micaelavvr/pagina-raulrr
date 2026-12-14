#!/usr/bin/env python3
"""Actualización automatizada de los videos de Mundo Católico.

Origen: RSS público de YouTube (se intenta primero lista de videos normales UULF).
Validación: yt-dlp consulta metadatos públicos; NO descarga videos.
Fallback: pestaña /videos del canal cuando RSS no está disponible.
Seguridad editorial: ante fallos o metadatos incompletos NO cambia el video guardado.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests
import yt_dlp

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "canales.json"
OUTPUT_PATH = ROOT / "data" / "videos.json"
LOG = logging.getLogger("mundo-catolico")
VALID_CHANNEL_ID = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
VALID_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
YOUTUBE_NS = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def utc_string(timestamp: Any = None, upload_date: Any = None) -> str:
    if isinstance(timestamp, (int, float)) and timestamp > 0:
        return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if isinstance(upload_date, str) and re.fullmatch(r"\d{8}", upload_date):
        return f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:]}T00:00:00Z"
    return ""


def parse_feed(xml_text: str) -> list[dict[str, str]]:
    """Analiza Atom de YouTube. No inventa videos si el XML está vacío."""
    root = ET.fromstring(xml_text)
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for entry in root.findall("atom:entry", YOUTUBE_NS):
        video_id = (entry.findtext("yt:videoId", default="", namespaces=YOUTUBE_NS) or "").strip()
        if not VALID_VIDEO_ID.fullmatch(video_id) or video_id in seen:
            continue
        seen.add(video_id)
        results.append({
            "video_id": video_id,
            "title": entry.findtext("atom:title", default="", namespaces=YOUTUBE_NS) or "",
            "published_at": entry.findtext("atom:published", default="", namespaces=YOUTUBE_NS) or "",
        })
    results.sort(key=lambda item: item["published_at"], reverse=True)
    return results


def extract_channel_id(html: str) -> str | None:
    patterns = [
        r'"externalId"\s*:\s*"(UC[A-Za-z0-9_-]{22})"',
        r'"channelId"\s*:\s*"(UC[A-Za-z0-9_-]{22})"',
        r'<meta\s+itemprop="channelId"\s+content="(UC[A-Za-z0-9_-]{22})"',
        r'<link[^>]+href="https://www\.youtube\.com/channel/(UC[A-Za-z0-9_-]{22})"',
    ]
    for pattern in patterns:
        match = re.search(pattern, html)
        if match and VALID_CHANNEL_ID.fullmatch(match.group(1)):
            return match.group(1)
    return None


def make_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; MundoCatolicoRSS/1.0)"})
    return session


def get_channel_id(channel: dict[str, Any], previous: dict[str, Any], session: requests.Session) -> str | None:
    for item in (channel.get("channel_id"), previous.get("channel_id")):
        if isinstance(item, str) and VALID_CHANNEL_ID.fullmatch(item):
            return item

    # Resuelve @handle a UC... en la primera ejecución. El ID se guarda para las siguientes.
    try:
        response = session.get(channel["channel_url"].rstrip("/") + "/videos", timeout=(8, 20))
        response.raise_for_status()
        channel_id = extract_channel_id(response.text)
        if channel_id:
            return channel_id
    except requests.RequestException as exc:
        LOG.warning("No se pudo resolver el handle de %s mediante HTTP: %s", channel["key"], exc)
    return None


def rss_candidates(channel_id: str, session: requests.Session, limit: int) -> list[dict[str, str]]:
    playlist_id = "UULF" + channel_id[2:]
    endpoints = [
        ("videos normales", "playlist_id", playlist_id),
        ("canal general", "channel_id", channel_id),
    ]
    for label, param, value in endpoints:
        url = "https://www.youtube.com/feeds/videos.xml?" + urlencode({param: value})
        try:
            response = session.get(url, timeout=(8, 20))
            response.raise_for_status()
            entries = parse_feed(response.text)
            if entries:
                LOG.info("Feed %s: %s videos encontrados", label, len(entries))
                return entries[:limit]
            LOG.warning("Feed %s sin entradas; se intenta el siguiente", label)
        except (requests.RequestException, ET.ParseError) as exc:
            LOG.warning("Feed %s falló: %s", label, exc)
    return []


def ydl_options(*, flat: bool = False, limit: int = 15) -> dict[str, Any]:
    return {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "ignoreerrors": True,
        "noplaylist": not flat,
        "extract_flat": "in_playlist" if flat else False,
        "playlistend": limit if flat else None,
        "socket_timeout": 20,
        "retries": 1,
        "extractor_retries": 1,
    }


def fallback_channel_videos(channel: dict[str, Any], limit: int) -> tuple[list[dict[str, str]], str | None]:
    """La pestaña /videos es el respaldo si RSS no funciona o no tiene videos válidos."""
    url = channel["channel_url"].rstrip("/") + "/videos"
    try:
        with yt_dlp.YoutubeDL(ydl_options(flat=True, limit=limit)) as ydl:
            info = ydl.extract_info(url, download=False)
        if not isinstance(info, dict):
            return [], None
        channel_id = info.get("channel_id") or info.get("id")
        if not isinstance(channel_id, str) or not VALID_CHANNEL_ID.fullmatch(channel_id):
            channel_id = None
        candidates = []
        for item in (info.get("entries") or [])[:limit]:
            if not isinstance(item, dict):
                continue
            video_id = item.get("id")
            if isinstance(video_id, str) and VALID_VIDEO_ID.fullmatch(video_id):
                candidates.append({
                    "video_id": video_id,
                    "title": item.get("title") or "",
                    "published_at": utc_string(item.get("timestamp"), item.get("upload_date")),
                })
        return candidates, channel_id
    except Exception as exc:
        LOG.warning("Respaldo /videos de %s falló: %s", channel["key"], exc)
        return [], None


def is_eligible_metadata(info: dict[str, Any], min_seconds: int) -> bool:
    """Shorts <= 180 s: filtrado aproximado por duración, no API oficial de Shorts."""
    if not isinstance(info, dict):
        return False
    duration = info.get("duration")
    if not isinstance(duration, (int, float)) or duration < min_seconds:
        return False  # nunca aceptar contenido con duración desconocida
    live_status = str(info.get("live_status") or "").lower()
    if live_status in {"is_live", "is_upcoming", "post_live"}:
        return False
    if info.get("is_live") is True or info.get("is_upcoming") is True:
        return False
    if str(info.get("availability") or "").lower() in {"private", "subscriber_only", "premium_only"}:
        return False
    if info.get("playable_in_embed") is False:
        return False
    return True


def validate_video(candidate: dict[str, str], min_seconds: int) -> dict[str, Any] | None:
    video_id = candidate.get("video_id")
    if not isinstance(video_id, str) or not VALID_VIDEO_ID.fullmatch(video_id):
        return None
    try:
        with yt_dlp.YoutubeDL(ydl_options()) as ydl:
            info = ydl.extract_info(f"https://www.youtube.com/watch?v={video_id}", download=False)
    except Exception as exc:
        LOG.warning("Metadatos de %s inaccesibles: %s", video_id, exc)
        return None
    if not is_eligible_metadata(info, min_seconds):
        return None

    published = candidate.get("published_at") or utc_string(info.get("timestamp"), info.get("upload_date"))
    if published and not published.endswith("Z") and "+" not in published:
        # RSS suele incluir +00:00; solo normalizamos casos sin zona.
        published += "Z"
    return {
        "video_id": video_id,
        "title": str(info.get("title") or candidate.get("title") or "Video del canal"),
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "published_at": published,
        "duration_seconds": int(info["duration"]),
    }


def update_one(channel: dict[str, Any], existing: dict[str, Any], session: requests.Session,
               min_seconds: int, limit: int) -> dict[str, Any]:
    key = channel["key"]
    previous = existing.get(key) if isinstance(existing.get(key), dict) else {}
    result = dict(previous)
    channel_id = get_channel_id(channel, previous, session)
    candidates: list[dict[str, str]] = []
    if channel_id:
        candidates = rss_candidates(channel_id, session, limit)
    else:
        LOG.warning("%s: sin ID de canal. Intentando respaldo /videos.", key)

    def select_new(candidates_list: list[dict[str, str]]) -> dict[str, Any] | None:
        for candidate in candidates_list:
            # No hace falta volver a comprobar el video actual si ya pasó la validación.
            if candidate["video_id"] == previous.get("video_id"):
                return None
            selected = validate_video(candidate, min_seconds)
            if selected:
                old_date, new_date = previous.get("published_at", ""), selected.get("published_at", "")
                # Evitar volver a un video anterior por desorden del feed o datos incompletos.
                if old_date and new_date and new_date < old_date:
                    LOG.info("%s: candidato anterior al actual; sin cambios", key)
                    return None
                if old_date and not new_date:
                    LOG.warning("%s: sin fecha de publicación; se conserva el actual", key)
                    return None
                return selected
        return None

    selected = select_new(candidates)
    # Si el feed no permitió encontrar uno válido, intentar pestaña pública de videos normales.
    if not selected and not any(c["video_id"] == previous.get("video_id") for c in candidates):
        fallback, discovered_id = fallback_channel_videos(channel, limit)
        if not channel_id:
            channel_id = discovered_id
        selected = select_new(fallback)

    if channel_id:
        result["channel_id"] = channel_id
    if selected:
        result.update(selected)
        LOG.info("ACTUALIZADO %s → %s (%s s)", key, selected["video_id"], selected["duration_seconds"])
    elif result.get("video_id"):
        LOG.info("SIN CAMBIO %s → %s", key, result["video_id"])
    else:
        LOG.warning("PENDIENTE %s: aún no hay un video validado; se mantiene el iframe HTML existente", key)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Actualiza data/videos.json desde YouTube")
    parser.add_argument("--dry-run", action="store_true", help="Comprueba sin guardar cambios")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = load_json(CONFIG_PATH)
    state = load_json(OUTPUT_PATH) if OUTPUT_PATH.exists() else {"schema_version": 1, "channels": {}}
    state.setdefault("channels", {})
    old_json = json.dumps(state, ensure_ascii=False, sort_keys=True)
    existing = state["channels"]
    session = make_session()
    min_seconds = int(settings.get("min_duration_seconds", 181))
    limit = max(1, min(30, int(settings.get("max_candidates_per_channel", 15))))

    for channel in settings["channels"]:
        LOG.info("===== %s =====", channel["name"])
        try:
            record = update_one(channel, existing, session, min_seconds, limit)
            if record:  # sin datos no se agrega un bloque vacío
                existing[channel["key"]] = record
        except Exception as exc:
            LOG.exception("Error procesando %s, se conserva el dato previo: %s", channel["key"], exc)

    new_json = json.dumps(state, ensure_ascii=False, sort_keys=True)
    if old_json != new_json:
        if args.dry_run:
            LOG.info("SIMULACIÓN: hay cambios que podrían guardarse")
        else:
            OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
            OUTPUT_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            LOG.info("Guardado %s", OUTPUT_PATH.relative_to(ROOT))
    else:
        LOG.info("No hay actualizaciones. GitHub no creará un commit.")

    valid = sum(bool(x.get("video_id")) for x in existing.values() if isinstance(x, dict))
    LOG.info("Videos validados disponibles: %s de %s", valid, len(settings["channels"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
