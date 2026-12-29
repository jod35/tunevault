"""Extract embedded lyrics from audio files.

Lyrics are read on demand from the audio file itself - there is no dedicated
database column or importer step. Supported sources:

- ID3 (MP3, WAV/AIFF with ID3): ``USLT`` (unsynced) and ``SYLT`` (synced).
- Vorbis comments (FLAC, Ogg Vorbis/Opus): ``lyrics``, ``unsyncedlyrics`` and
  ``syncedlyrics`` tags.
- MP4/M4A/M4B: the ``©lyr`` atom and Apple freeform lyrics tags.
- WMA/ASF, APEv2 and other text tag families using common lyrics fields.

Timed sources are parsed into ``LyricLine`` entries (seconds + text) so the UI
can highlight lyrics in sync with playback. LRC timestamps in any Vorbis lyric
tag are recognised, and a timed source is preferred over plain lyrics when
both exist.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from mutagen import File
from mutagen.id3 import ID3

# Text tag fields that may hold lyrics, in preferred order. Keys are compared
# case-insensitively after lowercasing, which also covers MP4's ``©lyr``,
# ASF's ``WM/Lyrics`` and APEv2's ``Lyrics`` fields.
_VORBIS_LYRIC_KEYS = (
    "lyrics",
    "unsyncedlyrics",
    "syncedlyrics",
    "©lyr",
    "wm/lyrics",
)

# LRC timestamp, e.g. [mm:ss], [mm:ss.xx] or [mm:ss.xxx]. Fractional digits are
# interpreted as hundredths (2 digits) or milliseconds (3 digits).
_LRC_TIMESTAMP = re.compile(r"\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]")
# LRC metadata tags such as [ar:Artist], [offset:500].
_LRC_META = re.compile(
    r"^\[(?:ar|ti|al|au|by|offset|length|re|ve|tool|encoding):[^\]]*\]$",
    re.IGNORECASE,
)
_LRC_OFFSET = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.IGNORECASE)


@dataclass(frozen=True)
class LyricLine:
    """A single lyric line with its start time in seconds."""

    time: float
    text: str


@dataclass(frozen=True)
class Lyrics:
    """Extracted lyrics: plain text plus optional timed lines."""

    text: str | None
    synced: bool = False
    lines: tuple[LyricLine, ...] = ()


def _clean_text(text: str) -> str | None:
    """Normalize whitespace and return text if it has anything usable."""
    if not text:
        return None
    # Vorbis values are often CRLF-terminated; normalize to LF.
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    # Strip NUL padding and leading/trailing whitespace.
    normalized = normalized.replace("\x00", "").strip()
    return normalized or None


def _decode_tag_text(value: object) -> str:
    """Convert a tag value to text, decoding MP4/APEv2 bytes as UTF-8."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).decode("utf-8", errors="replace")
    return str(value)


def _normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")


def _fraction_to_seconds(fraction: str | None) -> float:
    if not fraction:
        return 0.0
    if len(fraction) == 3:
        return int(fraction) / 1000.0
    if len(fraction) == 2:
        return int(fraction) / 100.0
    return int(fraction) / 10.0


def _parse_lrc(raw: str) -> tuple[LyricLine, ...]:
    """Parse LRC text into sorted timed lines; return empty when not timed."""
    text = _normalize_newlines(raw)
    offset_ms = 0
    offset_match = _LRC_OFFSET.search(text)
    if offset_match:
        try:
            offset_ms = int(offset_match.group(1))
        except ValueError:
            offset_ms = 0

    entries: list[tuple[float, int, str]] = []
    order = 0
    for raw_line in text.split("\n"):
        line = raw_line.strip()
        if not line:
            continue
        if _LRC_META.match(line):
            continue
        matches = list(_LRC_TIMESTAMP.finditer(line))
        if not matches:
            continue
        lyric = _LRC_TIMESTAMP.sub("", line).strip()
        if not lyric:
            continue
        for match in matches:
            minutes = int(match.group(1))
            seconds = int(match.group(2))
            time_seconds = minutes * 60 + seconds + _fraction_to_seconds(match.group(3))
            time_seconds += offset_ms / 1000.0
            if time_seconds < 0:
                time_seconds = 0.0
            entries.append((time_seconds, order, lyric))
            order += 1

    entries.sort(key=lambda item: (item[0], item[1]))
    return tuple(LyricLine(time=time, text=lyric) for time, _order, lyric in entries)


