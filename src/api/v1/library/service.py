from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings as app_settings
from src.core.exceptions import InvalidRequestError
from src.lib.host_fs import (
    allowed_roots,
    available_roots,
    configured_host_root,
)
from src.lib.importer import ImportResult
from src.lib.paths import resolve_path

from .events import (
    new_refresh_id,
    publish_refresh,
    publish_refresh_failed,
    publish_refresh_started,
)
from .folders import (
    LibraryFolderEntry,
    LibraryFolderListingData,
    list_folders,
)
from .overview import LibraryOverviewData, build_library_overview
from .refresh import (
    InvalidMusicDirectory,
    RefreshInProgress,
    refresh_lock,
    resolve_directory,
    run_refresh_request,
)
from .repository import LibrarySettingsRepository

SOURCE_SAVED = "saved"
SOURCE_ENV = "env"


@dataclass(frozen=True)
class LibrarySettingsData:
    music_dir: str | None
    source: str | None
    exists: bool


@dataclass(frozen=True)
class LibraryRefreshData:
    result: ImportResult
    refresh_id: str
    watch_directory: str | None = None


class LibrarySettingsService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = LibrarySettingsRepository(session=session)

    async def get_saved_music_dir(self) -> str | None:
        return await self.repository.get_music_dir()

    async def save_music_dir(self, directory: str) -> str:
        normalized = str(await asyncio.to_thread(resolve_path, directory))
        await self.repository.set_music_dir(normalized)
        return normalized

    async def resolve_music_dir_with_source(
        self,
    ) -> tuple[str | None, str | None]:
        saved = await self.get_saved_music_dir()
        if saved:
            return saved, SOURCE_SAVED
        if app_settings.MUSIC_DIR:
            directory = str(
                await asyncio.to_thread(resolve_path, app_settings.MUSIC_DIR)
            )
            return directory, SOURCE_ENV
        return None, None

    async def resolve_music_dir(self) -> str | None:
        directory, _source = await self.resolve_music_dir_with_source()
        return directory


async def get_saved_music_dir(session: AsyncSession) -> str | None:
    return await LibrarySettingsService(session).get_saved_music_dir()


async def save_music_dir(session: AsyncSession, directory: str) -> str:
    return await LibrarySettingsService(session).save_music_dir(directory)


async def resolve_music_dir_with_source(
    session: AsyncSession,
) -> tuple[str | None, str | None]:
    """Return the active music directory and where it came from.

    A folder saved from the UI takes precedence over the optional ``MUSIC_DIR``
    environment variable.
    """
    return await LibrarySettingsService(session).resolve_music_dir_with_source()


async def resolve_music_dir(session: AsyncSession) -> str | None:
    return await LibrarySettingsService(session).resolve_music_dir()


class LibraryService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.settings = LibrarySettingsService(session)

    async def get_overview(self) -> LibraryOverviewData:
        return await build_library_overview(self.session)

    async def get_settings(self) -> LibrarySettingsData:
        directory, source = await self.settings.resolve_music_dir_with_source()
        exists = False
        if directory:
            exists = await asyncio.to_thread(Path(directory).is_dir)
        return LibrarySettingsData(
            music_dir=directory, source=source, exists=exists
        )

    async def _allowed_roots(self) -> list[Path] | None:
        active, _source = await self.settings.resolve_music_dir_with_source()
        return await asyncio.to_thread(allowed_roots, active)

    async def update_settings(self, directory: str) -> LibrarySettingsData:
        allowed = await self._allowed_roots()
        path = await resolve_directory(directory, allowed)
        saved = await self.settings.save_music_dir(str(path))
        await self.session.commit()
        exists = await asyncio.to_thread(Path(saved).is_dir)
        return LibrarySettingsData(
            music_dir=saved, source=SOURCE_SAVED, exists=exists
        )

    async def list_folders(
        self, path: str | None
    ) -> LibraryFolderListingData:
        active, source = await self.settings.resolve_music_dir_with_source()
        roots = await asyncio.to_thread(available_roots, active)
        allowed = await asyncio.to_thread(allowed_roots, active)
        host_root = await asyncio.to_thread(configured_host_root)
        root_entries = [
            LibraryFolderEntry(name=root.name, path=str(root.path))
            for root in (roots or [])
        ]
        return await list_folders(
            active=active,
            source=source,
            allowed=allowed,
            host_root=host_root,
            roots=root_entries,
            path=path,
        )

    async def refresh_library(
        self, directory: str | None = None, *, source: str = "manual"
    ) -> LibraryRefreshData:
        if refresh_lock.locked():
            raise RefreshInProgress("A library refresh is already in progress.")
        watch_directory: str | None = None
        async with refresh_lock:
            allowed = await self._allowed_roots()
            if directory is not None:
                path = await resolve_directory(directory, allowed)
                normalized = str(await asyncio.to_thread(resolve_path, path))
                previous, _previous_source = (
                    await self.settings.resolve_music_dir_with_source()
                )
                saved = await self.settings.save_music_dir(normalized)
                await self.session.commit()
                active = saved
                watch_directory = saved
                replace = previous is not None and previous != saved
            else:
                active, _active_source = (
                    await self.settings.resolve_music_dir_with_source()
                )
                if not active:
                    raise InvalidRequestError(
                        "No music folder configured. Choose a folder in Settings."
                    )
                replace = False
            refresh_id = new_refresh_id()
            publish_refresh_started(
                directory=active, source=source, refresh_id=refresh_id
            )
            try:
                result = await run_refresh_request(
                    active, allowed=allowed, replace=replace
                )
            except Exception as exc:
                publish_refresh_failed(
                    exc, directory=active, source=source, refresh_id=refresh_id
                )
                raise
        publish_refresh(
            result, directory=active, source=source, refresh_id=refresh_id
        )
        return LibraryRefreshData(
            result=result,
            refresh_id=refresh_id,
            watch_directory=watch_directory,
        )


__all__ = [
    "SOURCE_ENV",
    "SOURCE_SAVED",
    "InvalidMusicDirectory",
    "LibraryRefreshData",
    "LibraryService",
    "LibrarySettingsData",
    "LibrarySettingsService",
    "RefreshInProgress",
    "get_saved_music_dir",
    "resolve_music_dir",
    "resolve_music_dir_with_source",
    "save_music_dir",
]
