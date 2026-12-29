"""Import scanned music metadata into SQLite.

The importer is the final stage of the pipeline::

    Music directory -> Scanner -> Metadata extraction -> Importer -> SQLite

It is idempotent: running it multiple times over the same collection never
creates duplicate artists, albums, tracks or associations. A single import is
wrapped in one transaction, so a failure rolls back everything.
"""

from __future__ import annotations

import base64
import binascii
import logging
import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import mutagen
from fastapi.concurrency import run_in_threadpool
from mutagen.flac import Picture
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.api.v1 import Album, AlbumArtist, Artist, Genre, Track, TrackArtist, TrackGenre
from src.core.config import protected_artist_groups, settings
from src.db.setup import sqlal_config
from src.lib.artist_credit import parse_artist_credits
from src.lib.audio_formats import probe_audio
from src.lib.genre_credit import parse_genres
from src.lib.paths import is_within, resolve_inside
from src.lib.scanner import iter_scanned_tracks
from src.lib.transcoding import prune_cached_transcodes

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
    tracks_deleted: int = 0
    associations_created: int = 0
    albums_deleted: int = 0
    artists_deleted: int = 0
    genres_deleted: int = 0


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
        "genres": parse_genres(
            meta.get("genres") if meta.get("genres") is not None else meta.get("genre")
        ),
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
    session: AsyncSession, tracks: list[dict], protected: frozenset[str]
) -> tuple[dict, dict, dict, dict]:
    """Preload existing artists/tracks/genres and index albums for cheap matching."""
    names: set[str] = set()
    for t in tracks:
        for c in parse_artist_credits(t.get("artist") or t.get("albumartist"), protected):
            names.add(c.name)
        for c in parse_artist_credits(t.get("albumartist") or t.get("artist"), protected):
            names.add(c.name)
    paths = [t["file_path"] for t in tracks if t.get("file_path")]

    artists: dict[str, Artist] = {}
    if names:
        result = await session.execute(select(Artist).where(Artist.name.in_(names)))
        artists = {a.name: a for a in result.scalars()}

    genres_by_name: dict[str, Genre] = {}
    genre_names = {g.casefold() for t in tracks for g in t.get("genres", [])}
    if genre_names:
        # Match genres case-insensitively so "rock" reuses an existing "Rock".
        result = await session.execute(select(Genre))
        genres_by_name = {
            g.name.casefold(): g
            for g in result.scalars()
            if g.name.casefold() in genre_names
        }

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
            primary_credits = sorted(
                album.artist_credits, key=lambda c: (c.position, c.artist.name)
            )
            primary = next(
                (c.artist.name for c in primary_credits if c.role == "primary"),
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
    session: AsyncSession,
    album: Album,
    artist: Artist,
    role: str = "primary",
    position: int = 1,
    result: ImportResult | None = None,
) -> None:
    existing = {c.artist: c for c in album.artist_credits}
    credit = existing.get(artist)
    if credit is not None:
        if credit.role != role or credit.position != position:
            credit.role = role
            credit.position = position
        return
    credit = AlbumArtist(role=role, position=position)
    credit.album = album
    credit.artist = artist
    session.add(credit)
    if result is not None:
        result.associations_created += 1


async def _reconcile_track_artists(
    session: AsyncSession,
    track: Track,
    desired: list[tuple[Artist, str, int]],
    result: ImportResult,
    stale_artist_ids: set,
) -> None:
    """Make a track's artist credits exactly match ``desired``.

    ``desired`` is a list of ``(artist, role, position)``. Credits that are no
    longer present are removed (and their artists recorded as candidates for
    cleanup), while missing credits are added. New artists are keyed by object
    identity rather than ``id`` because UUIDs are assigned only on flush.
    """
    desired_existing_ids = {
        artist.id for artist, _, _ in desired if artist.id is not None
    }

    existing = list(track.artist_credits or [])

    # Remove credits that are no longer desired, or refresh their role/position.
    for credit in existing:
        if credit.artist_id not in desired_existing_ids:
            track.artist_credits.remove(credit)
            stale_artist_ids.add(credit.artist_id)
        else:
            for artist, role, position in desired:
                if artist.id == credit.artist_id:
                    if credit.role != role or credit.position != position:
                        credit.role = role
                        credit.position = position
                    break

    # Add credits that are missing.
    existing_ids = {c.artist_id for c in track.artist_credits}
    for artist, role, position in desired:
        if artist.id is None or artist.id not in existing_ids:
            credit = TrackArtist(role=role, position=position)
            credit.track = track
            credit.artist = artist
            session.add(credit)
            result.associations_created += 1


