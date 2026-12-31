import pytest


@pytest.mark.asyncio
async def test_home_renders_template(client):
    response = await client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert 'id="app"' in response.text
    assert "TuneVault" in response.text
    assert "/static/lucide.min.js" in response.text
    assert "/static/app.js" in response.text
    assert 'rel="icon"' in response.text
    assert "/static/favicon.svg" in response.text
    assert response.text.index("/static/lucide.min.js") < response.text.index(
        "/static/app.js"
    )
    # Lucide icon components replace the old emoji/glyph icons.
    assert '<lucide-icon name="audio-lines"' in response.text
    assert '<lucide-icon name="music">' in response.text
    for glyph in ("🎵", "🏠", "💿", "🎼", "📃", "🔀", "⏮", "⏭", "🔊", "▶", "⏸", "‹", "›", "←"):
        assert glyph not in response.text
    # Sidebar order: Home, Songs, Albums, Artists, Genres, Playlists.
    assert response.text.index("goHome()") < response.text.index("goSongs()")
    assert response.text.index("goSongs()") < response.text.index("goAlbums()")
    assert response.text.index("goAlbums()") < response.text.index("goArtists()")
    assert response.text.index("goArtists()") < response.text.index("goGenres()")
    assert response.text.index("goGenres()") < response.text.index("goPlaylists()")
    assert "All Tracks" not in response.text
    # Home / mainstage page with a hero summary and collection shelves.
    assert 'class="home-page"' in response.text
    assert 'class="home-hero"' in response.text
    assert "greeting()" in response.text
    assert "Your collection" not in response.text
    assert "homeOverview.counts.tracks" in response.text
    assert "formatLibraryDuration(homeOverview.counts.total_duration)" in response.text
    assert "playAlbum(homeSlideAlbum.id)" in response.text
    assert "Featured album" not in response.text
    assert 'class="home-hero-art home-hero-slider"' in response.text
    assert 'class="home-slider-dots"' in response.text
    assert 'class="home-slider-dot"' in response.text
    assert 'name="home-slide"' in response.text
    assert "setHomeSlide(index)" in response.text
    assert "shuffleAll()" in response.text
    assert 'class="home-quick-grid"' in response.text
    assert 'class="home-shelf"' in response.text
    assert 'class="home-section"' in response.text
    assert 'class="home-see-all"' in response.text
    assert "Recently added" in response.text
    assert "Your playlists" in response.text
    assert "Album picks" in response.text
    assert "Artists in your vault" not in response.text
    assert "homeOverview.top_artists" not in response.text
    assert "Browse genres" in response.text
    assert "Your vault is empty" in response.text
    assert "Choose music folder" in response.text

    recent_section = response.text.split('aria-labelledby="home-recent-title"')[1].split(
        "</section>"
    )[0]
    assert 'class="home-shelf"' in recent_section
    assert 'class="album-card"' in recent_section
    assert 'class="home-quick-tile"' not in recent_section

    picks_section = response.text.split('aria-labelledby="home-picks-title"')[1].split(
        "</section>"
    )[0]
    assert 'class="home-shelf"' in picks_section
    assert "albumByline(al)" in picks_section
    assert "releaseLabel(al)" not in picks_section
    assert "countLabel(al.track_count" not in picks_section

    genres_section = response.text.split('aria-labelledby="home-genres-title"')[1].split(
        "</section>"
    )[0]
    assert 'class="home-quick-grid"' in genres_section
    assert 'class="home-quick-tile"' in genres_section
    assert 'class="genre-chip"' not in genres_section
    assert "countLabel(g.track_count, 'track')" in genres_section
    assert "goSongs()" in response.text
    assert ":class=\"{ active: view.kind === 'songs' }\"" in response.text
    assert "v-if=\"view.kind === 'welcome'\"" in response.text
    assert "v-else-if=\"view.kind === 'songs'\"" in response.text
    # Sidebar nav + always-visible player with empty state.
    assert 'class="sidebar"' in response.text
    assert 'class="player"' in response.text
    assert "Nothing playing" in response.text
    assert '@error="onAudioError"' in response.text
    # Album grid + queue panel present. Main cards show cover, title, artist.
    assert 'class="album-grid"' in response.text
    assert "artistsOf(al) || 'Various artists'" in response.text
    assert 'class="album-artist"' in response.text
    assert 'class="queue"' in response.text
    # Artists column headers present in track tables.
    assert "<th>Artists</th>" in response.text
    # Genres section present; every track list shows file type.
    assert 'class="genre-grid"' in response.text
    assert ">Genres</h2>" in response.text
    assert response.text.count("<th>File type</th>") == 5
    assert response.text.count("formatFileType(t.format)") == 5
    assert "bitrate" not in response.text.lower()
    # Shuffle control present in the player.
    assert "toggleShuffle()" in response.text
    assert 'class="shuffle"' in response.text
    # Album artwork thumbnails in every track list, the queue, player, and
    # home shelves.
    # (6 track lists: Songs, Artist detail, Album detail, Genre,
    #  Playlist list, Playlist detail)
    assert response.text.count('class="track-title"') == 6
    assert response.text.count('class="track-cover"') == 6
    assert 'class="queue-cover"' in response.text
    assert 'class="queue-playing"' in response.text
    assert 'class="player-cover"' in response.text
    # Lyric modal + player + queue + 6 track lists + playlist header cover,
    # plus the playlist card, home hero slider, and home playlist cards.
    assert response.text.count('@error="onArtworkError"') == 12
    # Clickable player opens the lyric modal.
    assert 'class="p-now"' in response.text
    assert "openLyrics()" in response.text
    assert 'class="lyrics-backdrop"' in response.text
    assert 'class="lyrics-modal"' in response.text
    assert 'class="lyrics-head"' in response.text
    assert 'class="lyrics-album"' in response.text
    assert 'class="lyrics-scroll"' in response.text
    assert 'ref="lyricsBody"' in response.text
    assert 'class="lyric-line"' in response.text
    assert 'class="lyrics-now"' in response.text
    assert 'class="lyrics-context"' in response.text
    assert 'class="lyrics-context-line lyrics-before far"' in response.text
    assert 'class="lyrics-context-line lyrics-after near"' in response.text
    assert "lyricsSynced && lyricsLines.length" in response.text
    assert "lyricsNowPlaying" in response.text
    assert "currentLyricLine.text" in response.text
    assert "lyricsBeforeSlots" in response.text
    assert "lyricsAfterSlots" in response.text
    assert "seekToLyric(line)" in response.text
    assert "No lyrics available for this track." in response.text
    # Artists navigation, grid, detail view, and linked artist names.
    assert "goArtists()" in response.text
    assert 'class="artist-grid"' in response.text
    assert 'class="artist-head"' in response.text
    assert response.text.count('class="artist-link"') == 5
    # Album names are links in the artist detail, Home, Genre, and Playlist track tables.
    assert response.text.count('@click.prevent.stop="openAlbum(t.album.id)"') == 4
    # Page-size selector appears in every paginated list (tracks, albums, artists, genre).
    assert response.text.count('class="page-size"') == 4
    assert "setPageSize($event.target.value)" in response.text
    # Alphabet filter menu sits on the tracks, albums, and artists pages.
    assert response.text.count('class="alphabet-filter"') == 3
    assert response.text.count('class="alpha-btn"') >= 3
    assert "setLetter('tracks'," in response.text
    assert "setLetter('albums'," in response.text
    assert "setLetter('artists'," in response.text
    # The Songs layout toggle sits in the A-Z filter row, right-aligned.
    home_section = response.text.split("<!-- SONGS -->")[1].split(
        "<!-- ALBUMS GRID -->"
    )[0]
    assert 'class="filter-row"' in home_section
    assert home_section.index('class="alphabet-filter"') < home_section.index(
        "<view-toggle"
    )
    # Every search bar renders through the clearable search-field component.
    assert response.text.count("<search-field") == 4
    assert response.text.count("@search=") == 4
    # Search and filter controls sit in a sticky wrapper on tracks, albums,
    # artists, and genre pages.
    assert response.text.count('class="sticky-controls"') == 4
    # Track numbers appear only in the album detail table.
    assert response.text.count("<th>#</th>") == 1
    # Album detail banner shows year, release type, and track count.
    assert "albumFileType" not in response.text
    assert "releaseYear(albumDetail)" in response.text
    assert "releaseLabel(albumDetail)" in response.text
    assert "countLabel(albumDetail.tracks.length, 'track')" in response.text
    # Track lists show track lengths, and the album banner shows total time.
    assert response.text.count("<th>Time</th>") == 5
    assert response.text.count(':show-duration="true"') == 5
    assert (
        response.text.count("t.duration != null ? formatTime(Number(t.duration))")
        == 5
    )
    assert "formatLibraryDuration(albumDetail.total_duration)" in response.text
    assert "albumDetail.total_duration > 0" in response.text
    # Multi-disc albums group tracks under per-disc headings.
    assert 'class="album-discs"' in response.text
    assert 'v-for="group in albumDiscGroups"' in response.text
    assert "albumHasMultipleDiscs" in response.text
    assert 'class="album-disc-title"' in response.text
    assert "Disc [[ group.number ]]" in response.text
    assert 'v-for="t in group.tracks"' in response.text
    assert 'playTrack(t, albumDetail.tracks)' in response.text
    # Enqueue controls are present on every track row.
    assert response.text.count('class="enqueue-btn"') == 5
    assert "enqueue(t)" in response.text
    # Single-track playlist controls are present on every track row.
    assert response.text.count('class="playlist-add-btn"') == 5
    assert "openAddToPlaylist(t)" in response.text
    assert "Add to playlist" in response.text
    assert 'class="playlist-picker"' in response.text
    # Playlist views, queue save, and modal are present.
    assert "<th>Description</th>" in response.text
    assert 'class="playlist-head"' in response.text
    assert "openCreatePlaylist()" in response.text
    assert "saveCurrentQueue()" in response.text
    assert 'class="queue-save"' in response.text
    assert 'class="playlist-modal"' in response.text
    # Queue saving supports both new and existing playlists.
    assert 'class="queue-save-target"' in response.text
    assert 'v-model="playlistModalSaveTarget"' in response.text
    assert 'v-model="playlistModalTargetId"' in response.text
    assert "Existing playlist" in response.text
    assert "queue-save-target-option" in response.text
    # Playlists list supports both table and card layouts.
    assert 'class="playlist-grid"' in response.text
    assert 'class="playlist-card"' in response.text
    assert "openPlaylist(pl.id)" in response.text
    # Every list page has a list/card layout toggle.
    assert response.text.count("<view-toggle") == 6
    assert 'v-model="layoutModel"' in response.text
    assert response.text.count('class="track-grid"') == 5
    assert response.text.count("<track-card") == 5
    # Card view keeps the playlist reorder/remove actions.
    assert "reorderable" in response.text
    assert "@remove=\"removeTrackFromPlaylist(t)\"" in response.text
    # Queue reflects the shuffled order.
    assert "queueTracks" in response.text
    # Top mode toggle, Settings page, and theme grid are present.
    assert 'class="sidebar-head"' in response.text
    assert 'class="mode-toggle"' in response.text
    assert "setThemeMode('dark')" in response.text
    assert "setThemeMode('light')" in response.text
    assert "goSettings()" in response.text
    assert 'class="settings-page"' in response.text
    assert 'class="settings-card"' in response.text
    assert 'class="theme-mode-toggle"' in response.text
    assert 'class="theme-grid"' in response.text
    assert 'class="theme-card"' in response.text
    assert "setTheme(t.id)" in response.text
    assert 'data-theme="catppuccin-dark"' in response.text
    assert 'black: { dark: "black", light: "black" }' in response.text
    assert 'autumn: { dark: "autumn", light: "autumn" }' in response.text
    assert 'luxury: { dark: "luxury", light: "luxury" }' in response.text
    assert "themeFixedMode" in response.text
    assert "tunevault.theme" in response.text
    assert "tunevault.mode" in response.text
    # Appearance card-size slider controls the global grid density.
    assert 'class="card-size-setting"' in response.text
    assert 'class="card-size-control"' in response.text
    assert 'id="card-columns-slider"' in response.text
    assert ':value="cardColumnsIndex"' in response.text
    assert '@input="setCardColumnsIndex($event.target.value)"' in response.text
    assert "[[ cardColumns ]] per row" in response.text
    assert "tunevault.cardColumns" in response.text
    # Settings uses tabs for themes and library controls.
    assert 'class="settings-tabs"' in response.text
    assert 'role="tablist"' in response.text
    assert 'class="settings-tab"' in response.text
    assert "setSettingsTab('themes')" in response.text
    assert "setSettingsTab('library')" in response.text
    assert 'id="settings-panel-themes"' in response.text
    assert 'id="settings-panel-library"' in response.text
    assert "<h3>Library</h3>" in response.text
    assert "refreshLibrary()" in response.text
    assert 'class="primary-btn refresh-library-btn"' in response.text
    assert "refreshSummary(refreshResult)" in response.text
    assert "Refreshing…" in response.text
    # Settings folder selection UI and picker modal.
    assert 'class="folder-choose-btn"' in response.text
    assert "openFolderPicker()" in response.text
    assert "Choose folder" in response.text
    assert 'class="library-folder-summary"' in response.text
    assert "From MUSIC_DIR" in response.text
    assert 'class="playlist-modal folder-modal"' in response.text
    assert 'class="folder-path-form"' in response.text
    assert "goToFolderPath()" in response.text
    assert 'class="folder-browser"' in response.text
    assert 'class="folder-list"' in response.text
    assert 'class="folder-entry"' in response.text
    assert "openFolder(dir.path)" in response.text
    assert "importSelectedFolder()" in response.text
    assert "Import this folder" in response.text
    assert "folderPickerOpen" in response.text
    assert (
        ':disabled="!folderBrowser.path || folderPickerLoading || refreshing"'
        in response.text
    )
    assert "/static/styles.css?v=21" in response.text
    assert "/static/app.js?v=23" in response.text
    assert 'class="sidebar-head-actions"' in response.text
    assert 'class="library-sync"' in response.text
    assert "libraryRefreshFlash" in response.text
    assert "libraryRefreshing" in response.text
    # Tables use .data-grid, not .grid, which would collide with Tailwind's
    # display:grid utility and break table layout.
    assert 'class="data-grid"' in response.text
    assert 'class="grid"' not in response.text


