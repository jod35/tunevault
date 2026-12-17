import logging
import os

from mutagen import File

logger = logging.getLogger(__name__)

AUDIO_EXTENSIONS = (".mp3", ".flac", ".ogg")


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


def extract_metadata_from_file(filepath: str) -> dict | None:
    metadata = File(filepath, easy=True)
    if metadata is None:
        return None

    return {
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
