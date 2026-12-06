import logging

from src.config import settings
from src.lib.scanner import (
    load_metadata_into_file,
    recursively_scan_dir,
)


def scan_command():
    music_directory = settings.MUSIC_DIR
    output = settings.METADATA_FILE

    tracks = recursively_scan_dir(music_directory)
    success = load_metadata_into_file(
        tracks,
        output_path=output,  # type: ignore
    )

    if success:
        logging.info(f"Successfully exported library to {output}")
    else:
        logging.info("Failed to export music library!")