@pytest.mark.asyncio
async def test_app_js_has_artwork_helpers(client):
    response = await client.get("/static/app.js")
    assert response.status_code == 200
    body = response.text
    assert "const FALLBACK_ARTWORK" in body
    assert "albumArtwork(track) {" in body
    assert "onArtworkError(event) {" in body
    assert "track.album_id || (track.album && track.album.id)" in body
    # Album detail tracks get album metadata for covers and the queue.
    assert "album_id: album.id" in body
    # Shuffle keeps the current track first; queue tracks the shuffled order.
    assert "shuffleAround" in body
    assert "queueTracks" in body
    assert "isQueued" in body
    assert "enqueue(track) {" in body
    # Playlist helpers.
    assert 'playlists: "/playlists"' in body
    assert "loadPlaylistDetail(id) {" in body
    assert "openPlaylist(id) {" in body
    assert "saveCurrentQueue() {" in body
    assert "submitSaveQueue() {" in body
    assert "addQueueToCurrentPlaylist() {" in body
    assert "playlistModalSaveTarget" in body
    assert "playlistModalTargetId" in body
    assert "Choose an existing playlist." in body
    assert "playlistModalSavingLabel() {" in body
    assert 'this.playlistModalSaveTarget === "existing"' in body
    assert "removeTrackFromPlaylist(track) {" in body
    assert "moveTrackInPlaylist(track, direction) {" in body
    assert "openDeletePlaylist(playlist) {" in body
    assert "deletePlaylist(playlist) {" in body
    assert "playlistBannerStyle(playlist) {" in body
    assert "playlistModalTitle() {" in body
    # Single-track playlist picker.
    assert "openAddToPlaylist(track) {" in body
    assert "closeAddToPlaylist() {" in body
    assert "addTrackToPlaylist(playlist) {" in body
    assert "createPlaylistForTrack() {" in body
    assert "addToPlaylistChoices() {" in body
    assert "playlistModalPendingTrack" in body
    assert "showToast(message) {" in body
    assert "onAudioError() {" in body
    assert "const AUDIO_ERROR_MESSAGES = {" in body
    assert "function audioErrorMessage(error) {" in body
    assert "Could not play this track." in body
    assert 'headers: { Range: "bytes=0-0" }' in body
    assert "responseErrorDetail(res)" in body
    # Global list/card layout preference.
    assert 'LAYOUT_KEY = "tunevault.layout"' in body
    assert "loadLayout()" in body
    assert "layout: loadLayout()," in body
    assert "layoutModel: {" in body
    assert "const ViewToggle = {" in body
    assert "const TrackCard = {" in body
    assert "isActive(track) {" in body
    assert "playlistListArtwork(playlist) {" in body
    assert "const SearchField = {" in body
    assert 'class="search-clear"' in body
    assert "components: { LucideIcon, ViewToggle, SearchField, TrackCard }," in body


