# TuneVault

A local music library: scan audio files, store their metadata, and browse and
stream the collection through a FastAPI + Vue web UI.

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

## Setup

Install dependencies:

```bash
uv sync
```

Create a `.env` file from the example and set your paths:

```bash
cp .env.example .env
```

- `DB_URL` — required SQLAlchemy database URL (for example
  `sqlite+aiosqlite:///project.db`)
- `MUSIC_DIR` — required folder containing your audio files
- `ARTWORK_DIR` — optional folder for extracted album artwork (default `artwork`)

Supported audio formats are MP3, FLAC, and Ogg.

## Import your library

Scanning and importing is an explicit step:

```bash
uv run python -m src.cli import
```

To import a different folder:

```bash
uv run python -m src.cli import --directory /path/to/music
```

The import is idempotent: run it again after adding or retagging music and it
will update existing tracks instead of creating duplicates.

## Run the app

```bash
uv run fastapi dev
```

Open <http://127.0.0.1:8000>. Interactive API docs are available at
<http://127.0.0.1:8000/docs>.

## Tests and lint

```bash
uv run pytest
uv run ruff check .
```
