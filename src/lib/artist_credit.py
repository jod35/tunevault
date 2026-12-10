"""Parse raw artist/album-artist tags into individual credits.

Music tags frequently cram several performers into one string, e.g.
``"Denzel Curry feat. 454"``, ``"A & B"`` or
``"Young Thug feat. Gunna and Travis Scott"``. This module splits such
strings into ordered credits (primary vs. featured) so every performer gets
their own artist page and albums can be grouped by the true primary artist.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

# Matches a feature marker such as "feat.", "ft.", "featuring" between words.
FEATURE_PATTERN = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+", re.IGNORECASE)

# Plain separators used to split multiple names.
_PRIMARY_SEPARATORS = ["&", ";"]
_FEATURED_PLAIN_SEPARATORS = [",", ";", "&"]
# Word separators (matched only between whitespace) inside featured sections.
_FEATURED_WORD_SEPARATORS = ["and", "x"]


@dataclass(frozen=True)
class ArtistCredit:
    """A single artist credit parsed from a tag string."""

    name: str
    role: str  # "primary" | "featured"
    position: int


def _split_clean(text: str, separators: Iterable[str]) -> list[str]:
    """Split ``text`` on the given separators and strip each piece."""
    pattern = "|".join(re.escape(s) for s in separators)
    pieces = re.split(pattern, text)
    return [p.strip() for p in pieces if p.strip()]


def _split_featured(text: str) -> list[str]:
    """Split a featured-artist section on plain and word separators."""
    pieces = _split_clean(text, _FEATURED_PLAIN_SEPARATORS)
    # Apply word separators (" and ", " x ") to each piece.
    result: list[str] = []
    for piece in pieces:
        for word in _FEATURED_WORD_SEPARATORS:
            if re.search(rf"\s+{re.escape(word)}\s+", piece, re.IGNORECASE):
                piece = re.sub(
                    rf"\s+{re.escape(word)}\s+",
                    "|",
                    piece,
                    flags=re.IGNORECASE,
                )
        result.extend(p.strip() for p in piece.split("|") if p.strip())
    return result


def _protect_names(
    text: str, protected: frozenset[str]
) -> tuple[str, dict[str, str]]:
    """Replace protected phrases with placeholders so they survive splitting."""
    placeholders: dict[str, str] = {}
    if not protected:
        return text, placeholders
    pattern = "|".join(re.escape(p) for p in sorted(protected, key=len, reverse=True))

    def _repl(match: re.Match) -> str:
        token = f"\x00{len(placeholders)}\x00"
        placeholders[token] = match.group(0).strip()
        return token

    return re.sub(pattern, _repl, text, flags=re.IGNORECASE), placeholders


def _restore(pieces: list[str], placeholders: dict[str, str]) -> list[str]:
    """Restore protected names that were hidden behind placeholders."""
    restored: list[str] = []
    for piece in pieces:
        if piece in placeholders:
            name = placeholders[piece]
            if name and (not restored or restored[-1] != name):
                restored.append(name)
        else:
            piece = piece.strip()
            if piece:
                restored.append(piece)
    return restored


def _split_primary(text: str, protected: frozenset[str]) -> list[str]:
    """Split a primary-artist section, keeping protected names intact."""
    text, placeholders = _protect_names(text, protected)
    pieces = _split_clean(text, _PRIMARY_SEPARATORS)
    return _restore(pieces, placeholders)


def _clean_name(name: str) -> str:
    """Trim stray surrounding punctuation/whitespace from a name."""
    cleaned = name.strip()
    if not cleaned:
        return cleaned
    # Strip trailing commas/semicolons/periods but keep internal periods
    # (e.g. "J. Cole", "F.O.O.L").
    return cleaned.rstrip(".,; ").strip()


def parse_artist_credits(
    value: object | None,
    protected: Iterable[str] = (),
) -> list[ArtistCredit]:
    """Parse a raw artist tag into ordered ``ArtistCredit`` entries.

    Names before a feature marker are ``primary``; names after it are
    ``featured``. ``protected`` names (case-insensitive) are kept intact and
    are not split on ``&``.
    """
    if not value:
        return []
    protected_set = frozenset(p.strip().casefold() for p in protected if p.strip())
    text = str(value).strip()
    if not text:
        return []

    feature_parts = FEATURE_PATTERN.split(text, maxsplit=1)
    primary_text = feature_parts[0].strip()
    featured_text = feature_parts[1].strip() if len(feature_parts) > 1 else None

    credits: list[ArtistCredit] = []
    seen: set[str] = set()

    for name in _split_primary(primary_text, protected_set):
        name = _clean_name(name)
        if not name:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        credits.append(ArtistCredit(name=name, role="primary", position=len(credits) + 1))

    if featured_text:
        for name in _split_featured(featured_text):
            name = _clean_name(name)
            if not name:
                continue
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            credits.append(ArtistCredit(name=name, role="featured", position=len(credits) + 1))

    return credits
