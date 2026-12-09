"""Import scanned music metadata into SQLite.

The importer is the final stage of the pipeline::

    Music directory -> Scanner -> Metadata extraction -> Importer -> SQLite

It is idempotent: running it multiple times over the same collection never
creates duplicate artists, albums, tracks or associations. A single import is
wrapped in one transaction, so a failure rolls back everything.
"""

from __future__ import annotations

import logging
import re
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import mutagen
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.api.v1 import Album, AlbumArtist, Artist, Genre, Track, TrackArtist, TrackGenre
from src.config import settings
from src.db.setup import sqlal_config
from src.lib.scanner import iter_scanned_tracks

logger = logging.getLogger(__name__)


@dataclass
class ImportResult:
    """Summary of an import run."""

    tracks_scanned: int = 0
    artists_created: int = 0
    albums_created: int = 0
    genres_created: int = 0
    tracks_created: int = 0
    tracks_updated: int = 0
    associations_created: int = 0


def _parse_release_date(value: object) -> date | None:
    """Parse a release date string; tolerate ISO dates and bare years."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            pass
    year = re.match(r"^(\d{4})", text)
    if year:
        try:
            return date(int(year.group(1)), 1, 1)
        except ValueError:
            pass
    return None


def _parse_track_number(value: object) -> int | None:
    if value is None:
        return None
    m = re.match(r"(\d+)", str(value))
    return int(m.group(1)) if m else None


def _derive_format(filepath: str) -> str | None:
    ext = Path(filepath).suffix.lower().lstrip(".")
    return ext or None


def _derive_title(meta: dict) -> str:
    raw = meta.get("title") or meta.get("name")
    title = str(raw).strip() if raw else ""
    if title:
        return title
    # Fall back to the filename stem; do not invent metadata beyond that.
    return Path(meta["filepath"]).stem


def _normalize_track(meta: dict) -> dict:
    filepath = meta.get("filepath") or meta.get("path")
    if not filepath:
        return {}
    return {
        "artist": meta.get("artist") or None,
        "albumartist": meta.get("albumartist") or None,
        "album": (meta.get("album") or None),
        "genre": (meta.get("genre") or None),
        "release_date": _parse_release_date(meta.get("release_date")),
        "track_number": _parse_track_number(meta.get("tracknumber")),
        "disc_number": _parse_track_number(meta.get("discnumber")),
        "duration": meta.get("duration"),
        "file_size": meta.get("file_size"),
        "format": _derive_format(filepath),
        "title": _derive_title(meta),
        "file_path": filepath,
    }


async def _load_existing(
    session: AsyncSession, tracks: list[dict]
) -> tuple[dict, dict, dict, dict]:
    """Preload existing artists/tracks/genres and index albums for cheap matching."""
    names = {
        name
        for t in tracks
        for name in (t.get("artist"), t.get("albumartist"))
        if name
    }
    paths = [t["file_path"] for t in tracks if t.get("file_path")]
    genre_names = {t["genre"] for t in tracks if t.get("genre")}

    artists: dict[str, Artist] = {}
    if names:
        result = await session.execute(select(Artist).where(Artist.name.in_(names)))
        artists = {a.name: a for a in result.scalars()}

    genres_by_name: dict[str, Genre] = {}
    if genre_names:
        result = await session.execute(select(Genre).where(Genre.name.in_(genre_names)))
        genres_by_name = {g.name: g for g in result.scalars()}

    tracks_by_path: dict[str, Track] = {}
    if paths:
        result = await session.execute(
            select(Track)
            .where(Track.file_path.in_(paths))
            .options(
                selectinload(Track.artist_credits),
                selectinload(Track.track_genres),
            )
        )
        tracks_by_path = {t.file_path: t for t in result.scalars()}

    # Index albums by (title, primary album-artist name). Album titles are not
    # globally unique, so the album artist disambiguates them. Only albums with
    # a title from this batch are loaded.
    titles = {t["album"] for t in tracks if t.get("album")}
    albums_by_key: dict[tuple[str, str], Album] = {}
    if titles:
        result = await session.execute(
            select(Album)
            .where(Album.title.in_(titles))
            .options(selectinload(Album.artist_credits).selectinload(AlbumArtist.artist))
        )
        for album in result.scalars():
            primary = next(
                (c.artist.name for c in album.artist_credits if c.role == "primary"),
                None,
            )
            if primary:
                albums_by_key[(album.title, primary)] = album

    return artists, tracks_by_path, albums_by_key, genres_by_name


async def _find_or_create_artist(
    session: AsyncSession,
    artists: dict[str, Artist],
    name: str | None,
    result: ImportResult,
) -> Artist | None:
    if not name:
        return None
    artist = artists.get(name)
    if artist is None:
        artist = Artist(name=name)
        session.add(artist)
        artists[name] = artist
        result.artists_created += 1
    return artist


async def _ensure_album_artist(
    session: AsyncSession, album: Album, artist: Artist, result: ImportResult
) -> None:
    if any(c.artist_id == artist.id for c in album.artist_credits):
        return
    credit = AlbumArtist(role="primary", position=1)
    credit.album = album
    credit.artist = artist
    session.add(credit)
    result.associations_created += 1


async def _ensure_track_artist(
    session: AsyncSession, track: Track, artist: Artist, result: ImportResult
) -> None:
    if any(c.artist_id == artist.id for c in track.artist_credits):
        return
    credit = TrackArtist(role="primary", position=1)
    credit.track = track
    credit.artist = artist
    session.add(credit)
    result.associations_created += 1


async def _ensure_track_genre(
    session: AsyncSession, track: Track, genre: Genre, result: ImportResult
) -> None:
    if any(c.genre_id == genre.id for c in track.track_genres):
        return
    credit = TrackGenre()
    credit.track = track
    credit.genre = genre
    session.add(credit)
    result.associations_created += 1


def _reconcile_release_type(album: Album) -> None:
    # A single is an album with exactly one track.
    album.release_type = "single" if len(album.tracks) == 1 else "album"


_ART_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
}


def _extract_embedded_art(filepath: str) -> tuple[bytes, str] | None:
    """Extract embedded album art (APIC frame) from an audio file."""
    try:
        audio = mutagen.File(filepath)
        if audio is None:
            return None
        apic = None
        if getattr(audio, "tags", None):
            for key, value in audio.tags.items():
                if str(key).startswith("APIC"):
                    apic = value
                    break
        if apic is None and getattr(audio, "pictures", None):
            apic = audio.pictures[0]
        if apic is None:
            return None
        data = apic.data if hasattr(apic, "data") else apic
        mime = getattr(apic, "mime", None) or "image/jpeg"
        return data, mime
    except Exception:
        logger.warning("Could not extract artwork from %s", filepath, exc_info=True)
        return None


async def _ensure_album_art(
    session: AsyncSession, album: Album, meta: dict
) -> None:
    """Write an album's embedded art to disk and set artwork_path (once)."""
    if album.artwork_path:
        return
    art = _extract_embedded_art(meta["file_path"])
    if art is None:
        return
    data, mime = art
    ext = _ART_EXTENSIONS.get(mime.lower(), ".jpg")
    # Use the album id when available, else a stable unique key (avoids a
    # flush mid-import, which would leave lazy relationships in a bad state).
    key = str(album.id) if album.id else uuid.uuid4().hex
    art_dir = Path(settings.ARTWORK_DIR)
    art_dir.mkdir(parents=True, exist_ok=True)
    target = art_dir / f"{key}{ext}"
    target.write_bytes(data)
    album.artwork_path = str(target)


