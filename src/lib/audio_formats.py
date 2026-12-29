"""Audio format registry and lightweight probing.

The scanner, watcher, importer and streaming endpoint all use the same
extension list and playback rules. Mutagen remains the fast path for metadata;
``ffprobe`` fills the gaps for formats or tag families Mutagen cannot normalize.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# Audio-focused extensions. General video containers are intentionally omitted;
# audio-only Matroska/WebM files are accepted via their audio extensions.
AUDIO_EXTENSIONS = (
    ".aac",
    ".ac3",
    ".aif",
    ".aifc",
    ".aiff",
    ".amr",
    ".ape",
    ".au",
    ".awb",
    ".caf",
    ".dff",
    ".dsf",
    ".dts",
    ".flac",
    ".m4a",
    ".m4b",
    ".mka",
    ".mp2",
    ".mp3",
    ".mpc",
    ".ofr",
    ".ofs",
    ".oga",
    ".ogg",
    ".opus",
    ".ra",
    ".rf64",
    ".spx",
    ".tak",
    ".tta",
    ".voc",
    ".wav",
    ".weba",
    ".wma",
    ".wv",
    ".w64",
)

# Extensions that can be served directly when their codec is browser friendly.
# Other extensions (including Ogg/Opus) are transcoded for consistent support
# across Chromium, Firefox and Safari.
DIRECT_MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".m4b": "audio/mp4",
}
TRANSCODED_MEDIA_TYPE = "audio/mp4"

# Ogg/Opus used to be served directly. When FFmpeg is unavailable, keep that
# best-effort behavior instead of rejecting files that browsers may still play.
FALLBACK_DIRECT_MEDIA_TYPES = {
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
}


@dataclass(frozen=True)
class AudioProbe:
    """Relevant stream and tag information returned by ffprobe."""

    audio_codec: str | None = None
    format_names: frozenset[str] = frozenset()
    duration: float | None = None
    tags: dict[str, str] = field(default_factory=dict)
    has_audio: bool = False
    has_attached_picture: bool = False


_probe_cache: dict[tuple[str, int, int], AudioProbe | None] = {}
_probe_cache_lock = threading.Lock()
_MAX_PROBE_CACHE = 4096


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def clear_probe_cache() -> None:
    with _probe_cache_lock:
        _probe_cache.clear()


def _parse_float(value: object) -> float | None:
    try:
        return float(value)  # type: ignore[arg-type]
    except TypeError, ValueError:
        return None


def probe_audio(file_path: str | os.PathLike[str]) -> AudioProbe | None:
    """Return stream/tag information for an audio file, or None if unavailable.

    Results are cached by path, size and modification time so scanning and
    repeated playback decisions stay cheap. Missing ffprobe or unreadable files
    simply return None; callers keep their native/Mutagen fallbacks.
    """
    path = os.path.abspath(os.fspath(file_path))
    try:
        stat = os.stat(path)
    except OSError:
        return None
    key = (path, stat.st_mtime_ns, stat.st_size)
    with _probe_cache_lock:
        if key in _probe_cache:
            return _probe_cache[key]

    result = _run_ffprobe(path)
    with _probe_cache_lock:
        if len(_probe_cache) >= _MAX_PROBE_CACHE:
            _probe_cache.clear()
        _probe_cache[key] = result
    return result


def _run_ffprobe(path: str) -> AudioProbe | None:
    executable = shutil.which("ffprobe")
    if executable is None:
        return None
    try:
        completed = subprocess.run(
            [
                executable,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                path,
            ],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    except OSError, subprocess.TimeoutExpired:
        logger.debug("ffprobe failed for %s", path, exc_info=True)
        return None
    if completed.returncode != 0:
        logger.debug("ffprobe could not read %s: %s", path, completed.stderr.strip())
        return None
    try:
        payload = json.loads(completed.stdout or "{}")
    except TypeError, ValueError:
        return None

    streams = payload.get("streams") or []
    audio_codec = None
    has_attached_picture = False
    tags: dict[str, str] = {}
    for stream in streams:
        if stream.get("codec_type") == "audio":
            if audio_codec is None:
                audio_codec = stream.get("codec_name")
            # Some containers only expose metadata on the audio stream.
            for key, value in (stream.get("tags") or {}).items():
                if value is not None and str(value).strip():
                    tags.setdefault(str(key), str(value))
        if stream.get("codec_type") == "video":
            disposition = stream.get("disposition") or {}
            if disposition.get("attached_pic"):
                has_attached_picture = True

    fmt = payload.get("format") or {}
    for key, value in (fmt.get("tags") or {}).items():
        if value is not None and str(value).strip():
            # Container-level tags take precedence over stream-level copies.
            tags[str(key)] = str(value)
    format_names = frozenset(
        name.strip().lower()
        for name in str(fmt.get("format_name") or "").split(",")
        if name.strip()
    )
    return AudioProbe(
        audio_codec=audio_codec,
        format_names=format_names,
        duration=_parse_float(fmt.get("duration")),
        tags=tags,
        has_audio=audio_codec is not None,
        has_attached_picture=has_attached_picture,
    )


def tag_value(tags: dict[str, str], *names: str) -> str | None:
    """Look up the first non-empty tag using case-insensitive aliases."""
    lowered = {key.casefold(): value for key, value in tags.items()}
    for name in names:
        value = lowered.get(name.casefold())
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


def is_audio_file(file_path: str | os.PathLike[str]) -> bool:
    return Path(os.fspath(file_path)).suffix.lower() in AUDIO_EXTENSIONS


def direct_media_type(file_path: str | os.PathLike[str]) -> str | None:
    """Return a direct-play MIME type, or None when transcoding is required.

    MP3 and FLAC are safe by extension. WAV, M4A and M4B need a codec check so
    ADPCM WAV or ALAC-in-M4A is transcoded instead of being sent to a browser
    that cannot decode it. If ffprobe is missing or cannot inspect the file,
    those files fall back to direct playback as a best effort.
    """
    path = Path(os.fspath(file_path))
    suffix = path.suffix.lower()
    if suffix == ".mp3":
        return "audio/mpeg"
    if suffix == ".flac":
        return "audio/flac"
    if suffix not in {".wav", ".m4a", ".m4b"}:
        return None

    probe = probe_audio(path)
    if probe is not None:
        codec = (probe.audio_codec or "").lower()
        if suffix == ".wav":
            playable = codec.startswith("pcm_")
        else:
            playable = codec == "aac" and bool(
                probe.format_names & {"mp4", "m4a", "mov"} or not probe.format_names
            )
        return DIRECT_MEDIA_TYPES[suffix] if playable else None
    return DIRECT_MEDIA_TYPES[suffix]


def fallback_media_type(file_path: str | os.PathLike[str]) -> str | None:
    """MIME type for legacy direct playback when FFmpeg is unavailable."""
    suffix = Path(os.fspath(file_path)).suffix.lower()
    return FALLBACK_DIRECT_MEDIA_TYPES.get(suffix)
