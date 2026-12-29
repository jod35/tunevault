<p align="center">
  <img src="src/web/static/favicon.svg" alt="TuneVault logo" width="96" height="96">
</p>

<h1 align="center">TuneVault</h1>

<p align="center">
  <strong>Your own private music streaming service - for the music you already own.</strong>
</p>

TuneVault turns a folder of music files into a beautiful, Spotify-style library
you can browse and stream from your browser. It reads the tags and embedded
artwork already in your files, keeps everything on your own machine, and runs
as a background service you start once. No accounts, no subscriptions, no
cloud, no uploading your library anywhere.

## What you get

- **A home dashboard for your collection** - total tracks, albums, artists and
  playtime, a rotating random album slider, recently added albums, your
  playlists, random album picks, and top genres, plus one-click buttons to play
  an album or shuffle the whole library.
- **A full music player** - play tracks, albums, artists, genres or playlists;
  build a queue; seek, skip and control volume; see what's playing in the bar
  at the bottom.
- **Synced lyrics** - click the song in the player to open a full-screen
  lyrics view. Timed lyrics embedded in your files are used as-is; when a file
  only has plain lyrics, TuneVault fetches synced lyrics from the free LRCLIB
  database and caches them locally. The current line highlights in real time
  while playing, and the full list stays clickable when paused.
- **Playlists that stay put** - create playlists, save the current queue as a
  playlist, add the queue or a single song to an existing playlist, reorder or
  remove tracks, rename or delete playlists. Everything is saved in the local
  database.
- **Smart artist and album handling** - combined artist tags like
  "Artist A feat. Artist B" or "Artist A & Artist B" are automatically split
  into separate artists with their own pages. Albums are grouped by their album
  artist, and re-importing cleans up duplicate or orphaned artists and albums.
  Bands with "&" in their name can be protected with a simple setting.
- **Browse your way** - list or card views on list pages (remembered across
  pages and reloads), plus search and filters while browsing songs, albums,
  artists and genres.
- **Eleven gorgeous themes**: eight paired light/dark families (Catppuccin,
  Tokyo Night, Dracula, Emerald, Sunset, Neon, Coffee and Nord) plus standalone
  Black, Autumn and Luxury palettes.
- **Works with a wide range of audio formats** - MP3, FLAC, WAV, AAC/M4A/M4B, Ogg Vorbis/Opus, AIFF, WMA, APE, WavPack, DSF/DFF, TAK, TTA, MPC, CAF and more. Formats browsers can play natively are served directly; incompatible codecs are transcoded to AAC/M4A by FFmpeg on first play and cached for instant replay and seeking. Ogg/Opus are normally transcoded for consistent cross-browser support, but fall back to direct playback when FFmpeg is unavailable. Embedded tags, cover art and lyrics are read across the common tag families, with FFmpeg used as a fallback.

## Screenshots

![TuneVault Home dashboard](docs/screenshots/home.png)

*Home: a quick overview of your library, recent additions, picks and top genres.*

![TuneVault Songs view](docs/screenshots/songs.png)

*Songs: browse, search and play your entire collection.*

![TuneVault lyrics view](docs/screenshots/lyrics.png)

*Lyrics: click the currently playing song to read embedded lyrics.*

![TuneVault Settings](docs/screenshots/settings.png)

*Settings: pick a theme and card size, or switch to the Library tab to choose your music folder and refresh your library.*

## Quick start (Docker - recommended)

