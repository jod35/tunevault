// TuneVault frontend — Vue 3 app that consumes the JSON API and streams audio.
const { createApp, h } = Vue;

const LUCIDE_ICONS = typeof lucide !== "undefined" ? lucide.icons : {};

// Transparent 1x1 image used when an album has no artwork file.
const FALLBACK_ARTWORK =
    "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==";

function iconName(name) {
    return name
        .split("-")
        .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
        .join("");
}

const LucideIcon = {
    props: {
        name: { type: String, required: true },
        size: { type: [Number, String], default: 18 },
        strokeWidth: { type: [Number, String], default: 2 },
    },
    setup(props) {
        return () => {
            const node = LUCIDE_ICONS[iconName(props.name)];
            if (!node) {
                return null;
            }
            return h(
                "svg",
                {
                    xmlns: "http://www.w3.org/2000/svg",
                    width: props.size,
                    height: props.size,
                    viewBox: "0 0 24 24",
                    fill: "none",
                    stroke: "currentColor",
                    "stroke-width": props.strokeWidth,
                    "stroke-linecap": "round",
                    "stroke-linejoin": "round",
                    class: ["lucide", `lucide-${props.name}`],
                    "aria-hidden": "true",
                    focusable: "false",
                },
                node.map(([tag, attrs]) => h(tag, attrs))
            );
        };
    },
};

const API = {
    albums: "/albums",
    artists: "/artists",
    tracks: "/tracks",
    genres: "/genres",
};

// Page-size choices for paginated lists; 100 is the API's maximum limit.
const PAGE_SIZES = [25, 50, 100];
const DEFAULT_PAGE_SIZE = 25;
const PAGE_SIZE_KEY = "tunevault.pageSize";

// English alphabet used by the artist A–Z filter.
const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");

function loadPageSize() {
    const stored = Number(window.localStorage.getItem(PAGE_SIZE_KEY));
    return PAGE_SIZES.includes(stored) ? stored : DEFAULT_PAGE_SIZE;
}

function buildUrl(kind, params) {
    const url = new URL(API[kind], window.location.origin);
    for (const [key, value] of Object.entries(params)) {
        if (value !== undefined && value !== null && value !== "") {
            url.searchParams.set(key, value);
        }
    }
    return url.toString();
}

function initialView() {
    return {
        items: [],
        search: "",
        letter: null,
        offset: 0,
        total: 0,
        loading: false,
        error: null,
    };
}

function formatTime(seconds) {
    if (!Number.isFinite(seconds) || seconds < 0) {
        return "0:00";
    }
    const minutes = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60)
        .toString()
        .padStart(2, "0");
    return `${minutes}:${secs}`;
}

function sortByTrackNumber(tracks) {
    return [...tracks].sort((a, b) => {
        const an = a.track_number ?? Infinity;
        const bn = b.track_number ?? Infinity;
        return an - bn;
    });
}

function compareNames(a, b) {
    return (a || "").localeCompare(b || "", undefined, { sensitivity: "base" });
}

function sortReleases(albums) {
    return [...albums].sort((a, b) => {
        const aDate = a.release_date || "";
        const bDate = b.release_date || "";
        if (aDate !== bDate) {
            return bDate.localeCompare(aDate);
        }
        return compareNames(a.title, b.title);
    });
}

function sortArtistTracks(tracks) {
    return [...tracks].sort((a, b) => {
        const albumA = a.album ? a.album.title : "";
        const albumB = b.album ? b.album.title : "";
        return (
            compareNames(albumA, albumB) ||
            (a.disc_number ?? 1) - (b.disc_number ?? 1) ||
            (a.track_number ?? Infinity) - (b.track_number ?? Infinity) ||
            compareNames(a.title, b.title)
        );
    });
}