async def _import_track(
    session: AsyncSession,
    meta: dict,
    artists: dict[str, Artist],
    tracks_by_path: dict[str, Track],
    albums_by_key: dict[tuple[str, str], Album],
    genres_by_name: dict[str, Genre],
    new_albums: list[Album],
    result: ImportResult,
) -> None:
    artist_name = meta.get("artist") or meta.get("albumartist")
    album_artist_name = meta.get("albumartist") or artist_name
    album_title = meta.get("album")
    genre_name = meta.get("genre")
    file_path = meta["file_path"]

    # --- Artist (find or create) ---
    artist = await _find_or_create_artist(session, artists, artist_name, result)
    album_artist = await _find_or_create_artist(
        session, artists, album_artist_name, result
    )

    # --- Album (find or create) ---
    album = None
    album_key = (
        (album_title, album_artist_name) if album_title and album_artist_name else None
    )
    if album_key:
        album = albums_by_key.get(album_key)
        if album is None:
            album = Album(title=album_title, release_type="album")
            session.add(album)
            albums_by_key[album_key] = album
            new_albums.append(album)
            result.albums_created += 1
            if album_artist is not None:
                await _ensure_album_artist(session, album, album_artist, result)

    # --- Track (find by file_path or create) ---
    track = tracks_by_path.get(file_path)
    if track is None:
        track = Track(
            file_path=file_path,
            title=meta["title"],
            format=meta.get("format"),
            duration=meta.get("duration"),
            file_size=meta.get("file_size"),
            track_number=meta.get("track_number"),
            disc_number=meta.get("disc_number"),
        )
        if album is not None:
            track.album = album
        session.add(track)
        tracks_by_path[file_path] = track
        result.tracks_created += 1
    else:
        # Re-import: refresh mutable metadata on the existing record.
        track.title = meta["title"]
        track.format = meta.get("format") or track.format
        track.duration = meta.get("duration") or track.duration
        track.file_size = meta.get("file_size") or track.file_size
        track.track_number = meta.get("track_number") or track.track_number
        track.disc_number = meta.get("disc_number") or track.disc_number
        result.tracks_updated += 1
        if album is not None and track.album_id != album.id:
            track.album = album

    if album is not None:
        album.release_date = album.release_date or meta.get("release_date")
        await _ensure_album_art(session, album, meta)

    if artist is not None:
        await _ensure_track_artist(session, track, artist, result)

    if genre_name:
        genre = genres_by_name.get(genre_name)
        if genre is None:
            genre = Genre(name=genre_name)
            session.add(genre)
            genres_by_name[genre_name] = genre
            result.genres_created += 1
        await _ensure_track_genre(session, track, genre, result)