@pytest.mark.asyncio
async def test_app_js_has_home_helpers(client):
    response = await client.get("/static/app.js")
    assert response.status_code == 200
    body = response.text
    assert 'overview: "/library/overview"' in body
    assert 'view: { kind: "welcome", id: null },' in body
    assert "homeOverview: null" in body
    assert "homeLoading: false" in body
    assert "homeError: null" in body
    assert "homeSlideIndex: 0," in body
    assert "homeSlideTimer: null," in body
    assert "shufflingAll: false" in body
    assert "const HOME_SLIDE_INTERVAL = 2000;" in body
    assert "loadHome() {" in body
    assert "startHomeSlider() {" in body
    assert "stopHomeSlider() {" in body
    assert "setHomeSlide(index) {" in body
    assert "homeSlideAlbums() {" in body
    assert "homeSlideAlbum() {" in body
    assert "greeting() {" in body
    assert "formatLibraryDuration(seconds) {" in body
    assert "homeHeroStyle() {" in body
    assert "releaseYear(album) {" in body
    assert "albumByline(album) {" in body
    assert "featured_album" not in body
    assert "top_artists" not in body
    assert "shuffleAll() {" in body
    assert "fetchAlbum(id) {" in body
    assert "playAlbum(id) {" in body
    assert "loadAlbumDetail(id) {" in body
    assert "await this.fetchAlbum(id)" in body
    assert "normalizedDiscNumber(track) {" in body
    assert "compareAlbumTracks(a, b) {" in body
    assert "sortAlbumTracks(tracks) {" in body
    assert "sortAlbumTracks(album.tracks)" in body
    assert "sortByTrackNumber" not in body
    assert "albumDiscGroups() {" in body
    assert "albumHasMultipleDiscs() {" in body
    assert 'return { kind: "songs", id: null };' in body
    assert 'return { kind: "welcome", id: null };' in body
    assert "goSongs() {" in body
    assert 'window.location.hash = "#/songs";' in body
    assert 'buildUrl("tracks", { offset, limit: 100 })' in body
    assert "resetLibraryData() {" in body