You only need [Docker](https://docs.docker.com/get-docker/) with Compose v2.
Python, Node, and configuration files are all handled for you.

1. **Put your music in a folder.** By default TuneVault looks in `./music`
   inside this project folder. To use a folder elsewhere, point it there:

   ```bash
   TUNOVAULT_MUSIC_DIR=/path/to/your/music ./tunevault
   ```

2. **Start TuneVault:**

   ```bash
   ./tunevault
   ```

   The first run builds the Docker image (this takes a minute or two). After
   that TuneVault runs as a background service and automatically restarts if it
   crashes or your computer reboots. On native Windows PowerShell, run
   `docker compose up -d --build` instead (the `./tunevault` helper is a Bash
   script for Linux, macOS, WSL or Git Bash).

3. **Open <http://127.0.0.1:8000>** in your browser. The first time, choose a
   folder and import your music (see below).

No `.env` file or Python setup is needed. Your database and extracted artwork
are stored in `./data` so they survive restarts and updates.

### Picking a music folder from the web UI

Open **Settings → Library** and click **Choose folder**. Your home directory is
mounted read-only into the container at `/host-home`, so you can browse any
folder under your home folder (Music, Downloads, etc.) right from the picker,
just like a normal desktop app. Use the **Home** and **Mounted library** buttons
to jump between your home folder and the `/music` mount.

Click **Import this folder** to scan it. Importing a different folder replaces
the library with that folder's contents. After that, **Refresh library** rescans
the saved folder to pick up new, changed or removed files. Re-importing is safe:
existing tracks are updated instead of duplicated.

The server also watches the music folder automatically: adding, retagging, or
removing audio files triggers the same refresh in the background, so you
rarely need the button. Open pages update live via a Server-Sent Events
stream (`/library/events`) when a refresh completes. Set
`WATCH_MUSIC_DIR=false` to disable the watcher.

- To expose a different host folder instead of your home folder, set
  `TUNOVAULT_HOST_HOME=/path/on/host` (Windows paths such as
  `C:\Users\you` work too). It is mounted read-only at `/host-home` and used as
  the folder picker's root; override the container path with
  `TUNOVAULT_HOST_MOUNT` if needed.
- To use a music library on an external drive, point `TUNOVAULT_MUSIC_DIR` at
  it, for example `TUNOVAULT_MUSIC_DIR=D:\Music` on Windows or
  `TUNOVAULT_MUSIC_DIR=/media/you/ExternalDrive` on Linux.
- The folder picker displays container paths such as `/host-home/Music` rather
  than the host path. After upgrading from the old same-path mount, re-import
  your folder from the picker if your saved library path is stale.

### Already have a TuneVault library?

Copy your existing `project.db` and `artwork/` folder into `./data` before
starting the container, and your tracks, playlists and artwork will be there.

After upgrading TuneVault, click **Settings → Library → Refresh library** (or
re-run the importer) to pick up files with newly supported extensions. Existing
unchanged files are not discovered by the filesystem watcher automatically, so
an explicit refresh is needed for formats that were previously ignored.

### Managing the service

| Command | What it does |
| --- | --- |
| `./tunevault` | Build (if needed) and start TuneVault in the background |
| `./tunevault logs` | Follow the app logs live |
| `./tunevault status` | Show whether the container is running |
| `./tunevault restart` | Restart the service |
| `./tunevault stop` | Stop the service (your data is kept) |
| `./tunevault down` | Stop and remove the container (your data is kept) |
| `./tunevault import --directory /music` | Run the music importer inside the container |

Handy environment variables:

- `TUNOVAULT_MUSIC_DIR` - host folder mounted at `/music` in the container
  (default: `./music`).
- `TUNOVAULT_HOST_HOME` - host folder exposed to the web UI folder picker
  (default: `$HOME`, then `%USERPROFILE%`).
- `TUNOVAULT_HOST_MOUNT` - container path where `TUNOVAULT_HOST_HOME` is
  mounted (default: `/host-home`).
- `TUNOVAULT_PORT` - port to serve on, bound to `127.0.0.1` only
  (default: `8000`).

## Using TuneVault

- **Home** gives you the big picture of your collection and quick ways to start
  playing.
- **Songs**, **Albums**, **Artists**, **Genres** and **Playlists** in the
  sidebar take you to the full library. Each supports search/filtering and can
  switch between list and card layouts.
- **Queue** (right-hand panel) shows what's coming up next. Use **+** to save
  the current queue as a new playlist or add it to an existing one.
- **Adding a single song to a playlist**: use the playlist picker on any track
  row.
- **Lyrics**: click the currently playing track in the bottom player.
- **Themes**: open **Settings** to choose a theme family, and use the moon/sun
  toggle at the top of the sidebar to switch dark/light mode. Your choice is
  remembered and applied instantly on reload.
- **Refreshing**: adding, retagging, or removing audio files in the music
  folder refreshes the library automatically. You can also open
  **Settings → Library** and click **Refresh library** (or re-run the importer).
  Refresh after upgrading to discover files in newly supported audio formats.

## How it works

TuneVault is a small self-hosted web app made of a few well-known pieces:

- **Backend:** [FastAPI](https://fastapi.tiangolo.com/) (Python) serves the web
  UI, a JSON API and audio streaming. Interactive API docs are available at
  `/docs` while the app is running.
- **Database:** SQLite - a single local file (`project.db` in the repo, or
  `/data/project.db` in Docker) stores tracks, albums, artists, genres,
  playlists and settings. No database server to manage.
- **Frontend:** [Vue 3](https://vuejs.org/) and
  [Tailwind CSS](https://tailwindcss.com/) + [daisyUI](https://daisyui.com/)
  in a single page served by the backend. The compiled stylesheet is committed,
  so running the app does not need Node.js.
- **Docker:** the container packages the Python app and serves it with a
  production web server, restarted automatically by Docker.

### Configuration (`.env` or environment variables)

When running with Docker the defaults below already work. These variables are
mainly useful for local development or customization:

| Variable | What it does |
| --- | --- |
| `DB_URL` | Database connection string, e.g. `sqlite+aiosqlite:///project.db` |
| `MUSIC_DIR` | Optional default music folder. A folder chosen in the web UI overrides it. |
| `ARTWORK_DIR` | Where extracted album artwork is stored (default `artwork`) |
| `LYRICS_CACHE_DIR` | Where synced lyrics fetched from LRCLIB are cached (default `lyrics_cache`) |
| `TRANSCODE_CACHE_DIR` | Where browser-incompatible audio is transcoded and cached (default `transcoded_cache`) |
| `TRANSCODE_BITRATE` | AAC bitrate for transcoded playback (default `256k`) |
| `TRANSCODE_MAX_CONCURRENCY` | Maximum simultaneous FFmpeg transcodes (default `2`) |
| `TRANSCODE_CACHE_MAX_BYTES` | Optional transcode cache size cap in bytes; `0` means unlimited (default `0`) |
| `TRANSCODE_TIMEOUT_SECONDS` | Maximum time to wait for a single transcode (default `1800`) |
| `FETCH_SYNCED_LYRICS` | Set to `false` to disable the LRCLIB lookup and only use lyrics embedded in files (default `true`) |
| `ARTIST_GROUPS` | Semicolon-separated band names that should never be split on "&", e.g. `ARTIST_GROUPS="Above & Beyond;Bob Marley & The Wailers"` |
| `HOST_ROOT` | Folder the web UI folder picker is limited to (set automatically in Docker) |
| `WATCH_MUSIC_DIR` | Set to `false` to disable automatically refreshing when audio files change in the music folder (default `true`). |

## Troubleshooting

- **"Docker daemon is not running"** - start Docker (for example
  `sudo systemctl start docker`) and run `./tunevault` again.
- **Port 8000 is already in use** - pick another port:
  `TUNOVAULT_PORT=8080 ./tunevault`, then open <http://127.0.0.1:8080>.
- **My music folder isn't visible in the picker** - if it's outside your home
  folder, add a same-path read-only bind mount to `docker-compose.yml` as shown
  above.
- **The picker has no folders** - the mounted folder may be empty or not
  readable. Check the path and run `./tunevault logs` for details.
- **Something looks stuck** - run `./tunevault logs`, then
  `./tunevault restart`. Your library and playlists live in `./data` and are
  not affected by restarts.

## For developers

### Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)
- `ffmpeg` and `ffprobe` for broad format detection and on-demand transcoding
  (already included in the Docker image). Without them, MP3, FLAC, WAV and
  AAC/M4A still stream directly, and Ogg/Opus fall back to direct playback, but
  other incompatible formats cannot be prepared.
- Node.js 20+ (only needed when rebuilding the frontend stylesheet)

### Setup

```bash
uv sync
cp .env.example .env
```

Edit `.env` and set at least `DB_URL` (for example
`DB_URL=sqlite+aiosqlite:///project.db`). Optionally add `MUSIC_DIR`,
`ARTWORK_DIR` and `ARTIST_GROUPS` as described above.

### Run locally

```bash
uv run fastapi dev
```

Open <http://127.0.0.1:8000>. API docs are at
<http://127.0.0.1:8000/docs>.

### Import from the command line

Scanning and importing is an explicit step. Without `--directory` the CLI uses
the folder saved from the web UI, then falls back to `MUSIC_DIR`:

```bash
uv run python -m src.cli import
uv run python -m src.cli import --directory /path/to/music
```

### Tests and lint

```bash
uv run pytest
uv run ruff check .
```

### Frontend styles

The UI uses Tailwind CSS v4 and daisyUI v5. The compiled stylesheet is committed
at `src/web/static/styles.css`, so running the app only needs Python. Node is
only required when changing styles:

```bash
npm install
npm run dev:css    # rebuild on change
npm run build:css  # one-off minified build
```

The source lives in `src/web/styles/tailwind.css`. Commit the rebuilt
`styles.css` alongside source changes.

### Themes

The eight theme families are defined in `src/web/static/app.js` (`THEMES`) and
applied before first paint via `src/web/templates/base.html`, so reloads never
flash the default palette.

- Catppuccin - Mocha / Latte (default: Mocha)
- Tokyo Night - Night / Day
- Dracula - Dracula / Alucard
- Emerald - forest / emerald
- Sunset - sunset / autumn
- Neon - synthwave / cupcake
- Coffee - coffee / caramellatte
- Nord - night / nord

Catppuccin, Tokyo Night and Dracula are custom palettes defined in
`src/web/styles/tailwind.css`; the others pair built-in daisyUI themes enabled
in the same file. To add a theme:

1. For a custom palette, add `@plugin "daisyui/theme"` blocks in
   `tailwind.css`; for built-in themes, add their IDs to the `themes:` list.
2. Add the family to `THEMES` in `src/web/static/app.js`.
3. Add the family to the pre-paint map in `src/web/templates/base.html`.
4. Run `npm run build:css` and commit the generated stylesheet.

### Project layout

- `src/api/v1/` - FastAPI routes, models, schemas, services and repositories
  (tracks, albums, artists, genres, playlists, library settings)
- `src/lib/` - music scanner, importer, lyrics extraction, artist/genre credit
  parsing, filesystem helpers
- `src/web/` - HTML templates, Vue app, styles and compiled assets
- `src/cli.py` - command-line importer (`python -m src.cli import`)
- `src/config.py` - settings loaded from environment / `.env`
- `Dockerfile`, `docker-compose.yml`, `tunevault` - Docker service setup
- `tests/` - pytest suite