function shuffle(array) {
    const arr = [...array];
    for (let i = arr.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
}

// Build a shuffled order that keeps the currently playing track first, then
// shuffles the remaining tracks so the queue reads naturally from the current
// song.
function shuffleAround(array, firstId) {
    const rest = array.filter((t) => t.id !== firstId);
    return [array.find((t) => t.id === firstId), ...shuffle(rest)].filter(Boolean);
}

createApp({
    // Use [[ ]] so Jinja2 (server-side) and Vue don't clash on {{ }}.
    delimiters: ["[[", "]]"],
    components: { LucideIcon },
    data() {
        return {
            view: { kind: "home", id: null },
            views: {
                albums: initialView(),
                artists: initialView(),
                tracks: initialView(),
            },
            pageSize: loadPageSize(),
            pageSizeOptions: PAGE_SIZES,
            alphabet: ALPHABET,
            genres: [],
            genresLoading: false,
            genresError: null,
            activeGenreName: null,
            genreView: initialView(),
            albumDetail: null,
            albumError: null,
            artistDetail: null,
            artistError: null,
            currentTrack: null,
            playedList: [],
            isShuffled: false,
            shuffleOrder: [],
            isPlaying: false,
            currentTime: 0,
            duration: 0,
            volume: 0.8,
            lyricsOpen: false,
            lyricsLoading: false,
            lyricsText: null,
            lyricsError: null,
            lyricsCache: {},
        };
    },
    mounted() {
        window.addEventListener("hashchange", () => this.applyRoute());
        window.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && this.lyricsOpen) {
                this.closeLyrics();
            }
        });
        this.applyRoute();
    },
    computed: {
        queueTracks() {
            if (this.isShuffled && this.shuffleOrder.length) {
                return this.shuffleOrder;
            }
            return this.playedList;
        },
        isQueued() {
            return (track) => this.playedList.some((t) => t.id === track.id);
        },
    },
    watch: {
        "currentTrack.id"() {
            if (this.lyricsOpen && this.currentTrack) {
                this.loadLyrics(this.currentTrack);
            }
        },
    },
    methods: {
        // ---------- routing ----------
        parseHash() {
            const hash = window.location.hash || "#/";
            let match;

            if ((match = hash.match(/^#\/genres\/(.+)$/))) {
                return { kind: "genre", id: decodeURIComponent(match[1]) };
            }
            if (hash.startsWith("#/genres")) {
                return { kind: "genres", id: null };
            }
            if ((match = hash.match(/^#\/albums\/([0-9a-f-]+)$/i))) {
                return { kind: "album", id: match[1] };
            }
            if (hash.startsWith("#/albums")) {
                return { kind: "albums", id: null };
            }
            if ((match = hash.match(/^#\/artists\/([0-9a-f-]+)$/i))) {
                return { kind: "artist", id: match[1] };
            }
            if (hash.startsWith("#/artists")) {
                return { kind: "artists", id: null };
            }
            if (hash.startsWith("#/playlists")) {
                return { kind: "playlists", id: null };
            }
            return { kind: "home", id: null };
        },
        async applyRoute() {
            this.view = this.parseHash();
            if (this.view.kind === "home") {
                await this.ensureList("tracks");
            } else if (this.view.kind === "albums") {
                await this.ensureList("albums");
            } else if (this.view.kind === "album") {
                await this.loadAlbumDetail(this.view.id);
            } else if (this.view.kind === "artists") {
                await this.ensureList("artists");
            } else if (this.view.kind === "artist") {
                await this.loadArtistDetail(this.view.id);
            } else if (this.view.kind === "genres") {
                await this.ensureGenres();
            } else if (this.view.kind === "genre") {
                await this.loadGenreTracks(this.view.id);
            }
        },
        goHome() {
            window.location.hash = "#/";
        },
        goAlbums() {
            window.location.hash = "#/albums";
        },
        openAlbum(id) {
            window.location.hash = `#/albums/${id}`;
        },
        goArtists() {
            window.location.hash = "#/artists";
        },
        openArtist(id) {
            window.location.hash = `#/artists/${id}`;
        },
        goGenres() {
            window.location.hash = "#/genres";
        },
        openGenre(name) {
            window.location.hash = `#/genres/${encodeURIComponent(name)}`;
        },
        goPlaylists() {
            window.location.hash = "#/playlists";
        },

        // ---------- data loading ----------
        async ensureList(kind) {
            const view = this.views[kind];
            if (!view.items.length && !view.loading) {
                await this.load(kind);
            }
        },
        async load(kind) {
            const view = this.views[kind];
            view.loading = true;
            view.error = null;
            try {
                const res = await fetch(
                    buildUrl(kind, {
                        search: view.search,
                        letter: view.letter,
                        offset: view.offset,
                        limit: this.pageSize,
                    })
                );
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                view.items = await res.json();
                view.total = Number(res.headers.get("x-total-count")) || view.items.length;
            } catch (err) {
                view.error = err.message;
            } finally {
                view.loading = false;
            }
        },
        search(kind) {
            this.views[kind].offset = 0;
            this.load(kind);
        },
        setLetter(kind, letter) {
            this.views[kind].letter = letter || null;
            this.views[kind].offset = 0;
            this.load(kind);
        },
        page(kind, direction) {
            const view = this.views[kind];
            view.offset = Math.max(0, view.offset + direction * this.pageSize);
            this.load(kind);
        },
        setPageSize(value) {
            const size = Number(value);
            if (!PAGE_SIZES.includes(size)) {
                return;
            }
            this.pageSize = size;
            window.localStorage.setItem(PAGE_SIZE_KEY, String(size));
            // Reset every list to the first page and clear cached items so they
            // refetch at the new size when next visited.
            for (const kind of Object.keys(this.views)) {
                this.views[kind].items = [];
                this.views[kind].offset = 0;
            }
            this.genreView.items = [];
            this.genreView.offset = 0;
            if (this.view.kind === "home") {
                this.load("tracks");
            } else if (this.view.kind === "albums") {
                this.load("albums");
            } else if (this.view.kind === "artists") {
                this.load("artists");
            } else if (this.view.kind === "genre") {
                this.loadGenreTracks(this.activeGenreName);
            }
        },
        async ensureGenres() {
            if (!this.genres.length && !this.genresLoading) {
                await this.loadGenres();
            }
        },
        async loadGenres() {
            this.genresLoading = true;
            this.genresError = null;
            try {
                const res = await fetch(API.genres);
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                this.genres = await res.json();
            } catch (err) {
                this.genresError = err.message;
            } finally {
                this.genresLoading = false;
            }
        },
        async loadGenreTracks(name) {
            this.activeGenreName = name;
            const view = this.genreView;
            view.loading = true;
            view.error = null;
            try {
                const res = await fetch(
                    buildUrl("tracks", {
                        genre: name,
                        search: view.search,
                        offset: view.offset,
                        limit: this.pageSize,
                    })
                );
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                view.items = await res.json();
                view.total = Number(res.headers.get("x-total-count")) || view.items.length;
            } catch (err) {
                view.error = err.message;
            } finally {
                view.loading = false;
            }
        },
        genreSearch() {
            this.genreView.offset = 0;
            this.loadGenreTracks(this.activeGenreName);
        },
        genrePage(direction) {
            const view = this.genreView;
            view.offset = Math.max(0, view.offset + direction * this.pageSize);
            this.loadGenreTracks(this.activeGenreName);
        },
        async loadAlbumDetail(id) {
            this.albumDetail = null;
            this.albumError = null;
            try {
                const res = await fetch(`${API.albums}/${id}`);
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                const album = await res.json();
                const albumBrief = {
                    id: album.id,
                    title: album.title,
                    release_type: album.release_type,
                };
                // Album tracks do not include album metadata themselves, so
                // attach it for queue entries, artwork, and the player.
                album.tracks = sortByTrackNumber(album.tracks).map((track) => ({
                    ...track,
                    album_id: album.id,
                    album: albumBrief,
                }));
                this.albumDetail = album;
            } catch (err) {
                this.albumError = err.message;
            }
        },
        async loadArtistDetail(id) {
            this.artistDetail = null;
            this.artistError = null;
            try {
                const res = await fetch(`${API.artists}/${id}`);
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                const artist = await res.json();
                const albumsById = Object.fromEntries(
                    (artist.albums || []).map((album) => [album.id, album])
                );
                const artistBrief = {
                    id: artist.id,
                    name: artist.name,
                    role: "primary",
                    position: 1,
                };
                // Artist track briefs omit album and artist details, so attach
                // them for artwork, the player, and the queue.
                artist.albums = sortReleases(artist.albums || []);
                artist.tracks = sortArtistTracks(
                    (artist.tracks || []).map((track) => ({
                        ...track,
                        album: track.album || albumsById[track.album_id] || null,
                        artists: [artistBrief],
                    }))
                );
                this.artistDetail = artist;
            } catch (err) {
                this.artistError = err.message;
            }
        },
        releaseLabel(album) {
            const type = (album && album.release_type) || "album";
            return type === "ep"
                ? "EP"
                : type.charAt(0).toUpperCase() + type.slice(1);
        },
        countLabel(count, singular) {
            return `${count} ${singular}${count === 1 ? "" : "s"}`;
        },

        // ---------- artwork ----------
        albumArtwork(track) {
            if (!track) {
                return null;
            }
            const albumId = track.album_id || (track.album && track.album.id);
            return albumId ? `/albums/${albumId}/artwork` : null;
        },
        onArtworkError(event) {
            event.target.src = FALLBACK_ARTWORK;
        },

        // ---------- lyrics ----------
        openLyrics() {
            if (!this.currentTrack) {
                return;
            }
            this.lyricsOpen = true;
            this.loadLyrics(this.currentTrack);
        },
        closeLyrics() {
            this.lyricsOpen = false;
        },
        async loadLyrics(track) {
            if (!track) {
                return;
            }
            const cached = this.lyricsCache[track.id];
            if (cached) {
                this.lyricsText = cached.text;
                this.lyricsError = cached.error;
                this.lyricsLoading = false;
                return;
            }
            this.lyricsLoading = true;
            this.lyricsText = null;
            this.lyricsError = null;
            try {
                const res = await fetch(`/tracks/${track.id}/lyrics`);
                if (!res.ok) {
                    throw new Error(
                        res.status === 404
                            ? "No lyrics available for this track."
                            : "Could not load lyrics."
                    );
                }
                const data = await res.json();
                this.lyricsText = data.lyrics;
                this.lyricsCache[track.id] = { text: data.lyrics, error: null };
            } catch (err) {
                this.lyricsError = err.message;
                this.lyricsCache[track.id] = { text: null, error: err.message };
            } finally {
                this.lyricsLoading = false;
            }
        },

        // ---------- playback ----------
        playTrack(track, list) {
            const sameQueue = list === this.playedList;
            this.currentTrack = track;
            this.playedList = list || [];
            // Keep the current shuffle order when stepping through the queue;
            // rebuild it only when playback starts from a different list.
            if (!sameQueue || !this.shuffleOrder.length) {
                this.shuffleOrder = this.isShuffled
                    ? shuffleAround(this.playedList, track.id)
                    : [];
            }
            const audio = this.$refs.audio;
            audio.src = `/tracks/${track.id}/stream`;
            audio.volume = this.volume;
            audio
                .play()
                .then(() => {
                    this.isPlaying = true;
                })
                .catch(() => {
                    this.isPlaying = false;
                });
        },
        toggleShuffle() {
            this.isShuffled = !this.isShuffled;
            if (this.isShuffled) {
                this.shuffleOrder = shuffleAround(
                    this.playedList,
                    this.currentTrack && this.currentTrack.id
                );
            } else {
                this.shuffleOrder = [];
            }
        },
        enqueue(track) {
            if (this.isQueued(track)) {
                return;
            }
            this.playedList.push(track);
            if (this.isShuffled) {
                this.shuffleOrder.push(track);
            }
        },
        togglePlay() {
            const audio = this.$refs.audio;
            if (!this.currentTrack || !audio.src) {
                return;
            }
            if (audio.paused) {
                audio.play();
            } else {
                audio.pause();
            }
        },
        next() {
            this.step(1);
        },
        prev() {
            this.step(-1);
        },
        step(direction) {
            if (!this.playedList.length) {
                return;
            }
            // When shuffling, navigate within the shuffled order.
            const list = this.isShuffled && this.shuffleOrder.length
                ? this.shuffleOrder
                : this.playedList;
            const index = list.findIndex(
                (t) => t.id === (this.currentTrack && this.currentTrack.id)
            );
            let nextIndex = index + direction;
            if (nextIndex < 0) {
                nextIndex = list.length - 1;
            }
            if (nextIndex >= list.length) {
                nextIndex = 0;
            }
            this.playTrack(list[nextIndex], this.playedList);
        },
        onEnded() {
            this.next();
        },
        onTimeUpdate() {
            this.currentTime = this.$refs.audio.currentTime;
        },
        onLoadedMeta() {
            this.duration = this.$refs.audio.duration;
        },
        seek(event) {
            const audio = this.$refs.audio;
            const value = Number(event.target.value);
            if (Number.isFinite(value)) {
                audio.currentTime = value;
                this.currentTime = value;
            }
        },
        setVolume() {
            const audio = this.$refs.audio;
            if (audio) {
                audio.volume = this.volume;
            }
        },
        artistsOf(track) {
            const artists = (track && track.artists) || [];
            const primary = artists
                .filter((a) => (a.role || "primary") === "primary")
                .map((a) => a.name);
            const featured = artists
                .filter((a) => a.role === "featured")
                .map((a) => a.name);
            const primaryText = primary.join(", ");
            const featuredText = featured.join(", ");
            if (primaryText && featuredText) {
                return `${primaryText} feat. ${featuredText}`;
            }
            return primaryText || featuredText;
        },
        formatTime,
    },
}).mount("#app");
