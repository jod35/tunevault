from pathlib import Path


def resolve_inside(path: str, root: str) -> Path | None:
    """Return the resolved path only when it stays inside ``root``."""
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(Path(root).resolve()):
        return None
    return resolved
