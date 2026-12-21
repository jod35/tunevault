from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DB_URL: str
    MUSIC_DIR: str | None = None
    ARTWORK_DIR: str = "artwork"
    # Semicolon-separated artist names that should never be split, e.g.
    # ARTIST_GROUPS="Above & Beyond;Bob Marley & The Wailers"
    ARTIST_GROUPS: str = ""
    # Optional host folder exposed to the web UI's folder picker (set to the
    # mounted host home, e.g. /host/home/you or the same path as on the host).
    HOST_ROOT: str | None = None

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