async def _split_existing_genres(
    session: AsyncSession, result: ImportResult
) -> None:
    """Split legacy combined genre rows while preserving track associations."""
    await session.flush()
    genres = list(
        (
            await session.scalars(
                select(Genre).options(selectinload(Genre.track_credits))
            )
        ).all()
    )
    by_key = {genre.name.casefold(): genre for genre in genres}
    links_by_key = {
        genre.name.casefold(): {credit.track_id for credit in genre.track_credits}
        for genre in genres
    }
    for old_genre in genres:
        parts = parse_genres(old_genre.name)
        if len(parts) <= 1:
            continue
        old_key = old_genre.name.casefold()
        track_ids = links_by_key.pop(old_key, set())

        targets: list[tuple[Genre, str]] = []
        for part in parts:
            key = part.casefold()
            target = by_key.get(key)
            if target is None:
                target = Genre(name=part)
                session.add(target)
                by_key[key] = target
                links_by_key[key] = set()
                result.genres_created += 1
            targets.append((target, key))

        for target, key in targets:
            existing = links_by_key.setdefault(key, set())
            for track_id in track_ids:
                if track_id in existing:
                    continue
                credit = TrackGenre()
                credit.track_id = track_id
                credit.genre = target
                session.add(credit)
                existing.add(track_id)
                result.associations_created += 1

        by_key.pop(old_key, None)
        await session.delete(old_genre)
        result.genres_deleted += 1


async def _reconcile_track_genres(
    session: AsyncSession,
    track: Track,
    desired: list[Genre],
    result: ImportResult,
    stale_genre_ids: set,
) -> None:
    """Make a track's genre credits exactly match ``desired``."""
    desired_existing_ids = {genre.id for genre in desired if genre.id is not None}
    existing = list(track.track_genres or [])

    for credit in existing:
        if credit.genre_id not in desired_existing_ids:
            track.track_genres.remove(credit)
            if credit.genre_id is not None:
                stale_genre_ids.add(credit.genre_id)

    existing_ids = {c.genre_id for c in track.track_genres}
    for genre in desired:
        if genre.id is None or genre.id not in existing_ids:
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


