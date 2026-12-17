"""Parse raw genre tags into individual genre names.

Music tags often store several genres in one value, e.g. ``"Pop / Rock"``,
``"Rock; Indie"`` or ``"Hip-Hop, Rap"``. This module splits them into distinct
genre names so a track can be associated with every genre it belongs to.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# Genre separators. "&" is intentionally excluded so names such as "R&B" and
# "Rock & Roll" stay intact.
_GENRE_SEPARATORS = re.compile(r"\s*[;,/|]\s*")


def parse_genres(value: object | None) -> list[str]:
    """Parse a raw genre tag (or iterable of tags) into unique genre names.

    Splits on common separators, trims whitespace and deduplicates names
    case-insensitively while preserving the first spelling and order.
    """
    if value is None:
        return []
    if isinstance(value, str):
        raw_values: Iterable[object] = [value]
    elif isinstance(value, Iterable):
        raw_values = value
    else:
        raw_values = [value]

    genres: list[str] = []
    seen: set[str] = set()
    for raw in raw_values:
        if raw is None:
            continue
        for piece in _GENRE_SEPARATORS.split(str(raw)):
            name = piece.strip()
            if not name:
                continue
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            genres.append(name)
    return genres
