import os
from pathlib import Path


def resolve_path(path: str | Path) -> Path:
    """Expand ``~`` and resolve ``path`` to an absolute path."""
    return Path(path).expanduser().resolve()


def is_within(path: str | Path, root: str | Path) -> bool:
    """Return whether ``path`` is inside ``root`` without resolving symlinks."""
    try:
        return Path(os.path.abspath(path)).is_relative_to(
            Path(os.path.abspath(root))
        )
    except (OSError, ValueError):
        return False


def resolve_inside(path: str, root: str) -> Path | None:
    """Return the resolved path only when it stays inside ``root``."""
    resolved = resolve_path(path)
    if not is_within(resolved, resolve_path(root)):
        return None
    return resolved
