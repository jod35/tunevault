import logging
import os

from mutagen import File

from src.lib.audio_formats import (
    AUDIO_EXTENSIONS,
    AudioProbe,
    probe_audio,
    tag_value,
)

logger = logging.getLogger(__name__)

__all__ = [
    "AUDIO_EXTENSIONS",
    "extract_metadata_from_file",
    "iter_scanned_tracks",
]


def _all_tags(value) -> list[str]:
    """Return every non-empty string from a mutagen easy tag value."""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    return [text for item in value if (text := str(item).strip())]


def _first_tag(value) -> str | None:
    """Return the first non-empty string from a mutagen easy tag value."""
    tags = _all_tags(value)
    return tags[0] if tags else None


def _metadata_from_probe(probe: AudioProbe, filepath: str) -> dict:
    tags = probe.tags
    genre = tag_value(tags, "genre")
    return {
        "artist": tag_value(tags, "artist", "author", "performer"),
        "albumartist": tag_value(
            tags, "album_artist", "albumartist", "album artist"
        ),
        "album": tag_value(tags, "album"),
        "genres": [genre] if genre else [],
        "title": tag_value(tags, "title"),
        "tracknumber": tag_value(tags, "track", "tracknumber"),
        "discnumber": tag_value(tags, "disc", "discnumber"),
        "release_date": tag_value(tags, "date", "year"),
        "duration": probe.duration,
        "file_size": os.path.getsize(filepath),
        "filepath": filepath,
    }


def _needs_tag_fallback(metadata, data: dict, filepath: str) -> bool:
    """Whether Mutagen's tag view may be missing fields available to ffprobe."""
    tags = getattr(metadata, "tags", None)
    suffix = os.path.splitext(filepath)[1].lower()
    if not tags:
        # WAV/AIFF metadata may live in RIFF/IFF chunks that Mutagen does not
        # expose as tags, while ffprobe still normalizes them.
        return suffix in {
            ".aif",
            ".aifc",
            ".aiff",
            ".caf",
            ".rf64",
            ".w64",
            ".wav",
        }
    if data.get("artist") and data.get("title") and data.get("album"):
        return False
    tag_module = type(tags).__module__
    if tag_module.startswith("mutagen.easy"):
        return False
    audio_module = type(metadata).__module__
    return audio_module not in {
        "mutagen.flac",
        "mutagen.oggvorbis",
        "mutagen.oggopus",
        "mutagen.oggflac",
        "mutagen.oggspeex",
    }


def _merge_probe_metadata(data: dict, fallback: dict) -> None:
    for key, value in fallback.items():
        if key in {"filepath", "file_size"}:
            continue
        if value and not data.get(key):
            data[key] = value


def extract_metadata_from_file(filepath: str) -> dict | None:
    try:
        metadata = File(filepath, easy=True)
    except Exception:
        # Formats unknown to Mutagen (or malformed tags) may still be readable
        # by ffprobe. If ffprobe cannot help, preserve the original failure so
        # the scanner logs and skips the file.
        probe = probe_audio(filepath)
        if probe is not None and probe.has_audio:
            return _metadata_from_probe(probe, filepath)
        raise

    if metadata is None:
        probe = probe_audio(filepath)
        if probe is not None and probe.has_audio:
            return _metadata_from_probe(probe, filepath)
        return None

    data = {
        "artist": _first_tag(metadata.get("artist")),
        "albumartist": _first_tag(metadata.get("albumartist")),
        "album": _first_tag(metadata.get("album")),
        "genres": _all_tags(metadata.get("genre")),
        "title": _first_tag(metadata.get("title")),
        "tracknumber": _first_tag(metadata.get("tracknumber")),
        "discnumber": _first_tag(metadata.get("discnumber")),
        "release_date": _first_tag(metadata.get("date")),
        "duration": getattr(getattr(metadata, "info", None), "length", None),
        "file_size": os.path.getsize(filepath),
        "filepath": filepath,
    }

    if _needs_tag_fallback(metadata, data, filepath):
        probe = probe_audio(filepath)
        if probe is not None:
            _merge_probe_metadata(data, _metadata_from_probe(probe, filepath))
            if data.get("duration") is None:
                data["duration"] = probe.duration
    return data


def iter_scanned_tracks(directory: str):
    """
    Incrementally scan a directory and yield one track-metadata dict at a time.

    This avoids loading the whole music library into memory and lets the
    importer consume tracks one-by-one. Unreadable files are skipped so one bad
    file cannot abort the whole scan.
    """
    for root, dirs, files in os.walk(directory):
        for f in files:
            filepath = os.path.join(root, f)
            if not filepath.lower().endswith(AUDIO_EXTENSIONS):
                continue
            try:
                metadata = extract_metadata_from_file(filepath)
            except Exception:
                logger.warning("Skipping unreadable audio file: %s", filepath, exc_info=True)
                continue
            if metadata is not None:
                yield metadata