@pytest.mark.asyncio
async def test_app_js_has_artist_helpers(client):
    response = await client.get("/static/app.js")
    assert response.status_code == 200
    body = response.text
    assert 'artists: "/artists"' in body
    assert "loadArtistDetail(id) {" in body
    assert "openArtist(id) {" in body
    assert "sortArtistTracks" in body
    assert "sortReleases" in body
    assert "releaseLabel(album) {" in body
    assert "countLabel(count, singular) {" in body
    assert "feat. ${featuredText}" in body  # role-aware artist formatting
    # Lyrics modal helpers.
    assert "openLyrics() {" in body
    assert "closeLyrics() {" in body
    assert "loadLyrics(track) {" in body
    assert "lyricsCache" in body
    assert "lyricsBeforeSlots() {" in body
    assert "lyricsAfterSlots() {" in body
    # Global keyboard shortcuts.
    assert "handleGlobalKeydown(event) {" in body
    assert "seekBy(seconds) {" in body
    assert "changeVolume(delta) {" in body
    assert "toggleMute() {" in body
    assert 'event.code === "Space"' in body
    # Page-size selector helpers.
    assert "setPageSize(value) {" in body
    assert "PAGE_SIZES" in body
    assert 'PAGE_SIZE_KEY = "tunevault.pageSize"' in body
    assert "loadPageSize()" in body
    # Alphabet filter helpers.
    assert "ALPHABET" in body
    assert "setLetter(kind, letter) {" in body
    assert "letter: view.letter" in body
    assert 'letter: null' in body
    # Theme helpers.
    assert "const THEMES" in body
    assert 'THEME_KEY = "tunevault.theme"' in body
    assert 'THEME_MODE_KEY = "tunevault.mode"' in body
    assert "loadThemeSelection()" in body
    assert "applyTheme() {" in body
    assert "setTheme(familyId) {" in body
    assert "setThemeMode(mode) {" in body
    assert 'id: "black"' in body
    assert 'id: "autumn"' in body
    assert 'id: "luxury"' in body
    assert "fixedMode:" in body
    assert "themeFixedMode()" in body
    # Technical track metadata formatting.
    assert "function formatFileType(format) {" in body
    assert "formatFileType(track.format)" in body
    assert "bitrate" not in body.lower()
    # Global card grid density preference.
    assert 'CARD_COLUMNS_KEY = "tunevault.cardColumns"' in body
    assert "CARD_COLUMN_OPTIONS = [3, 6, 12]" in body
    assert "DEFAULT_CARD_COLUMNS = 6" in body
    assert "loadCardColumns()" in body
    assert "cardColumns: loadCardColumns()," in body
    assert "cardColumnsIndex()" in body
    assert "applyCardColumns() {" in body
    assert "setCardColumnsIndex(index) {" in body
    assert "document.documentElement.dataset.cardColumns" in body
    assert 'SETTINGS_TABS = ["themes", "library"]' in body
    assert "setSettingsTab(tab) {" in body
    assert "onSettingsTabKeydown(event) {" in body
    assert "settingsTab: SETTINGS_TABS[0]" in body
    assert "refreshLibrary() {" in body
    assert "runLibraryRefresh(directory = null) {" in body
    assert 'events: "/library/events"' in body
    assert "connectLibraryEvents() {" in body
    assert "disconnectLibraryEvents() {" in body
    assert "onLibraryRefreshed(payload) {" in body
    assert "onLibraryRefreshStarted() {" in body
    assert "onLibraryRefreshFailed(payload) {" in body
    assert "flashLibraryRefreshDone() {" in body
    assert "clearLibraryRefreshing() {" in body
    assert "clearLibraryRefreshFlash() {" in body
    assert 'addEventListener("library-refreshed"' in body
    assert 'addEventListener("library-refresh-started"' in body
    assert 'addEventListener("library-refresh-failed"' in body
    assert "new EventSource(API.events)" in body
    assert "libraryEvents: null," in body
    assert "libraryRefreshing: false," in body
    assert "libraryRefreshFlash: false," in body
    assert "handledRefreshIds: []" in body
    assert "rememberRefreshId(result.refresh_id)" in body
    assert "flashLibraryRefreshDone()" in body
    assert "refreshSummary(result) {" in body
    assert "resetLibraryData() {" in body
    assert 'fetch("/library/refresh", { method: "POST" })' in body
    assert "loadLibrarySettings() {" in body
    assert 'fetch("/library/settings")' in body
    assert "openFolderPicker() {" in body
    assert "closeFolderPicker() {" in body
    assert "openFolder(path) {" in body
    assert "/library/folders?path=" in body
    assert "goToFolderPath() {" in body
    assert "importSelectedFolder() {" in body
    assert "body: JSON.stringify({ directory })" in body
    assert "responseErrorDetail(res)" in body
    assert "musicDir: null" in body
    assert "folderPickerOpen: false" in body
    assert "folderBrowser:" in body
    assert "folderPickerRequestId: 0" in body
    assert "++this.folderPickerRequestId" in body
    assert "requestId !== this.folderPickerRequestId" in body
    assert "if (!path || this.folderPickerLoading || this.refreshing) {" in body
    assert "this.loadLibrarySettings()" in body
    assert "goSettings() {" in body
    assert 'return { kind: "settings", id: null };' in body
    for theme in (
        "catppuccin-dark",
        "catppuccin-light",
        "tokyonight-dark",
        "tokyonight-light",
        "dracula-dark",
        "dracula-light",
        "emerald",
        "forest",
        "autumn",
        "sunset",
        "cupcake",
        "synthwave",
        "caramellatte",
        "coffee",
        "nord",
        "night",
        "black",
        "luxury",
    ):
        assert theme in body


