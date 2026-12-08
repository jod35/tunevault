import json
import logging
import os

from mutagen import File

from src.config import settings

logger = logging.getLogger(__name__)

AUDIO_EXTENSIONS = (".mp3", ".flac", ".ogg")


def _first_tag(value) -> str | None:
    """Return the first non-empty string from a mutagen easy tag value."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        return text or None
    for item in value:
        text = str(item).strip()
        if text:
            return text
    return None


def extract_metadata_from_file(filepath: str) -> dict | None:
    metadata = File(filepath, easy=True)
    if metadata is None:
        return None

    return {
        "artist": _first_tag(metadata.get("artist")),
        "albumartist": _first_tag(metadata.get("albumartist")),
        "album": _first_tag(metadata.get("album")),
        "genre": _first_tag(metadata.get("genre")),
        "title": _first_tag(metadata.get("title")),
        "tracknumber": _first_tag(metadata.get("tracknumber")),
        "publisher": _first_tag(metadata.get("organization")),
        "copyright": _first_tag(metadata.get("copyright")),
        "release_date": _first_tag(metadata.get("date")),
        "filepath": filepath,
    }


def iter_scanned_tracks(directory: str):
    """
    Incrementally scan a directory and yield one track-metadata dict at a time.

    This is the streaming counterpart of :func:`recursively_scan_dir`: it avoids
    loading the whole music library into memory and lets the importer consume
    tracks one-by-one. Unreadable files are skipped so one bad file cannot abort
    the whole scan.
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


def recursively_scan_dir(dir: str) -> list:
    """Recursively scan a folder and extract metadata from audio files."""
    return list(iter_scanned_tracks(dir))


def load_metadata_into_file(track_metadata: list, output_path: str) -> bool:
    all_meta = {
        "music_folder": settings.MUSIC_DIR,
        "tracks": track_metadata,
        "total_tracks": len(track_metadata),
    }

    try:
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(all_meta, f, indent=4)
    except (TypeError, OSError, ValueError) as e:
        logger.error("Failed to write metadata file %s: %s", output_path, e)
        return False
    return True