async def import_metadata(
    tracks, session: AsyncSession, *, commit: bool = False
) -> ImportResult:
    """Import a sequence of track-metadata dicts into the given session.

    ``tracks`` is any iterable of dicts shaped like the scanner output. Unless
    ``commit`` is True, the caller is responsible for committing the session;
    on any error the transaction is rolled back so nothing is left partially
    committed.
    """
    result = ImportResult()

    # Materialise only the metadata we actually need, once.
    normalized = []
    for meta in tracks:
        item = _normalize_track(meta) if isinstance(meta, dict) else _normalize_track(vars(meta))
        if item:
            normalized.append(item)
            result.tracks_scanned += 1

    try:
        artists, tracks_by_path, albums_by_key, genres_by_name = await _load_existing(
            session, normalized
        )
        new_albums: list[Album] = []
        for meta in normalized:
            await _import_track(
                session,
                meta,
                artists,
                tracks_by_path,
                albums_by_key,
                genres_by_name,
                new_albums,
                result,
            )
        for album in new_albums:
            _reconcile_release_type(album)
        if commit:
            await session.commit()
        return result
    except Exception:
        await session.rollback()
        raise


async def run_importer(tracks=None, *, directory=None) -> ImportResult:
    """Run a full import in its own transaction and session.

    ``tracks`` may be an iterable of metadata dicts; if omitted, the music
    directory is scanned incrementally.
    """
    if tracks is None:
        tracks = iter_scanned_tracks(directory or settings.MUSIC_DIR)
    session_maker = sqlal_config.create_session_maker()
    async with session_maker() as session:
        return await import_metadata(tracks, session, commit=True)
