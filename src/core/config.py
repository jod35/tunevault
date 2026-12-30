from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DB_URL: str
    MUSIC_DIR: str | None = None
    ARTWORK_DIR: str = "artwork"

    # Folder where fetched synced lyrics are cached.
    LYRICS_CACHE_DIR: str = "lyrics_cache"

    # Folder where browser-incompatible audio is transcoded and cached.
    TRANSCODE_CACHE_DIR: str = "transcoded_cache"
    TRANSCODE_BITRATE: str = "256k"
    TRANSCODE_MAX_CONCURRENCY: int = 2

    # 0 means no size limit; older derivatives are evicted when a limit is set.
    TRANSCODE_CACHE_MAX_BYTES: int = 0
    TRANSCODE_TIMEOUT_SECONDS: int = 1800

    # Fall back to LRCLIB when a file only has unsynced lyrics.
    FETCH_SYNCED_LYRICS: bool = True

    # Semicolon-separated artist names that should never be split, e.g.
    # ARTIST_GROUPS="Above & Beyond;Bob Marley & The Wailers"
    ARTIST_GROUPS: str = ""

    # Optional host folder exposed to the web UI's folder picker (set to the
    # mounted host home, e.g. /host/home/you or the same path as on the host).
    HOST_ROOT: str | None = None

    # Automatically refresh the library when audio files change in MUSIC_DIR.
    WATCH_MUSIC_DIR: bool = True
    WATCH_DEBOUNCE_SECONDS: float = 2.0
    WATCH_POLL_INTERVAL_SECONDS: float = 1.0

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )


def protected_artist_groups() -> frozenset[str]:
    """Return the configured artist-group names as a case-insensitive set."""
    return frozenset(
        name.strip().casefold()
        for name in settings.ARTIST_GROUPS.split(";")
        if name.strip()
    )


settings = Settings()  # type: ignore
