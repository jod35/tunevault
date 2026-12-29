"""Resolve browser-playable audio, transcoding unsupported formats on demand.

Browser-compatible sources are returned untouched. Everything else is converted
with ffmpeg to a stereo AAC/M4A file and cached on disk. The cached file is a
normal M4A, so the existing Range-aware file response keeps seeking support.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import threading
import uuid
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

from src.core.config import settings
from src.lib.audio_formats import (
    TRANSCODED_MEDIA_TYPE,
    direct_media_type,
    fallback_media_type,
    ffmpeg_available,
)

logger = logging.getLogger(__name__)

_TRANSCODE_VERSION = "1"
# Finished derivatives are ``<track-id>-<hex-fingerprint>.m4a``. Restricting
# cleanup to this shape keeps dot-prefixed temporary files and any other files
# in the cache directory safe.
_CACHE_FILENAME_RE = re.compile(
    r"^(?P<track_id>[0-9A-Za-z][0-9A-Za-z-]*)-"
    r"(?P<fingerprint>[0-9a-fA-F]+)\.m4a$"
)


class PlaybackError(Exception):
    """Base class for playback preparation errors."""


class PlaybackUnavailableError(PlaybackError):
    """Playback needs transcoding, but transcoding is not configured/available."""


class TranscodeError(PlaybackError):
    """ffmpeg could not produce a playable derivative."""


@dataclass(frozen=True)
class PlaybackFile:
    path: Path
    media_type: str
    transcoded: bool = False


_locks_guard = threading.Lock()
_track_locks: dict[str, threading.Lock] = {}
_semaphore_guard = threading.Lock()
_semaphore: threading.BoundedSemaphore | None = None
_semaphore_limit: int | None = None


def _lock_for(track_id: str) -> threading.Lock:
    with _locks_guard:
        return _track_locks.setdefault(track_id, threading.Lock())


def _transcode_slots() -> threading.BoundedSemaphore:
    global _semaphore, _semaphore_limit
    limit = max(1, int(settings.TRANSCODE_MAX_CONCURRENCY))
    with _semaphore_guard:
        if _semaphore is None or _semaphore_limit != limit:
            _semaphore = threading.BoundedSemaphore(limit)
            _semaphore_limit = limit
        return _semaphore


def _cache_dir() -> Path:
    directory = Path(settings.TRANSCODE_CACHE_DIR)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def _fingerprint(source: Path) -> str:
    stat = source.stat()
    profile = (
        f"v{_TRANSCODE_VERSION}|{settings.TRANSCODE_BITRATE}|"
        f"{stat.st_mtime_ns}|{stat.st_size}|{source}"
    )
    return hashlib.sha256(profile.encode("utf-8")).hexdigest()[:16]


def _cache_target(track_id: str, source: Path) -> Path:
    return _cache_dir() / f"{track_id}-{_fingerprint(source)}.m4a"


def _cache_track_id(path: Path) -> str | None:
    match = _CACHE_FILENAME_RE.fullmatch(path.name)
    return match.group("track_id").lower() if match else None


def _remove_old_versions(track_id: str, keep: Path) -> None:
    track_key = track_id.lower()
    prefix = f"{track_key}-"
    try:
        for candidate in keep.parent.glob(f"{prefix}*.m4a"):
            if candidate != keep and _cache_track_id(candidate) == track_key:
                candidate.unlink(missing_ok=True)
    except OSError:
        logger.debug(
            "Could not remove stale transcodes for %s", track_id, exc_info=True
        )


def remove_cached_transcodes(track_id: str) -> None:
    """Delete every cached derivative belonging to a track."""
    directory = Path(settings.TRANSCODE_CACHE_DIR)
    if not directory.is_dir():
        return
    track_key = str(track_id).lower()
    try:
        for candidate in directory.glob(f"{track_key}-*.m4a"):
            if _cache_track_id(candidate) == track_key:
                candidate.unlink(missing_ok=True)
    except OSError:
        logger.warning(
            "Could not remove cached transcodes for %s", track_id, exc_info=True
        )


def prune_cached_transcodes(valid_track_ids: set[str]) -> None:
    """Remove derivatives for tracks no longer present in the library."""
    directory = Path(settings.TRANSCODE_CACHE_DIR)
    if not directory.is_dir():
        return
    valid = {str(track_id).lower() for track_id in valid_track_ids}
    try:
        for candidate in directory.glob("*.m4a"):
            track_id = _cache_track_id(candidate)
            if track_id is not None and track_id not in valid:
                candidate.unlink(missing_ok=True)
    except OSError:
        logger.warning("Could not prune cached transcodes", exc_info=True)


def resolve_playback(track_id: object, source_path: Path) -> PlaybackFile:
    """Return a directly playable source or a cached M4A derivative."""
    source = Path(source_path)
    media_type = direct_media_type(source)
    if media_type is not None:
        return PlaybackFile(path=source, media_type=media_type)

    if not ffmpeg_available():
        # Keep the historical direct-play behavior for Ogg/Opus when FFmpeg is
        # not available; browsers that support them can still play the file.
        fallback = fallback_media_type(source)
        if fallback is not None:
            return PlaybackFile(path=source, media_type=fallback)
        raise PlaybackUnavailableError(
            "This audio format needs transcoding, but ffmpeg is not installed."
        )

    track_key = str(track_id)
    try:
        target = _cache_target(track_key, source)
    except OSError as exc:
        logger.warning("Transcode cache directory is unavailable", exc_info=True)
        raise PlaybackUnavailableError(
            "The transcode cache directory is not writable."
        ) from exc
    lock = _lock_for(track_key)
    with lock:
        try:
            needs_transcode = not target.is_file() or target.stat().st_size == 0
        except OSError:
            needs_transcode = True
        if needs_transcode:
            _transcode(source, target)
            _remove_old_versions(track_key, target)
            _enforce_cache_limit(keep=target)
    return PlaybackFile(path=target, media_type=TRANSCODED_MEDIA_TYPE, transcoded=True)


def _transcode(source: Path, target: Path) -> None:
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise PlaybackUnavailableError(
            "This audio format needs transcoding, but ffmpeg is not installed."
        )

    # Use a non-.m4a extension so cache cleanup/eviction never treats an
    # in-progress partial file as a finished derivative.
    temp = target.with_name(f".{target.name}.{uuid.uuid4().hex}.part")
    command = [
        executable,
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-map",
        "0:a:0",
        "-vn",
        "-sn",
        "-dn",
        "-map_metadata",
        "-1",
        "-c:a",
        "aac",
        "-b:a",
        str(settings.TRANSCODE_BITRATE),
        "-ac",
        "2",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        "-f",
        "ipod",
        str(temp),
    ]
    slots = _transcode_slots()
    guard = slots if settings.TRANSCODE_MAX_CONCURRENCY > 0 else nullcontext()
    try:
        with guard:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=max(1, int(settings.TRANSCODE_TIMEOUT_SECONDS)),
                check=False,
            )
        if completed.returncode != 0:
            detail = (completed.stderr or "unknown ffmpeg error").strip()
            logger.warning("ffmpeg failed for %s: %s", source, detail[-2000:])
            raise TranscodeError("This audio file could not be prepared for playback.")
        if not temp.is_file() or temp.stat().st_size == 0:
            raise TranscodeError("This audio file could not be prepared for playback.")
        os.replace(temp, target)
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("ffmpeg failed for %s", source, exc_info=True)
        raise TranscodeError(
            "This audio file could not be prepared for playback."
        ) from exc
    finally:
        temp.unlink(missing_ok=True)


def _enforce_cache_limit(*, keep: Path) -> None:
    limit = int(settings.TRANSCODE_CACHE_MAX_BYTES)
    if limit <= 0 or not keep.parent.is_dir():
        return
    try:
        files = sorted(
            (
                path
                for path in keep.parent.glob("*.m4a")
                if _cache_track_id(path) is not None and path.is_file()
            ),
            key=lambda path: path.stat().st_mtime,
        )
    except OSError:
        return
    total = 0
    for path in files:
        try:
            total += path.stat().st_size
        except OSError:
            continue
    for candidate in files:
        if total <= limit or candidate == keep:
            continue
        try:
            size = candidate.stat().st_size
            candidate.unlink(missing_ok=True)
            total -= size
        except OSError:
            continue
