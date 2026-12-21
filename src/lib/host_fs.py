"""Helpers for exposing host folders to the folder picker when running in Docker.

Inside the container the host's folder is bind-mounted at the same absolute
path (for example ``/home/you:/home/you:ro``) and ``HOST_ROOT`` is set to that
path. All paths then look identical to the host, so no translation is needed;
we only confine browsing and folder selection to the exposed roots.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.core.config import settings


@dataclass(frozen=True)
class FolderRoot:
    name: str
    path: Path


def configured_host_root() -> Path | None:
    """Return the configured host root when ``HOST_ROOT`` is set."""
    raw = (settings.HOST_ROOT or "").strip()
    if not raw:
        return None
    try:
        return Path(raw).expanduser().resolve()
    except (OSError, RuntimeError):
        return None


def is_within(path: Path, root: Path) -> bool:
    return path.is_relative_to(root)


def available_roots(active: str | None) -> list[FolderRoot] | None:
    """Return the selectable roots, or ``None`` when browsing is unrestricted.

    When ``HOST_ROOT`` is unset (running locally with ``uv``) the folder picker
    keeps its original behaviour of browsing the whole filesystem. When it is
    set, browsing is limited to the host root plus the active library folder if
    it lives outside the root (for example the ``/music`` bind mount).
    """
    host_root = configured_host_root()
    if host_root is None:
        return None
    roots = [FolderRoot(name="Home", path=host_root)]
    if active:
        try:
            active_path = Path(active).expanduser().resolve()
        except (OSError, RuntimeError):
            active_path = None
        if (
            active_path is not None
            and active_path.is_dir()
            and not is_within(active_path, host_root)
            and active_path != host_root
        ):
            roots.append(FolderRoot(name="Mounted library", path=active_path))
    return roots


def allowed_roots(active: str | None) -> list[Path] | None:
    roots = available_roots(active)
    if roots is None:
        return None
    return [root.path for root in roots]


def is_allowed(path: Path, allowed: list[Path] | None) -> bool:
    if allowed is None:
        return True
    return any(is_within(path, root) for root in allowed)