def _image_mime(data: bytes, fallback: str | None = None) -> str:
    """Identify common cover-art formats, falling back to the supplied MIME."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"BM"):
        return "image/bmp"
    return (fallback or "image/jpeg").split(";", 1)[0].strip().lower()


def _picture_from_value(value) -> tuple[bytes, str] | None:
    """Normalize a Mutagen picture/cover object to raw bytes and a MIME type."""
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        for item in value:
            result = _picture_from_value(item)
            if result is not None:
                return result
        return None
    data = getattr(value, "data", value)
    if not isinstance(data, (bytes, bytearray, memoryview)):
        return None
    raw = bytes(data)
    if not raw:
        return None
    mime = getattr(value, "mime", None)
    imageformat = getattr(value, "imageformat", None)
    if imageformat == 14:  # mutagen.mp4.MP4Cover.FORMAT_PNG
        mime = "image/png"
    elif imageformat == 13:  # mutagen.mp4.MP4Cover.FORMAT_JPEG
        mime = "image/jpeg"
    return raw, _image_mime(raw, mime)


def _decode_utf16z(data: bytes) -> tuple[str, bytes]:
    for index in range(0, len(data) - 1, 2):
        if data[index : index + 2] == b"\x00\x00":
            text = data[:index].decode("utf-16-le", errors="ignore")
            return text, data[index + 2 :]
    return "", data


def _parse_asf_picture(value) -> tuple[bytes, str] | None:
    """Parse an ASF ``WM/Picture`` attribute."""
    raw = getattr(value, "value", value)
    if not isinstance(raw, (bytes, bytearray, memoryview)):
        return None
    payload = bytes(raw)
    if len(payload) < 5:
        return None
    size = int.from_bytes(payload[1:5], "little")
    body = payload[5 : 5 + size]
    mime, rest = _decode_utf16z(body)
    _description, image = _decode_utf16z(rest)
    if not image:
        return None
    return image, _image_mime(image, mime)


def _parse_ape_cover(value) -> tuple[bytes, str] | None:
    """Parse an APEv2 ``Cover Art (Front)`` value (filename, NUL, bytes)."""
    if isinstance(value, (bytes, bytearray, memoryview)):
        raw = bytes(value)
    elif hasattr(value, "__bytes__"):
        try:
            raw = bytes(value)
        except TypeError:
            raw = b""
    else:
        raw = b""
    if not raw:
        return None
    if b"\x00" in raw[:256]:
        _filename, image = raw.split(b"\x00", 1)
        if image:
            return image, _image_mime(image)
    return raw, _image_mime(raw)


def _extract_art_from_audio(audio) -> tuple[bytes, str] | None:
    tags = getattr(audio, "tags", None)
    if tags:
        for key, value in tags.items():
            name = str(key)
            lowered = name.casefold()
            if (
                name.startswith("APIC")
                or type(value).__name__ == "APIC"
                or lowered == "covr"
            ):
                picture = _picture_from_value(value)
                if picture is not None:
                    return picture
            elif lowered == "metadata_block_picture":
                values = value if isinstance(value, (list, tuple)) else [value]
                for encoded in values:
                    try:
                        picture = _picture_from_value(
                            Picture(base64.b64decode(str(encoded)))
                        )
                    except (ValueError, binascii.Error):
                        continue
                    if picture is not None:
                        return picture
            elif lowered == "cover art (front)":
                values = value if isinstance(value, (list, tuple)) else [value]
                for item in values:
                    picture = _parse_ape_cover(item)
                    if picture is not None:
                        return picture
            elif lowered == "wm/picture":
                values = value if isinstance(value, (list, tuple)) else [value]
                for item in values:
                    picture = _parse_asf_picture(item)
                    if picture is not None:
                        return picture

    pictures = getattr(audio, "pictures", None)
    if pictures:
        return _picture_from_value(pictures[0])
    return None


def _extract_art_with_ffmpeg(filepath: str) -> tuple[bytes, str] | None:
    """Extract an attached cover image when no tag-family reader handled it."""
    probe = probe_audio(filepath)
    if probe is None or not probe.has_attached_picture:
        return None
    executable = shutil.which("ffmpeg")
    if executable is None:
        return None
    try:
        completed = subprocess.run(
            [
                executable,
                "-v",
                "error",
                "-i",
                filepath,
                "-map",
                "0:v:0",
                "-frames:v",
                "1",
                "-c:v",
                "png",
                "-f",
                "image2pipe",
                "pipe:1",
            ],
            capture_output=True,
            timeout=20,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        logger.debug("ffmpeg artwork extraction failed for %s", filepath, exc_info=True)
        return None
    if completed.returncode != 0 or not completed.stdout:
        return None
    return completed.stdout, _image_mime(completed.stdout)


def _extract_embedded_art(filepath: str) -> tuple[bytes, str] | None:
    """Extract embedded album art across common audio tag families."""
    try:
        audio = mutagen.File(filepath)
        if audio is not None:
            art = _extract_art_from_audio(audio)
            if art is not None:
                return art
    except Exception:
        logger.warning("Could not extract artwork from %s", filepath, exc_info=True)
    return _extract_art_with_ffmpeg(filepath)


def _write_album_art(data: bytes, ext: str, key: str) -> str:
    """Write cover art bytes to disk and return the stored path."""
    art_dir = Path(settings.ARTWORK_DIR)
    art_dir.mkdir(parents=True, exist_ok=True)
    target = art_dir / f"{key}{ext}"
    target.write_bytes(data)
    return str(target)


async def _ensure_album_art(
    session: AsyncSession, album: Album, meta: dict
) -> None:
    """Write an album's embedded art to disk and set artwork_path (once)."""
    if album.artwork_path:
        return
    art = await run_in_threadpool(_extract_embedded_art, meta["file_path"])
    if art is None:
        return
    data, mime = art
    ext = _ART_EXTENSIONS.get(mime.lower(), ".jpg")
    # Use the album id when available, else a stable unique key (avoids a
    # flush mid-import, which would leave lazy relationships in a bad state).
    key = str(album.id) if album.id else uuid.uuid4().hex
    album.artwork_path = await run_in_threadpool(_write_album_art, data, ext, key)


