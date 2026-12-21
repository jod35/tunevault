import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from src.api.v1.library.service import resolve_music_dir
from src.db.setup import sqlal_config
from src.lib.importer import ImportResult, run_importer


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tunevault",
        description="TuneVault music library tools.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    import_parser = subparsers.add_parser(
        "import",
        help="Scan the music directory and import it into the database.",
    )
    import_parser.add_argument(
        "--directory",
        default=None,
        help=(
            "Music directory to scan (defaults to the folder saved in Settings, "
            "then MUSIC_DIR)."
        ),
    )
    return parser


async def _resolve_saved_directory() -> str | None:
    await sqlal_config.create_all_metadata()
    session_maker = sqlal_config.create_session_maker()
    async with session_maker() as session:
        return await resolve_music_dir(session)


async def _import_library(directory: str) -> ImportResult:
    await sqlal_config.create_all_metadata()
    return await run_importer(directory=directory)


def _print_result(result: ImportResult) -> None:
    print(f"Scanned {result.tracks_scanned} tracks")
    print(
        f"Tracks: {result.tracks_created} created, {result.tracks_updated} updated, "
        f"{result.tracks_deleted} deleted"
    )
    print(
        f"Created: {result.albums_created} albums, "
        f"{result.artists_created} artists, {result.genres_created} genres"
    )
    if result.albums_deleted:
        print(f"Cleaned up {result.albums_deleted} empty albums")
    if result.artists_deleted:
        print(f"Cleaned up {result.artists_deleted} orphaned artists")
    if result.genres_deleted:
        print(f"Cleaned up {result.genres_deleted} orphaned genres")
    print(f"Associations: {result.associations_created} created")


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    directory = args.directory
    if directory is None:
        directory = asyncio.run(_resolve_saved_directory())
    if not directory:
        parser.error(
            "no music directory configured: pass --directory, set MUSIC_DIR, "
            "or choose a folder in Settings"
        )
    if not Path(directory).is_dir():
        parser.error(f"music directory not found: {directory}")

    result = asyncio.run(_import_library(directory))
    _print_result(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
