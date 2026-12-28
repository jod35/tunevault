"""Canonical ordering helpers for album tracks."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID


class _TrackLike(Protocol):
    disc_number: int | None
    track_number: int | None
    title: str
    id: UUID


def normalized_disc_number(disc_number: int | None) -> int:
    """Treat missing or invalid disc numbers as disc 1."""
    if isinstance(disc_number, int) and disc_number > 0:
        return disc_number
    return 1


def track_sort_key(track: _TrackLike) -> tuple[int, int, int, str, str]:
    """Sort tracks by disc, then track number, with unnumbered tracks last."""
    track_number = track.track_number
    if not isinstance(track_number, int) or track_number < 0:
        track_number = None
    return (
        normalized_disc_number(track.disc_number),
        1 if track_number is None else 0,
        track_number if track_number is not None else 0,
        (track.title or "").casefold(),
        str(track.id or ""),
    )
