#!/usr/bin/env python3
"""Mundo Católico: últimos videos normales de 12 canales por YouTube Data API v3.

No descarga videos, no modifica HTML/CSS y jamás escribe credenciales en JSON.
Si una consulta falla, preserva el video previamente validado.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
SETTINGS_FILE = ROOT / "config/canales.json"
DATA_FILE = ROOT / "data/videos.json"
API_BASE = "https://www.googleapis.com/youtube/v3"
CHANNEL_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
VIDEO_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
ISO_DURATION_RE = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")
LOG = logging.getLogger("mundo-catolico")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def api_get(session: requests.Session, endpoint: str, key: str, **params: Any) -> dict[str, Any]:
    params["key"] = key
    try:
        resp = session.get(f"{API_BASE}/{endpoint}", params=params, timeout=(10, 30))
        resp.raise_for_status()
        result = resp.json()
        if not isinstance(result, dict):
            raise ValueError("Respuesta JSON no válida")
        return result
    except requests.HTTPError as exc:
        status = getattr(exc.response, "status_code", "?")
        message = ""
        try:
            details = exc.response.json().get("error", {})
            message = str(details.get("message", ""))[:250]
        except (ValueError, AttributeError, TypeError):
            pass
        raise RuntimeError(f"YouTube API {endpoint}: HTTP {status}. {message}") from exc


def duration_seconds(value: str | None) -> int:
    match = ISO_DURATION_RE.fullmatch(value or "")
    if not match:
        return 0
    days, hours, minutes, seconds = (int(s or 0) for s in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def valid_video(video: dict[str, Any], *, channel_id: str, min_seconds: int) -> bool:
    snippet = video.get("snippet") or {}
    status = video.get("status") or {}
    stream = video.get("liveStreamingDetails") or {}
    details = video.get("contentDetails") or {}
    if snippet.get("channelId") != channel_id:
        return False
    if duration_seconds(details.get("duration")) < min_seconds:
        return False
    if snippet.get("liveBroadcastContent") in ("live", "upcoming"):
        return False
    # Descarta directos iniciados sin terminar. Grabaciones finalizadas se permiten.
    if stream.get("actualStartTime") and not stream.get("actualEndTime"):
        return False
    if status.get("privacyStatus") not in (None, "public"):
        return False
    if status.get("embeddable") is False:
        return False
    if status.get("uploadStatus") not in (None, "processed"):
        return False
    return True


def ids_in_chunks(values: list[str], size: int = 50) -> list[list[str]]:
    return [values[i:i + size] for i in range(0, len(values), size)]


def latest_for_channel(session: requests.Session, key: str, api_key: str,
                       channel_id: str, uploads_id: str, min_seconds: int,
                       max_candidates: int) -> dict[str, Any] | None:
    # Se obtiene la lista de subidas con playlistItems.list (barato).
    response = api_get(session, "playlistItems", api_key,
                       part="contentDetails,snippet", playlistId=uploads_id,
                       maxResults=min(50, max_candidates))
    candidates = []
    for item in response.get("items") or []:
        video_id = (item.get("contentDetails") or {}).get("videoId")
        if isinstance(video_id, str) and VIDEO_RE.fullmatch(video_id):
            candidates.append({
                "video_id": video_id,
                "published_at": ((item.get("snippet") or {}).get("publishedAt") or ""),
            })
    if not candidates:
        LOG.warning("PENDIENTE %s: playlist de subidas sin videos", key)
        return None

    # videos.list devuelve duración, estado de emisión y permiso de inserción.
    by_id: dict[str, dict[str, Any]] = {}
    for batch in ids_in_chunks([item["video_id"] for item in candidates]):
        data = api_get(session, "videos", api_key,
                       part="snippet,contentDetails,status,liveStreamingDetails",
                       id=",".join(batch), maxResults=50)
        for item in data.get("items") or []:
            if isinstance(item.get("id"), str):
                by_id[item["id"]] = item

    # La playlist suele llegar en orden inverso, pero usamos fechas originales
    # para evitar elegir un elemento atrasado por reordenamiento de YouTube.
    options: list[dict[str, Any]] = []
    for candidate in candidates:
        item = by_id.get(candidate["video_id"])
        if not item or not valid_video(item, channel_id=channel_id, min_seconds=min_seconds):
            continue
        snippet = item["snippet"]
        published = snippet.get("publishedAt") or candidate["published_at"]
        options.append({
            "video_id": candidate["video_id"],
            "title": snippet.get("title") or "Video del canal",
            "url": f'https://www.youtube.com/watch?v={candidate["video_id"]}',
            "published_at": published,
            "duration_seconds": duration_seconds((item.get("contentDetails") or {}).get("duration")),
        })
    if not options:
        LOG.warning("PENDIENTE %s: no hay videos normales válidos entre %s publicaciones", key, len(candidates))
        return None
    options.sort(key=lambda item: item["published_at"], reverse=True)
    return options[0]


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    api_key = os.getenv("YOUTUBE_API_KEY", "").strip()
    if not api_key:
        LOG.error("Falta YOUTUBE_API_KEY. Agrégala en GitHub > Settings > Secrets and variables > Actions. No se actualizó ningún video.")
        return 2
    config = load_json(SETTINGS_FILE)
    state = load_json(DATA_FILE) if DATA_FILE.exists() else {"schema_version": 1, "channels": {}}
    state.setdefault("schema_version", 1)
    state.setdefault("channels", {})
    channels_state = state["channels"]
    old_text = json.dumps(state, ensure_ascii=False, sort_keys=True)
    channels = config["channels"]
    min_seconds = max(181, int(config.get("min_duration_seconds", 181)))
    max_candidates = 50  # examinar hasta 50 subidas: algunos canales publican muchos Shorts entre videos normales
    session = requests.Session()

    ids: list[str] = []
    for channel in channels:
        previous = channels_state.get(channel["key"], {})
        channel_id = channel.get("channel_id") or previous.get("channel_id")
        if isinstance(channel_id, str) and CHANNEL_RE.fullmatch(channel_id):
            ids.append(channel_id)
    ids = list(dict.fromkeys(ids))
    if not ids:
        LOG.error("No hay IDs UC... válidos en data/videos.json o config/canales.json.")
        return 2

    # Una petición para obtener las 12 playlists de subidas.
    try:
        data = api_get(session, "channels", api_key, part="contentDetails", id=",".join(ids), maxResults=50)
    except Exception as exc:
        LOG.error("No se pudo consultar la YouTube Data API: %s", exc)
        return 2
    uploads = {
        item["id"]: (item.get("contentDetails") or {}).get("relatedPlaylists", {}).get("uploads")
        for item in data.get("items") or []
        if isinstance(item.get("id"), str)
    }

    failures = 0
    for channel in channels:
        key = channel["key"]
        previous = channels_state.get(key, {})
        channel_id = channel.get("channel_id") or previous.get("channel_id")
        if not isinstance(channel_id, str) or not CHANNEL_RE.fullmatch(channel_id):
            LOG.warning("PENDIENTE %s: falta channel_id UC...", key)
            failures += 1
            continue
        uploads_id = uploads.get(channel_id)
        if not uploads_id:
            LOG.warning("PENDIENTE %s: la API no devolvió playlist para el ID de canal %s", key, channel_id)
            failures += 1
            continue
        try:
            selected = latest_for_channel(session, key, api_key, channel_id, uploads_id,
                                          min_seconds, max_candidates)
        except Exception as exc:
            LOG.error("ERROR %s: %s", key, exc)
            failures += 1
            continue
        if not selected:
            continue
        prior_time = previous.get("published_at") or ""
        if prior_time and selected["published_at"] and selected["published_at"] < prior_time:
            LOG.info("SIN CAMBIO %s: el candidato encontrado es más antiguo", key)
            continue
        if previous.get("video_id") == selected["video_id"]:
            LOG.info("SIN CAMBIO %s: %s", key, selected["video_id"])
            continue
        channels_state[key] = {**previous, "channel_id": channel_id, **selected}
        LOG.info("ACTUALIZADO %s → %s (%ss)", key, selected["video_id"], selected["duration_seconds"])

    # No escribir timestamps cambiantes: solo hacer commit si cambió un video.
    if json.dumps(state, ensure_ascii=False, sort_keys=True) != old_text:
        DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
        DATA_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        LOG.info("Guardado %s", DATA_FILE.relative_to(ROOT))
    else:
        LOG.info("Sin novedades: no se creó ningún cambio en JSON")

    valid_count = sum(bool((channels_state.get(c["key"]) or {}).get("video_id")) for c in channels)
    LOG.info("Videos validados disponibles: %s de %s", valid_count, len(channels))
    if failures:
        LOG.warning("Canales con fallos de consulta/identificación: %s", failures)
    # Si ninguno se validó y seguimos sin videos, el workflow debe mostrar fallo,
    # no un éxito engañoso como antes.
    if valid_count == 0:
        LOG.error("NINGÚN VIDEO VALIDADO. Verifica permisos/cuota API e IDs de canales.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
