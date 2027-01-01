from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path

from src.core.exceptions import (
    ForbiddenError,
    InvalidRequestError,
    ResourceNotFoundError,
)
from src.lib.host_fs import is_allowed
from src.lib.paths import is_within, resolve_path


@dataclass(frozen=True)
class LibraryFolderEntry:
    name: str
    path: str


@dataclass(frozen=True)
class LibraryFolderListingData:
    path: str
    parent: str | None
    directories: list[LibraryFolderEntry]
    roots: list[LibraryFolderEntry]


def default_folder(
    active: str | None,
    source: str | None,
    allowed: list[Path] | None,
    host_root: Path | None,
) -> Path:
    if active and Path(active).is_dir():
        active_path = resolve_path(active)
        if is_allowed(active_path, allowed) and (
            host_root is None
            or source == "saved"
            or is_within(active_path, host_root)
        ):
            return active_path
    if host_root is not None:
        return host_root
    return Path.home().resolve()


def ensure_folder(current: Path) -> None:
    if not current.exists():
        raise ResourceNotFoundError(f"Folder not found: {current}")
    if not current.is_dir():
        raise InvalidRequestError(f"Not a folder: {current}")


def list_directories(current: Path) -> list[LibraryFolderEntry]:
    try:
        entries = sorted(current.iterdir(), key=lambda entry: entry.name.casefold())
    except PermissionError as exc:
        raise ForbiddenError(f"Permission denied: {current}") from exc

    directories: list[LibraryFolderEntry] = []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            is_dir = entry.is_dir()
        except OSError:
            continue
        if is_dir:
            directories.append(
                LibraryFolderEntry(name=entry.name, path=str(entry))
            )
    return directories


async def list_folders(
    *,
    active: str | None,
    source: str | None,
    allowed: list[Path] | None,
    host_root: Path | None,
    roots: list[LibraryFolderEntry],
    path: str | None,
) -> LibraryFolderListingData:
    if path is not None and path.strip():
        try:
            current = await asyncio.to_thread(resolve_path, path)
        except (OSError, RuntimeError) as exc:
            raise InvalidRequestError(f"Invalid folder: {path}") from exc
        if not is_allowed(current, allowed):
            raise ForbiddenError("Folder is outside the available folders.")
    else:
        current = await asyncio.to_thread(
            default_folder, active, source, allowed, host_root
        )

    await asyncio.to_thread(ensure_folder, current)
    directories = await asyncio.to_thread(list_directories, current)

    if allowed is not None and current in allowed:
        parent = None
    else:
        parent = str(current.parent) if current.parent != current else None

    return LibraryFolderListingData(
        path=str(current),
        parent=parent,
        directories=directories,
        roots=roots,
    )
