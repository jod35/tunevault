"""Fetch synced lyrics from LRCLIB and cache them locally.

LRCLIB (https://lrclib.net) is a free, community-maintained lyrics database.
It is only queried when a track's embedded lyrics are not already timed. Results
(including "not found" responses) are cached as JSON files so playback stays
offline-friendly and repeat opens do not hit the network.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from uuid import UUID

from src.core.config import settings
from src.lib.lyrics import Lyrics, _parse_lrc

logger = logging.getLogger(__name__)

LRCLIB_API_URL = "https://lrclib.net/api"
LRCLIB_TIMEOUT_SECONDS = 6.0
CACHE_TTL_SECONDS = 60 * 60 * 24 * 30
USER_AGENT = "TuneVault/0.1.0 (local music library)"


def _cache_path(track_id: str | UUID) -> Path:
    safe = str(track_id).replace("/", "_").replace("\\", "_")
    return Path(settings.LYRICS_CACHE_DIR) / f"{safe}.json"


def _read_cache(track_id: str | UUID) -> dict | None:
    try:
        data = json.loads(_cache_path(track_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    fetched_at = data.get("fetched_at")
    if not isinstance(fetched_at, (int, float)):
        return None
    if time.time() - fetched_at > CACHE_TTL_SECONDS:
        return None
    return data


def _write_cache(track_id: str | UUID, payload: dict) -> None:
    try:
        path = _cache_path(track_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload), encoding="utf-8")
    except OSError:
        logger.warning("Could not write lyrics cache for %s", track_id, exc_info=True)


def _request_json(path: str, params: dict) -> tuple[str, object | None]:
    """Return ``(status, payload)`` where status is ok/not_found/error."""
    query = urllib.parse.urlencode(
        {key: value for key, value in params.items() if value not in (None, "")}
    )
    url = f"{LRCLIB_API_URL}{path}?{query}"
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(
            request, timeout=LRCLIB_TIMEOUT_SECONDS
        ) as response:
            payload = json.loads(response.read().decode("utf-8"))
            return "ok", payload
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return "not_found", None
        logger.warning("LRCLIB request failed with HTTP %s", exc.code)
        return "error", None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        logger.warning("LRCLIB request failed", exc_info=True)
        return "error", None


def _lyrics_from_raw(
    synced_raw: object, plain_raw: object
) -> Lyrics:
    synced_text = str(synced_raw or "").replace("\r\n", "\n").strip()
    if synced_text:
        lines = _parse_lrc(synced_text)
        if lines:
            return Lyrics(
                text="\n".join(line.text for line in lines),
                synced=True,
                lines=lines,
            )
    plain_text = str(plain_raw or "").replace("\r\n", "\n").strip()
    if not plain_text and synced_text:
        plain_text = synced_text
    if plain_text:
        return Lyrics(text=plain_text, synced=False)
    return Lyrics(text=None, synced=False)


def _select_search_result(results: list, duration: float | None) -> dict | None:
    candidates = [
        item
        for item in results
        if isinstance(item, dict) and str(item.get("syncedLyrics") or "").strip()
    ]
    if not candidates:
        return None
    if duration is not None:
        def _distance(item: dict) -> float:
            try:
                return abs(float(item.get("duration")) - duration)
            except (TypeError, ValueError):
                return float("inf")

        candidates.sort(key=_distance)
    return candidates[0]


def _normalize_artists(artist: str | Sequence[str]) -> list[str]:
    raw = [artist] if isinstance(artist, str) else list(artist)
    cleaned: list[str] = []
    for value in raw:
        if not isinstance(value, str):
            continue
        name = value.strip()
        if name and name not in cleaned:
            cleaned.append(name)
    return cleaned


def _lookup(
    title: str,
    artist: str,
    album: str | None,
    duration: float | None,
) -> tuple[str, object, object]:
    get_params: dict[str, object] = {
        "track_name": title,
        "artist_name": artist,
    }
    if album:
        get_params["album_name"] = album
    if duration is not None:
        get_params["duration"] = round(duration)

    status, payload = _request_json("/get", get_params)
    if status == "ok" and isinstance(payload, dict):
        return "ok", payload.get("syncedLyrics"), payload.get("plainLyrics")
    if status == "error":
        return "error", None, None

    search_params: dict[str, object] = {
        "track_name": title,
        "artist_name": artist,
    }
    if album:
        search_params["album_name"] = album
    status, payload = _request_json("/search", search_params)
    if status == "error":
        return "error", None, None
    if status == "ok" and isinstance(payload, list):
        match = _select_search_result(payload, duration)
        if match is not None:
            return "ok", match.get("syncedLyrics"), match.get("plainLyrics")
    return "not_found", None, None


def fetch_synced_lyrics(
    track_id: str | UUID,
    *,
    title: str,
    artist: str | Sequence[str],
    album: str | None = None,
    duration: float | None = None,
) -> Lyrics | None:
    """Return timed lyrics for a track from LRCLIB, or ``None``.

    ``artist`` may be a single name or a list of candidate names (for example
    a joined group name followed by individual credits); candidates are tried
    until synced lyrics are found. Successful and "not found" responses are
    cached per track; transient network errors are not cached so the lookup can
    be retried later.
    """
    if not settings.FETCH_SYNCED_LYRICS:
        return None
    artists = _normalize_artists(artist)
    if not title or not artists:
        return None

    cached = _read_cache(track_id)
    if cached is not None and (
        cached.get("title") == title
        and (
            cached.get("artists") == artists
            or (len(artists) == 1 and cached.get("artist") == artists[0])
        )
        and cached.get("album") == (album or "")
    ):
        lyrics = _lyrics_from_raw(
            cached.get("syncedLyrics"), cached.get("plainLyrics")
        )
        return lyrics if lyrics.text else None

    best: tuple[object, object, Lyrics] | None = None
    saw_error = False
    for artist_name in artists:
        status, synced_raw, plain_raw = _lookup(
            title, artist_name, album, duration
        )
        if status == "error":
            saw_error = True
            continue
        if status != "ok":
            continue
        lyrics = _lyrics_from_raw(synced_raw, plain_raw)
        if not lyrics.text:
            continue
        if lyrics.synced:
            best = (synced_raw, plain_raw, lyrics)
            break
        if best is None:
            best = (synced_raw, plain_raw, lyrics)

    if best is None:
        if saw_error:
            return None
        _write_cache(
            track_id,
            {
                "title": title,
                "artists": artists,
                "album": album or "",
                "syncedLyrics": None,
                "plainLyrics": None,
                "fetched_at": time.time(),
            },
        )
        return None

    synced_raw, plain_raw, lyrics = best
    _write_cache(
        track_id,
        {
            "title": title,
            "artists": artists,
            "album": album or "",
            "syncedLyrics": synced_raw if isinstance(synced_raw, str) else None,
            "plainLyrics": plain_raw if isinstance(plain_raw, str) else None,
            "fetched_at": time.time(),
        },
    )
    return lyrics