def _timed_lyrics(lines: tuple[LyricLine, ...] | list[LyricLine]) -> Lyrics:
    if not lines:
        return Lyrics(text=None, synced=False, lines=())
    ordered = tuple(sorted(lines, key=lambda line: line.time))
    text = "\n".join(line.text for line in ordered)
    return Lyrics(text=text, synced=True, lines=ordered)


def _parse_sylt(raw) -> Lyrics | None:
    """Parse an ID3 SYLT frame into timed lines."""
    if isinstance(raw, list):
        entries: list[LyricLine] = []
        for item in raw:
            if isinstance(item, tuple):
                text = str(item[0]) if len(item) > 0 else ""
                try:
                    time_ms = float(item[1]) if len(item) > 1 else 0.0
                except (TypeError, ValueError):
                    time_ms = 0.0
            else:
                text = str(item)
                time_ms = 0.0
            normalized = _normalize_newlines(text)
            for segment in normalized.split("\n"):
                segment = segment.strip()
                if segment:
                    entries.append(LyricLine(time=max(0.0, time_ms / 1000.0), text=segment))
        if entries:
            return _timed_lyrics(entries)
        if isinstance(raw, list) and len(raw) == 0:
            return None
        return None
    cleaned = _clean_text(str(raw))
    if cleaned:
        lines = _parse_lrc(cleaned)
        if lines:
            return Lyrics(
                text="\n".join(line.text for line in lines),
                synced=True,
                lines=lines,
            )
        return Lyrics(text=cleaned, synced=True, lines=())
    return None


def _extract_id3(tags) -> Lyrics:
    """Extract lyrics (preferring timed sources) from an ID3 tag set."""
    unsynced: list[str] = []
    synced_plain: list[str] = []
    synced_timed: list[Lyrics] = []
    for value in tags.values():
        kind = type(value).__name__
        if kind == "USLT":
            text = _clean_text(str(getattr(value, "text", "")))
            if text:
                lines = _parse_lrc(text)
                if lines:
                    synced_timed.append(
                        Lyrics(
                            text="\n".join(line.text for line in lines),
                            synced=True,
                            lines=lines,
                        )
                    )
                else:
                    unsynced.append(text)
        elif kind == "SYLT":
            raw = getattr(value, "text", None)
            parsed = _parse_sylt(raw)
            if parsed is None:
                continue
            if parsed.lines:
                synced_timed.append(parsed)
            elif parsed.text:
                synced_plain.append(parsed.text)

    if synced_timed:
        return synced_timed[0]
    if unsynced:
        return Lyrics(text=unsynced[0], synced=False)
    if synced_plain:
        return Lyrics(text=synced_plain[0], synced=True, lines=())
    return Lyrics(text=None, synced=False)


def _extract_vorbis(tags) -> Lyrics:
    """Extract lyrics from text tag families, preferring a timed source.

    Despite the historical name this handles Vorbis comments, MP4 atoms,
    WMA/ASF tags, APEv2 fields and freeform Apple lyrics tags uniformly.
    """
    lowered: dict[str, object] = {}
    for key, value in tags.items():
        lowered[str(key).lower()] = value

    keys = list(_VORBIS_LYRIC_KEYS)
    # Apple freeform tags look like ``----:com.apple.iTunes:LYRICS``.
    keys.extend(
        key
        for key in lowered
        if key not in keys and key.endswith((":lyrics", ":unsyncedlyrics"))
    )

    plain: Lyrics | None = None
    for key in keys:
        if key not in lowered:
            continue
        values = lowered[key]
        if isinstance(values, (str, bytes, bytearray, memoryview)):
            values = [values]
        for value in values:
            text = _clean_text(_decode_tag_text(value))
            if not text:
                continue
            lines = _parse_lrc(text)
            if lines:
                return Lyrics(
                    text="\n".join(line.text for line in lines),
                    synced=True,
                    lines=lines,
                )
            if plain is None:
                plain = Lyrics(text=text, synced=False)
    return plain or Lyrics(text=None, synced=False)


def extract_lyrics(file_path: str | Path) -> Lyrics:
    """Extract embedded lyrics from ``file_path``.

    Returns a ``Lyrics`` object. ``text`` is the plain-text lyrics (or ``None``
    when the file has no usable lyrics), ``synced`` indicates whether timed
    lines are available, and ``lines`` holds the timed lines in seconds.
    """
    audio = File(str(file_path))
    if audio is None:
        return Lyrics(text=None, synced=False)

    tags = getattr(audio, "tags", None)
    if tags is None:
        return Lyrics(text=None, synced=False)

    # WAV/AIFF tag objects are ID3 subclasses from mutagen.wave/mutagen.aiff.
    if isinstance(tags, ID3):
        return _extract_id3(tags)
    return _extract_vorbis(tags)
