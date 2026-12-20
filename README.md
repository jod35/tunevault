# TuneVault

A local music library: scan audio files, store their metadata, and browse and
stream the collection through a FastAPI + Vue web UI.

Opening the app lands on **Home**, a Spotify-style overview of the collection:
total tracks/albums/artists/playtime, recently added albums, your playlists,
random album picks, top artists, and genres, plus buttons to play the featured
album or shuffle the whole library. The full track list lives under **Songs**
(`#/songs`).

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- Node.js 20+ (only for rebuilding the frontend stylesheet)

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
- `MUSIC_DIR` — optional default folder containing your audio files. You can
  choose a folder in the web UI under **Settings → Library**, which overrides
  this value.
- `ARTWORK_DIR` — optional folder for extracted album artwork (default `artwork`)
- `ARTIST_GROUPS` — optional semicolon-separated artist names that should never
  be split into separate artists (e.g. bands whose name contains "&"):
  `ARTIST_GROUPS="Above & Beyond;Bob Marley & The Wailers"`

Supported audio formats are MP3, FLAC, and Ogg.

Click the currently playing song in the player to open a lyrics modal. Lyrics are
read on demand from the audio file's embedded tags (ID3 `USLT`/`SYLT` frames for
MP3, and `lyrics`/`unsyncedlyrics` for FLAC/Ogg), so no separate data entry is
needed — tracks without embedded lyrics show a "No lyrics available" state.

The importer automatically splits combined artist tags (e.g. "Artist A feat.
Artist B" or "Artist A & Artist B") into separate artists with their own
pages, groups albums by the primary album artist, and cleans up merged/duplicate
artists and albums on re-import.

Playlists let you save queues of tracks for later. Create empty playlists, save
the current playback queue as a playlist (use the "+" button in the Queue
panel), add the queue to an existing playlist, add a single track from any
track row by choosing a playlist from the picker, reorder or remove tracks, and
rename or delete playlists. Playlists are persistent and stored in the
database; they are only removed when you delete them.

List pages can switch between the table view and a card grid using the
List/Cards toggle next to each list. The choice is global and remembered across
pages and reloads.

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
will update existing tracks instead of creating duplicates. You can also pick
your music folder in the web UI: open **Settings → Library**, click **Choose
folder**, browse to the folder on the machine running TuneVault, and click
**Import this folder**. The chosen folder is saved in the database, and
importing a different folder replaces the library with that folder's contents.
After that, **Refresh library** rescans the saved folder to pick up changes.

When importing without `--directory`, the CLI uses the folder saved from the web
UI, then falls back to `MUSIC_DIR` if no folder has been selected.

## Themes

The web UI ships with eight theme families, each with a dark and light variant:

- Catppuccin — Mocha / Latte (default: Mocha)
- Tokyo Night — Night / Day
- Dracula — Dracula / Alucard
- Emerald — forest (dark) / emerald (light)
- Sunset — sunset (dark) / autumn (light)
- Neon — synthwave (dark) / cupcake (light)
- Coffee — coffee (dark) / caramellatte (light)
- Nord — night (dark) / nord (light)

Open **Settings** at the bottom of the sidebar to choose a theme family. A
compact dark/light toggle at the top of the sidebar switches the current
family's variant. The selection is stored in `localStorage` and applied before
the page paints, so reloads don't flash the default palette.

Catppuccin, Tokyo Night, and Dracula are custom palettes defined in
`src/web/styles/tailwind.css`. The other families pair built-in daisyUI themes
enabled in the same file.

To add another theme:

1. For a custom palette, add `@plugin "daisyui/theme"` blocks in
   `tailwind.css`; for built-in themes, add their IDs to the `themes:` list.
2. Add the family to `THEMES` in `src/web/static/app.js`.
3. Add the family to the pre-paint map in `src/web/templates/base.html`.
4. Run `npm run build:css` and commit the generated stylesheet.

## Frontend styles

The UI uses [Tailwind CSS](https://tailwindcss.com/) v4 and
[daisyUI](https://daisyui.com/) v5. The compiled stylesheet is committed at
`src/web/static/styles.css`, so running the app only requires Python. Node is
needed only when changing styles:

```bash
npm install
npm run dev:css    # rebuild on change
npm run build:css  # one-off minified build
```

The source lives in `src/web/styles/tailwind.css`. Compiled CSS must be
committed alongside source changes.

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