async def _import_track(
    session: AsyncSession,
    meta: dict,
    artists: dict[str, Artist],
    tracks_by_path: dict[str, Track],
    albums_by_key: dict[tuple[str, str], Album],
    genres_by_name: dict[str, Genre],
    new_albums: list[Album],
    result: ImportResult,
    protected: frozenset[str],
    orphaned_album_ids: set,
    stale_artist_ids: set,
    stale_genre_ids: set,
) -> None:
    album_title = meta.get("album")
    genre_names = meta.get("genres", [])
    file_path = meta["file_path"]

    track_credits = parse_artist_credits(
        meta.get("artist") or meta.get("albumartist"), protected
    )
    album_credits = parse_artist_credits(
        meta.get("albumartist") or meta.get("artist"), protected
    )
    primary_album_credits = [c for c in album_credits if c.role == "primary"]

    # --- Artists (find or create) ---
    track_artists: list[tuple[Artist, str, int]] = []
    for credit in track_credits:
        artist = await _find_or_create_artist(session, artists, credit.name, result)
        if artist is not None:
            track_artists.append((artist, credit.role, credit.position))

    album_artists: list[tuple[Artist, str, int]] = []
    for credit in primary_album_credits:
        artist = await _find_or_create_artist(session, artists, credit.name, result)
        if artist is not None:
            album_artists.append((artist, "primary", credit.position))

    # --- Album (find or create) ---
    album = None
    album_key = (
        (album_title, album_artists[0][0].name)
        if album_title and album_artists
        else None
    )
    if album_key:
        album = albums_by_key.get(album_key)
        if album is None:
            album = Album(title=album_title, release_type="album")
            session.add(album)
            albums_by_key[album_key] = album
            new_albums.append(album)
            result.albums_created += 1
        for artist, role, position in album_artists:
            await _ensure_album_artist(session, album, artist, role, position, result)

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
        track.track_number = meta.get("track_number")
        track.disc_number = meta.get("disc_number")
        result.tracks_updated += 1
        if album is not None and track.album_id != album.id:
            old_album_id = track.album_id
            track.album = album
            if old_album_id is not None:
                orphaned_album_ids.add(old_album_id)

    if album is not None:
        album.release_date = album.release_date or meta.get("release_date")
        await _ensure_album_art(session, album, meta)

    await _reconcile_track_artists(
        session, track, track_artists, result, stale_artist_ids
    )

    genres: list[Genre] = []
    for genre_name in genre_names:
        key = genre_name.casefold()
        genre = genres_by_name.get(key)
        if genre is None:
            genre = Genre(name=genre_name)
            session.add(genre)
            genres_by_name[key] = genre
            result.genres_created += 1
        genres.append(genre)
    await _reconcile_track_genres(
        session, track, genres, result, stale_genre_ids
    )


async def _cleanup_orphaned(
    session: AsyncSession,
    orphaned_album_ids: set,
    stale_artist_ids: set,
    stale_genre_ids: set,
    result: ImportResult,
) -> list[str]:
    """Delete empty albums, orphaned artists/genres after reconciling.

    Returns artwork paths belonging to deleted albums so the caller can remove
    them from disk once the transaction has been committed.
    """
    artwork_to_remove: list[str] = []
    if not orphaned_album_ids and not stale_artist_ids and not stale_genre_ids:
        return artwork_to_remove
    await session.flush()

    if orphaned_album_ids:
        remaining_ids = set(
            await session.scalars(
                select(Track.album_id).where(Track.album_id.in_(orphaned_album_ids))
            )
        )
        empty_album_ids = orphaned_album_ids - remaining_ids
        if empty_album_ids:
            album_credit_artist_ids = set(
                await session.scalars(
                    select(AlbumArtist.artist_id).where(
                        AlbumArtist.album_id.in_(empty_album_ids)
                    )
                )
            )
            stale_artist_ids |= album_credit_artist_ids
            albums = await session.scalars(
                select(Album).where(Album.id.in_(empty_album_ids))
            )
            for album in albums:
                if album.artwork_path:
                    artwork_to_remove.append(album.artwork_path)
                await session.delete(album)
            result.albums_deleted += len(empty_album_ids)
            # Persist the album deletions so cascade-removed album credits are
            # gone before we test for orphaned artists below.
            await session.flush()

    if stale_artist_ids:
        orphan_artists = await session.scalars(
            select(Artist).where(
                Artist.id.in_(stale_artist_ids),
                ~Artist.track_credits.any(),
                ~Artist.album_credits.any(),
            )
        )
        deleted = 0
        for artist in orphan_artists:
            await session.delete(artist)
            deleted += 1
        result.artists_deleted += deleted

    if stale_genre_ids:
        orphan_genres = await session.scalars(
            select(Genre).where(
                Genre.id.in_(stale_genre_ids),
                ~Genre.track_credits.any(),
            )
        )
        deleted = 0
        for genre in orphan_genres:
            await session.delete(genre)
            deleted += 1
        result.genres_deleted += deleted

    return artwork_to_remove


def _remove_album_artwork(paths: list[str]) -> None:
    for path in paths:
        resolved = resolve_inside(path, settings.ARTWORK_DIR)
        if resolved is None:
            continue
        try:
            resolved.unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete album artwork: %s", resolved, exc_info=True)