@pytest.mark.asyncio
async def test_static_assets_served(client):
    for path in (
        "/static/app.js",
        "/static/styles.css",
        "/static/vue.global.prod.js",
        "/static/lucide.min.js",
        "/static/favicon.svg",
    ):
        response = await client.get(path)
        assert response.status_code == 200, path
        assert response.content


@pytest.mark.asyncio
async def test_theme_styles_are_built(client):
    response = await client.get("/static/styles.css")
    assert response.status_code == 200
    body = response.text
    # Every theme variant must be present in the committed build output.
    for theme in (
        "catppuccin-dark",
        "catppuccin-light",
        "tokyonight-dark",
        "tokyonight-light",
        "dracula-dark",
        "dracula-light",
        "emerald",
        "forest",
        "autumn",
        "sunset",
        "cupcake",
        "synthwave",
        "caramellatte",
        "coffee",
        "nord",
        "night",
        "black",
        "luxury",
    ):
        assert f"data-theme={theme}" in body or f'data-theme="{theme}"' in body
    assert "--color-base-100" in body
    assert "--tv-muted" in body
    assert ".settings-card" in body
    assert ".settings-tabs" in body
    assert ".settings-tab" in body
    assert ".card-size-setting" in body
    assert ".card-size-control" in body
    assert ".card-size-value" in body
    assert ".refresh-library-btn" in body
    assert ".refresh-spinner" in body
    assert ".library-sync" in body
    assert ".library-sync-done" in body
    assert ".sidebar-head-actions" in body
    assert ".folder-choose-btn" in body
    assert ".library-folder-summary" in body
    assert ".folder-modal" in body
    assert ".folder-path-form" in body
    assert ".folder-browser" in body
    assert ".folder-list" in body
    assert ".folder-entry" in body
    assert ".mode-toggle" in body
    assert ".theme-grid" in body
    assert ".theme-card" in body
    assert ".data-grid" in body
    assert ".album-disc" in body
    assert ".album-disc-title" in body
    assert ".playlist-add-btn" in body
    assert ".playlist-picker" in body
    assert ".app-toast" in body
    assert ".view-toggle" in body
    assert ".track-grid" in body
    assert ".track-card" in body
    assert ".card-action-btn" in body
    assert ".playlist-grid" in body
    assert ".playlist-card" in body
    assert ".home-hero" in body
    assert ".home-stats" in body
    assert ".home-quick-grid" in body
    assert ".home-shelf" in body
    assert ".home-see-all" in body
    assert ".home-slider-dots" in body
    assert ".home-slider-dot" in body
    assert ".home-slide-enter-active" in body
    # Card grids use one global columns variable controlled by the slider.
    assert "--tv-grid-columns" in body
    assert "data-card-columns" in body
    assert "repeat(var(--tv-grid-columns), minmax(0, 1fr))" in body


