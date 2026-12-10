"""Extract embedded lyrics from audio files.

Lyrics are read on demand from the audio file itself — there is no dedicated
database column or importer step. Supported sources:

- ID3 (MP3): ``USLT`` (unsynced) frames; ``SYLT`` (synced) frames are also
  accepted and returned as plain text when no ``USLT`` frame exists.
- FLAC / Ogg Vorbis: ``lyrics``, ``unsyncedlyrics`` and ``syncedlyrics`` tags.

Timing data (e.g. LRC timestamps) is intentionally discarded: callers receive
a plain-text ``str`` and a ``synced`` flag describing the original source.
"""

from __future__ import annotations

from pathlib import Path

from mutagen import File

# Vorbis comments that may hold lyrics, in preferred order.
_VORBIS_LYRIC_KEYS = ("lyrics", "unsyncedlyrics", "syncedlyrics")


def _clean_text(text: str) -> str | None:
    """Normalize whitespace and return text if it has anything usable."""
    if not text:
        return None
    # Vorbis values are often CRLF-terminated; normalize to LF.
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    # Strip NUL padding and leading/trailing whitespace.
    normalized = normalized.replace("\x00", "").strip()
    return normalized or None


def _extract_id3(tags) -> tuple[str | None, bool]:
    """Return ``(text, synced)`` for an ID3 tag set."""
    unsynced: list[str] = []
    synced: list[str] = []
    for value in tags.values():
        kind = type(value).__name__
        if kind == "USLT":
            text = _clean_text(str(getattr(value, "text", "")))
            if text:
                unsynced.append(text)
        elif kind == "SYLT":
            # SYLT.text is a list of (text, time) tuples, or a plain string for
            # some encodings; flatten either form into lines.
            raw = getattr(value, "text", None)
            if isinstance(raw, list):
                lines = []
                for item in raw:
                    if isinstance(item, tuple):
                        lines.append(str(item[0]))
                    else:
                        lines.append(str(item))
                text = _clean_text("\n".join(lines))
            else:
                text = _clean_text(str(raw))
            if text:
                synced.append(text)

    if unsynced:
        return unsynced[0], False
    if synced:
        return synced[0], True
    return None, False


def _extract_vorbis(tags) -> tuple[str | None, bool]:
    """Return ``(text, synced)`` for Vorbis comments."""
    for key in _VORBIS_LYRIC_KEYS:
        if key not in tags:
            continue
        values = tags[key]
        if isinstance(values, str):
            values = [values]
        for value in values:
            text = _clean_text(str(value))
            if text:
                return text, key == "syncedlyrics"
    return None, False


def extract_lyrics(file_path: str | Path) -> tuple[str | None, bool]:
    """Extract embedded lyrics from ``file_path``.

    Returns ``(text, synced)`` where ``text`` is the plain-text lyrics (or
    ``None`` when the file has no usable lyrics) and ``synced`` indicates
    whether the source frame/tag carried timing information.
    """
    audio = File(str(file_path))
    if audio is None:
        return None, False

    tags = getattr(audio, "tags", None)
    if tags is None:
        return None, False

    if tags.__class__.__module__.startswith("mutagen.id3"):
        return _extract_id3(tags)
    return _extract_vorbis(tags)
