from dataclasses import dataclass

from fastapi.concurrency import run_in_threadpool

from src.api.v1 import Track
from src.lib.lrclib import fetch_synced_lyrics
from src.lib.lyrics import extract_lyrics


@dataclass(frozen=True)
class LyricLineData:
    time: float
    text: str


@dataclass(frozen=True)
class LyricsResult:
    text: str
    synced: bool
    lines: list[LyricLineData]


async def resolve_lyrics(path, track: Track) -> LyricsResult | None:
    result = await run_in_threadpool(extract_lyrics, path)

    # Prefer embedded timing data; otherwise ask LRCLIB for synced lyrics and
    # fall back to the file's plain lyrics when nothing better is available.
    if not result.lines:
        credits = list(track.artist_credits or [])
        primary = [
            credit.artist.name
            for credit in credits
            if credit.artist and credit.role == "primary"
        ]
        artists: list[str] = []
        if len(primary) > 1:
            artists.append(" & ".join(primary))
        artists.extend(primary)
        if not artists and credits and credits[0].artist:
            artists.append(credits[0].artist.name)
        if artists and track.title:
            try:
                duration = float(track.duration) if track.duration is not None else None
            except (TypeError, ValueError):
                duration = None
            remote = await run_in_threadpool(
                fetch_synced_lyrics,
                track.id,
                title=track.title,
                artist=artists,
                album=track.album.title if track.album else None,
                duration=duration,
            )
            if remote and remote.text and (remote.synced or not result.text):
                result = remote

    if not result.text:
        return None

    return LyricsResult(
        text=result.text,
        synced=result.synced,
        lines=[LyricLineData(time=line.time, text=line.text) for line in result.lines],
    )