@pytest.mark.asyncio
async def test_command_palette_and_keyboard_shortcuts(client):
    page = (await client.get("/")).text
    assert "openPalette()" in page
    assert 'class="palette-trigger"' in page
    assert 'class="palette-backdrop"' in page
    assert 'class="palette-modal"' in page
    assert 'role="combobox"' in page
    assert 'role="listbox"' in page
    assert ':aria-activedescendant="paletteActiveDescendant"' in page
    assert "onPaletteInput($event)" in page
    assert "onPaletteKeydown($event)" in page
    assert "selectPaletteItem(entry)" in page
    assert "paletteSections" in page
    assert "paletteLoading" in page
    assert "paletteError" in page
    # Shortcut cheat sheet modal.
    assert "closeShortcuts()" in page
    assert 'class="shortcuts-modal"' in page
    assert "shortcutGroups" in page
    assert "shortcutsOpen" in page
    assert 'aria-labelledby="shortcuts-title"' in page

    js = (await client.get("/static/app.js")).text
    assert "const PALETTE_SEARCH_LIMIT = 5;" in js
    assert "const SHORTCUT_GROUPS" in js
    assert "function paletteMatchScore(item, query) {" in js
    assert "paletteOpen: false," in js
    assert "paletteQuery: \"\"," in js
    assert "shortcutsOpen: false," in js
    assert "paletteCommands() {" in js
    assert "paletteItems() {" in js
    assert "paletteSections() {" in js
    assert "paletteActiveDescendant() {" in js
    assert "openPalette() {" in js
    assert "closePalette(restoreFocus = true) {" in js
    assert "onPaletteInput(event) {" in js
    assert "searchPaletteContent(query) {" in js
    assert "onPaletteKeydown(event) {" in js
    assert "selectPaletteItem(item) {" in js
    assert "scrollPaletteSelection() {" in js
    assert "openShortcuts() {" in js
    assert "closeShortcuts(restoreFocus = true) {" in js
    assert "onGlobalKeydown(event) {" in js
    assert "toggleThemeMode() {" in js
    assert "toggleLyrics() {" in js
    assert "seekBy(seconds) {" in js
    assert "adjustVolume(delta) {" in js
    assert 'window.addEventListener("keydown", this.onGlobalKeydown);' in js
    assert 'window.removeEventListener("keydown", this.onGlobalKeydown);' in js
    # Playback, navigation and appearance shortcuts are wired.
    assert 'key === "k"' in js
    assert 'key === "/"' in js
    assert 'event.key === "?"' in js
    assert 'event.code === "Space"' in js
    assert 'event.key === "ArrowRight"' in js
    assert 'event.key === "ArrowLeft"' in js
    assert 'event.key === "ArrowUp"' in js
    assert 'event.key === "ArrowDown"' in js
    assert "this.chordPending === \"g\"" in js
    assert "this.isEditableTarget(target)" in js

    css = (await client.get("/static/styles.css")).text
    for selector in (
        ".palette-trigger",
        ".palette-backdrop",
        ".palette-modal",
        ".palette-search",
        ".palette-item",
        ".palette-footer",
        ".shortcuts-modal",
        ".shortcut-keys",
    ):
        assert selector in css


@pytest.mark.asyncio
async def test_ping_health(client):
    response = await client.get("/ping")
    assert response.status_code == 200
    assert response.json() == {"message": "pong"}