async def _delete_missing_tracks(
    session: AsyncSession,
    directory: str,
    orphaned_album_ids: set,
    stale_artist_ids: set,
    stale_genre_ids: set,
    result: ImportResult,
    *,
    replace: bool = False,
) -> None:
    """Delete tracks missing on disk or, when replacing, outside ``directory``."""
    root = Path(os.path.abspath(directory))
    rows = (
        await session.execute(select(Track.id, Track.file_path))
    ).all()
    removed_ids = []
    for track_id, file_path in rows:
        within = is_within(file_path, root)
        if (replace and not within) or (
            within and not os.path.exists(os.path.abspath(file_path))
        ):
            removed_ids.append(track_id)
    if not removed_ids:
        return

    tracks = await session.scalars(
        select(Track)
        .where(Track.id.in_(removed_ids))
        .options(
            selectinload(Track.artist_credits),
            selectinload(Track.track_genres),
        )
    )
    for track in tracks:
        if track.album_id is not None:
            orphaned_album_ids.add(track.album_id)
        stale_artist_ids.update(
            credit.artist_id for credit in track.artist_credits
        )
        stale_genre_ids.update(
            credit.genre_id for credit in track.track_genres
        )
        await session.delete(track)
    result.tracks_deleted += len(removed_ids)


def _normalize_tracks(tracks) -> list[dict]:
    """Materialize and normalize scanner output outside the event loop."""
    normalized = []
    for meta in tracks:
        item = (
            _normalize_track(meta)
            if isinstance(meta, dict)
            else _normalize_track(vars(meta))
        )
        if item:
            normalized.append(item)
    return normalized


async def import_metadata(
    tracks,
    session: AsyncSession,
    *,
    commit: bool = False,
    directory: str | None = None,
    replace: bool = False,
) -> ImportResult:
    """Import a sequence of track-metadata dicts into the given session.

    ``tracks`` is any iterable of dicts shaped like the scanner output. Unless
    ``commit`` is True, the caller is responsible for committing the session;
    on any error the transaction is rolled back so nothing is left partially
    committed.

    When ``directory`` is given, tracks stored under that directory whose audio
    files no longer exist are deleted along with their now-empty albums,
    orphaned artists and orphaned genres. When ``replace`` is also True, tracks
    outside the directory are removed too, so switching folders replaces the
    library.
    """
    result = ImportResult()
    protected = protected_artist_groups()

    # Consume scanner generators (including ffprobe calls) in a worker thread.
    normalized = await run_in_threadpool(_normalize_tracks, tracks)
    result.tracks_scanned = len(normalized)

    try:
        await _split_existing_genres(session, result)
        artists, tracks_by_path, albums_by_key, genres_by_name = await _load_existing(
            session, normalized, protected
        )
        new_albums: list[Album] = []
        orphaned_album_ids: set = set()
        stale_artist_ids: set = set()
        stale_genre_ids: set = set()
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
                protected,
                orphaned_album_ids,
                stale_artist_ids,
                stale_genre_ids,
            )
        for album in new_albums:
            _reconcile_release_type(album)
        if directory is not None:
            await _delete_missing_tracks(
                session,
                directory,
                orphaned_album_ids,
                stale_artist_ids,
                stale_genre_ids,
                result,
                replace=replace,
            )
        artwork_to_remove = await _cleanup_orphaned(
            session,
            orphaned_album_ids,
            stale_artist_ids,
            stale_genre_ids,
            result,
        )
        if commit:
            await session.commit()
        _remove_album_artwork(artwork_to_remove)
        return result
    except Exception:
        await session.rollback()
        raise


async def run_importer(
    tracks=None, *, directory=None, replace: bool = False
) -> ImportResult:
    """Run a full import in its own transaction and session.

    ``tracks`` may be an iterable of metadata dicts; if omitted, the music
    directory is scanned incrementally. Missing files are only pruned when the
    music directory itself is scanned (not for an explicit metadata iterable).
    With ``replace=True``, tracks outside the scanned directory are pruned too.
    """
    scan_directory = directory or settings.MUSIC_DIR
    if tracks is None:
        if not scan_directory:
            raise ValueError("No music directory configured")
        tracks = iter_scanned_tracks(scan_directory)
    else:
        scan_directory = None
    session_maker = sqlal_config.create_session_maker()
    async with session_maker() as session:
        result = await import_metadata(
            tracks,
            session,
            commit=True,
            directory=scan_directory,
            replace=replace,
        )
        track_ids = await session.scalars(select(Track.id))
        await run_in_threadpool(
            prune_cached_transcodes, {str(track_id) for track_id in track_ids}
        )
        return result
