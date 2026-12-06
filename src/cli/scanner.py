import json
import os

from mutagen import File

from src.config import settings

music_dir = settings.MUSIC_DIR


def extract_metadata_from_file(filepath: str) -> dict | None:
    metadata = File(filepath)

    data_dict = {
        "artist": metadata.get("TPE1").text[0] if metadata.get("TPE1") else None,
        "album": metadata.get("TALB").text[0] if metadata.get("TALB") else None,
        "genre": metadata.get("TCON").text[0] if metadata.get("TCON") else None,
        "title": metadata.get("TIT2").text[0] if metadata.get("TIT2") else None,
        "tracknumber": metadata.get("TRCK").text[0] if metadata.get("TRCK") else None,
        "publisher": metadata.get("TPUB").text[0] if metadata.get("TPUB") else None,
        "copyright": metadata.get("TCOP").text[0] if metadata.get("TCOP") else None,
        "release_date": (
            str(metadata.get("TDRC").text[0]) if metadata.get("TDRC") else None
        ),
        "filepath": filepath,
        "album_cover": metadata.get("APIC"),
    }

    return data_dict


def recursively_scan_dir(dir: str) -> list:
    """
    Recurively scan a folder, extract audio metadata from mp3 files
    """
    tracks = []
    for root, dirs, files in os.walk(dir):
        for f in files:
            filepath = os.path.join(root, f)

            if filepath.endswith((".mp3", ".flac", ".ogg")):
                metadata = extract_metadata_from_file(filepath)
                tracks.append(metadata)

    return tracks


def load_metadata_into_file(track_metadata: list, output_dir: str) -> bool:
    all_meta = {
        "music_folder": music_dir,
        "tracks": track_metadata,
        "total_tracks": len(track_metadata),
    }

    with open(output_dir, "w", encoding="utf-8") as f:
        try:
            json.dump(all_meta, f, indent=4)
            return True

        except (TypeError, OSError, ValueError) as e:  # ignore
            print(e)
            return False
