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
    playlists: "/playlists",
    overview: "/library/overview",
    events: "/library/events",
};

// Page-size choices for paginated lists; 100 is the API's maximum limit.
const PAGE_SIZES = [25, 50, 100];
const DEFAULT_PAGE_SIZE = 25;
const PAGE_SIZE_KEY = "tunevault.pageSize";

// List pages can render as tables or cards. One global preference is shared by
// every list and remembered across reloads.
const LAYOUT_KEY = "tunevault.layout";
const LAYOUTS = ["list", "cards"];
const DEFAULT_LAYOUT = "list";

// The home hero rotates through random albums at this interval.
const HOME_SLIDE_INTERVAL = 2000;

// Card grids share a global columns-per-row preference, remembered across
// reloads. CSS clamps the count on narrower viewports.
const CARD_COLUMNS_KEY = "tunevault.cardColumns";
const CARD_COLUMN_OPTIONS = [3, 6, 12];
const DEFAULT_CARD_COLUMNS = 6;

// English alphabet used by the artist A–Z filter.
const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");

// Theme families; most pair dark and light daisyUI themes. Standalone families
// use one fixed built-in palette and a fixed color mode. Keep the inline
// pre-paint map in base.html in sync with these IDs.
const THEMES = [
    {
        id: "catppuccin",
        label: "Catppuccin",
        description: "Soft pastel purple",
        dark: "catppuccin-dark",
        light: "catppuccin-light",
    },
    {
        id: "tokyonight",
        label: "Tokyo Night",
        description: "Deep blue nightscape",
        dark: "tokyonight-dark",
        light: "tokyonight-light",
    },
    {
        id: "dracula",
        label: "Dracula",
        description: "Vivid purple and pink",
        dark: "dracula-dark",
        light: "dracula-light",
    },
    {
        id: "emerald",
        label: "Emerald",
        description: "Fresh green with forest depth",
        dark: "forest",
        light: "emerald",
    },
    {
        id: "sunset",
        label: "Sunset",
        description: "Warm amber and burnt orange",
        dark: "sunset",
        light: "autumn",
    },
    {
        id: "neon",
        label: "Neon",
        description: "Playful pink with synthwave glow",
        dark: "synthwave",
        light: "cupcake",
    },
    {
        id: "coffee",
        label: "Coffee",
        description: "Creamy latte and dark roast",
        dark: "coffee",
        light: "caramellatte",
    },
    {
        id: "nord",
        label: "Nord",
        description: "Cool arctic blue-gray",
        dark: "night",
        light: "nord",
    },
    {
        id: "black",
        label: "Black",
        description: "Pure monochrome dark",
        theme: "black",
        fixedMode: "dark",
    },
    {
        id: "autumn",
        label: "Autumn",
        description: "Warm fall colors",
        theme: "autumn",
        fixedMode: "light",
    },
    {
        id: "luxury",
        label: "Luxury",
        description: "Rich gold on black",
        theme: "luxury",
        fixedMode: "dark",
    },
];
const THEME_KEY = "tunevault.theme";
const THEME_MODE_KEY = "tunevault.mode";
const DEFAULT_THEME = "catppuccin";
const DEFAULT_THEME_MODE = "dark";

// Sections shown as tabs on the Settings page.
const SETTINGS_TABS = ["themes", "library"];

// Command palette search tuning: limit each library group and debounce typing.
const PALETTE_SEARCH_LIMIT = 5;
const PALETTE_DEBOUNCE_MS = 140;
const CHORD_TIMEOUT_MS = 1200;

// Keyboard shortcut cheat sheet shown with "?" or from the palette.
const SHORTCUT_GROUPS = [
    {
        title: "General",
        shortcuts: [
            { keys: ["Ctrl/Cmd", "K"], label: "Open command palette" },
            { keys: ["/"], label: "Open command palette" },
            { keys: ["?"], label: "Show keyboard shortcuts" },
            { keys: ["Esc"], label: "Close palette or dialog" },
        ],
    },
    {
        title: "Playback",
        shortcuts: [
            { keys: ["Space"], label: "Play or pause" },
            { keys: ["Shift", "Right"], label: "Next track" },
            { keys: ["Shift", "Left"], label: "Previous track" },
            { keys: ["Right"], label: "Seek forward 5 seconds" },
            { keys: ["Left"], label: "Seek back 5 seconds" },
            { keys: ["Up"], label: "Volume up" },
            { keys: ["Down"], label: "Volume down" },
            { keys: ["S"], label: "Toggle shuffle" },
            { keys: ["L"], label: "Show or hide lyrics" },
        ],
    },
    {
        title: "Navigate",
        shortcuts: [
            { keys: ["G", "H"], label: "Home" },
            { keys: ["G", "S"], label: "Songs" },
            { keys: ["G", "A"], label: "Albums" },
            { keys: ["G", "R"], label: "Artists" },
            { keys: ["G", "G"], label: "Genres" },
            { keys: ["G", "P"], label: "Playlists" },
            { keys: ["G", ","], label: "Settings" },
        ],
    },
    {
        title: "Appearance",
        shortcuts: [{ keys: ["T"], label: "Toggle light and dark mode" }],
    },
];

function paletteMatchScore(item, query) {
    const title = (item.title || "").toLowerCase();
    const subtitle = (item.subtitle || "").toLowerCase();
    const keywords = (item.keywords || "").toLowerCase();
    if (`${title} ${subtitle} ${keywords}`.indexOf(query) === -1) {
        return 0;
    }
    if (title === query) {
        return 5;
    }
    if (title.startsWith(query)) {
        return 4;
    }
    if (title.split(/\s+/).some((word) => word.startsWith(query))) {
        return 3;
    }
    if (title.indexOf(query) !== -1) {
        return 2;
    }
    return 1;
}

function loadPageSize() {
    const stored = Number(window.localStorage.getItem(PAGE_SIZE_KEY));
    return PAGE_SIZES.includes(stored) ? stored : DEFAULT_PAGE_SIZE;
}

function loadLayout() {
    try {
        const stored = window.localStorage.getItem(LAYOUT_KEY);
        return LAYOUTS.includes(stored) ? stored : DEFAULT_LAYOUT;
    } catch (err) {
        return DEFAULT_LAYOUT;
    }
}

function loadCardColumns() {
    try {
        const stored = Number(window.localStorage.getItem(CARD_COLUMNS_KEY));
        return CARD_COLUMN_OPTIONS.includes(stored)
            ? stored
            : DEFAULT_CARD_COLUMNS;
    } catch (err) {
        return DEFAULT_CARD_COLUMNS;
    }
}

function loadThemeSelection() {
    let family = DEFAULT_THEME;
    let mode = DEFAULT_THEME_MODE;
    try {
        const storedFamily = window.localStorage.getItem(THEME_KEY);
        const storedMode = window.localStorage.getItem(THEME_MODE_KEY);
        if (THEMES.some((theme) => theme.id === storedFamily)) {
            family = storedFamily;
        }
        if (storedMode === "dark" || storedMode === "light") {
            mode = storedMode;
        }
        const selected = THEMES.find((theme) => theme.id === family);
        if (selected && selected.fixedMode) {
            mode = selected.fixedMode;
        }
    } catch (err) {
        // Keep defaults when storage is unavailable.
    }
    return { family, mode };
}

const initialTheme = loadThemeSelection();

function buildUrl(kind, params) {
    const url = new URL(API[kind], window.location.origin);
    for (const [key, value] of Object.entries(params)) {
        if (value !== undefined && value !== null && value !== "") {
            url.searchParams.set(key, value);
        }
    }
    return url.toString();
}

async function responseErrorDetail(res) {
    let detail = `request failed (${res.status})`;
    try {
        const body = await res.json();
        if (body && body.detail) {
            detail = body.detail;
        }
    } catch (err) {
        // Keep the status message when the response has no JSON detail.
    }
    return detail;
}

const AUDIO_ERROR_MESSAGES = {
    1: "Playback was cancelled.",
    2: "Could not load this track. Check your connection and try again.",
    3: "This track could not be decoded by your browser.",
    4: "This track could not be played. Its format may not be supported, or server transcoding failed.",
};

function audioErrorMessage(error) {
    if (error && AUDIO_ERROR_MESSAGES[error.code]) {
        return AUDIO_ERROR_MESSAGES[error.code];
    }
    return "Could not play this track.";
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

function formatFileType(format) {
    if (format == null) {
        return "—";
    }
    const value = String(format).trim().toUpperCase();
    return value || "—";
}

function normalizedDiscNumber(track) {
    const raw = track ? track.disc_number : null;
    const number = raw == null ? NaN : Number(raw);
    return Number.isInteger(number) && number > 0 ? number : 1;
}

function normalizedTrackNumber(track) {
    const raw = track ? track.track_number : null;
    const number = raw == null ? NaN : Number(raw);
    return Number.isInteger(number) && number >= 0 ? number : null;
}

function compareNames(a, b) {
    return (a || "").localeCompare(b || "", undefined, { sensitivity: "base" });
}

function compareTrackNumbers(a, b) {
    const an = normalizedTrackNumber(a);
    const bn = normalizedTrackNumber(b);
    if (an === bn) {
        return 0;
    }
    if (an === null) {
        return 1;
    }
    if (bn === null) {
        return -1;
    }
    return an - bn;
}

function compareAlbumTracks(a, b) {
    return (
        normalizedDiscNumber(a) - normalizedDiscNumber(b) ||
        compareTrackNumbers(a, b) ||
        compareNames(a && a.title, b && b.title) ||
        String((a && a.id) || "").localeCompare(String((b && b.id) || ""))
    );
}

function sortAlbumTracks(tracks) {
    return [...tracks].sort(compareAlbumTracks);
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
            normalizedDiscNumber(a) - normalizedDiscNumber(b) ||
            compareTrackNumbers(a, b) ||
            compareNames(a.title, b.title) ||
            String(a.id || "").localeCompare(String(b.id || ""))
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

const ViewToggle = {
    props: {
        modelValue: { type: String, default: DEFAULT_LAYOUT },
    },
    emits: ["update:modelValue"],
    components: { LucideIcon },
    delimiters: ["[[", "]]"],
    template: `
        <div class="view-toggle" role="group" aria-label="Layout">
            <button
                type="button"
                class="view-toggle-btn"
                :class="{ active: modelValue === 'list' }"
                :aria-pressed="modelValue === 'list'"
                title="List view"
                aria-label="List view"
                @click="$emit('update:modelValue', 'list')"
            >
                <lucide-icon name="list" :size="16"></lucide-icon>
            </button>
            <button
                type="button"
                class="view-toggle-btn"
                :class="{ active: modelValue === 'cards' }"
                :aria-pressed="modelValue === 'cards'"
                title="Card view"
                aria-label="Card view"
                @click="$emit('update:modelValue', 'cards')"
            >
                <lucide-icon name="layout-grid" :size="16"></lucide-icon>
            </button>
        </div>
    `,
};

const SearchField = {
    props: {
        modelValue: { type: String, default: "" },
        placeholder: { type: String, default: "" },
    },
    emits: ["update:modelValue", "search"],
    components: { LucideIcon },
    delimiters: ["[[", "]]"],
    template: `
        <div class="search-field">
            <input
                ref="input"
                type="text"
                :value="modelValue"
                :placeholder="placeholder"
                @input="onInput"
            >
            <button
                v-if="modelValue"
                type="button"
                class="search-clear"
                title="Clear search"
                aria-label="Clear search"
                @click="clear"
            >
                <lucide-icon name="x" :size="15"></lucide-icon>
            </button>
        </div>
    `,
    methods: {
        onInput(event) {
            this.$emit("update:modelValue", event.target.value);
            this.$emit("search");
        },
        clear() {
            this.$emit("update:modelValue", "");
            this.$emit("search");
            this.$refs.input.focus();
        },
    },
};

const TrackCard = {
    components: { LucideIcon },
    delimiters: ["[[", "]]"],
    props: {
        track: { type: Object, required: true },
        active: { type: Boolean, default: false },
        queued: { type: Boolean, default: false },
        showArtists: { type: Boolean, default: true },
        showAlbum: { type: Boolean, default: true },
        showDuration: { type: Boolean, default: false },
        showNumber: { type: Boolean, default: false },
        reorderable: { type: Boolean, default: false },
        canMoveUp: { type: Boolean, default: false },
        canMoveDown: { type: Boolean, default: false },
    },
    emits: [
        "play",
        "add-to-playlist",
        "enqueue",
        "open-artist",
        "open-album",
        "move",
        "remove",
    ],
    methods: {
        artwork(track) {
            if (!track) {
                return null;
            }
            const albumId = track.album_id || (track.album && track.album.id);
            return albumId ? `/albums/${albumId}/artwork` : null;
        },
        onArtworkError(event) {
            event.target.src = FALLBACK_ARTWORK;
        },
        durationLabel(track) {
            return track.duration != null
                ? formatTime(Number(track.duration))
                : "—";
        },
        fileTypeLabel(track) {
            return formatFileType(track.format);
        },
    },
    template: `
        <article class="track-card" :class="{ active }">
            <div class="track-card-art">
                <lucide-icon name="disc-3" :size="38"></lucide-icon>
                <img
                    v-if="artwork(track)"
                    :src="artwork(track)"
                    alt=""
                    loading="lazy"
                    @error="onArtworkError"
                >
                <button
                    type="button"
                    class="track-card-play"
                    :aria-label="'Play ' + track.title"
                    @click="$emit('play', track)"
                ></button>
                <span
                    v-if="active"
                    class="track-card-playing"
                    role="img"
                    aria-label="Now playing"
                ><lucide-icon name="play" :size="14"></lucide-icon></span>
                <span
                    v-if="showNumber && track.track_number != null"
                    class="track-card-number"
                >[[ track.track_number ]]</span>
                <div class="track-card-actions" @click.stop>
                    <button
                        v-if="reorderable"
                        type="button"
                        class="card-action-btn"
                        :disabled="!canMoveUp"
                        title="Move up"
                        aria-label="Move up"
                        @click="$emit('move', -1)"
                    ><lucide-icon name="chevron-up" :size="15"></lucide-icon></button>
                    <button
                        v-if="reorderable"
                        type="button"
                        class="card-action-btn"
                        :disabled="!canMoveDown"
                        title="Move down"
                        aria-label="Move down"
                        @click="$emit('move', 1)"
                    ><lucide-icon name="chevron-down" :size="15"></lucide-icon></button>
                    <button
                        type="button"
                        class="card-action-btn"
                        title="Add to playlist"
                        aria-label="Add to playlist"
                        @click="$emit('add-to-playlist', track)"
                    ><lucide-icon name="list-music" :size="15"></lucide-icon></button>
                    <button
                        type="button"
                        class="card-action-btn"
                        :class="{ queued }"
                        :disabled="queued"
                        :title="queued ? 'In queue' : 'Add to queue'"
                        :aria-label="queued ? 'In queue' : 'Add to queue'"
                        @click="$emit('enqueue', track)"
                    ><lucide-icon :name="queued ? 'check' : 'list-plus'" :size="15"></lucide-icon></button>
                    <button
                        v-if="reorderable"
                        type="button"
                        class="card-action-btn danger"
                        title="Remove from playlist"
                        aria-label="Remove from playlist"
                        @click="$emit('remove', track)"
                    ><lucide-icon name="x" :size="15"></lucide-icon></button>
                </div>
            </div>
            <div class="track-card-meta">
                <span class="track-card-title" @click="$emit('play', track)">
                    [[ track.title ]]
                </span>
                <span v-if="showArtists" class="track-card-line">
                    <template v-if="(track.artists || []).length">
                        <template v-for="(a, index) in track.artists" :key="a.id">
                            <span v-if="index">, </span>
                            <a
                                class="artist-link"
                                href="#"
                                @click.prevent.stop="$emit('open-artist', a.id)"
                            >[[ a.name ]]</a>
                        </template>
                    </template>
                    <span v-else>—</span>
                </span>
                <span
                    v-if="(showAlbum && track.album) || showDuration"
                    class="track-card-line track-card-line-split"
                >
                    <a
                        v-if="showAlbum && track.album"
                        class="text-link"
                        href="#"
                        @click.prevent.stop="$emit('open-album', track.album.id)"
                    >[[ track.album.title ]]</a>
                    <span v-if="showDuration" class="track-card-duration">
                        [[ durationLabel(track) ]]
                    </span>
                </span>
                <span class="track-card-line track-card-quality">
                    [[ fileTypeLabel(track) ]]
                </span>
            </div>
        </article>
    `,
};

const app = createApp({
    // Use [[ ]] so Jinja2 (server-side) and Vue don't clash on {{ }}.
    delimiters: ["[[", "]]"],
    components: { LucideIcon, ViewToggle, SearchField, TrackCard },
    data() {
        return {
            view: { kind: "welcome", id: null },
            homeOverview: null,
            homeLoading: false,
            homeError: null,
            homeSlideIndex: 0,
            homeSlideTimer: null,
            shufflingAll: false,
            playingAlbumId: null,
            views: {
                albums: initialView(),
                artists: initialView(),
                tracks: initialView(),
            },
            pageSize: loadPageSize(),
            pageSizeOptions: PAGE_SIZES,
            layout: loadLayout(),
            cardColumns: loadCardColumns(),
            alphabet: ALPHABET,
            themes: THEMES,
            theme: initialTheme.family,
            themeMode: initialTheme.mode,
            settingsTab: SETTINGS_TABS[0],
            genres: [],
            genresLoading: false,
            genresError: null,
            activeGenreName: null,
            genreView: initialView(),
            albumDetail: null,
            albumError: null,
            artistDetail: null,
            artistError: null,
            playlists: [],
            playlistsLoading: false,
            playlistsError: null,
            playlistDetail: null,
            playlistError: null,
            playlistNotice: null,
            playlistModalOpen: false,
            playlistModalMode: "create",
            playlistModalPlaylistId: null,
            playlistModalName: "",
            playlistModalDescription: "",
            playlistModalError: null,
            playlistModalSaving: false,
            playlistModalPendingTrack: null,
            playlistModalSaveTarget: "new",
            playlistModalTargetId: "",
            addToPlaylistOpen: false,
            addToPlaylistTrack: null,
            addToPlaylistSavingId: null,
            addToPlaylistError: null,
            toast: null,
            toastTimer: null,
            refreshing: false,
            refreshResult: null,
            refreshError: null,
            libraryEvents: null,
            handledRefreshIds: [],
            libraryRefreshing: false,
            libraryRefreshFlash: false,
            libraryRefreshTimeout: null,
            libraryRefreshFlashTimer: null,
            musicDir: null,
            librarySettingsSource: null,
            librarySettingsExists: false,
            librarySettingsLoading: false,
            librarySettingsError: null,
            folderPickerOpen: false,
            folderPathInput: "",
            folderBrowser: { path: "", parent: null, directories: [], roots: [] },
            folderPickerLoading: false,
            folderPickerError: null,
            folderPickerRequestId: 0,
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
            lyricsSynced: false,
            lyricsLines: [],
            lyricsActiveIndex: -1,
            lyricsCache: {},
            shortcutGroups: SHORTCUT_GROUPS,
            shortcutsOpen: false,
            shortcutsLastFocus: null,
            paletteOpen: false,
            paletteQuery: "",
            paletteSelectedIndex: 0,
            paletteLoading: false,
            paletteError: null,
            paletteTrackResults: [],
            paletteAlbumResults: [],
            paletteArtistResults: [],
            paletteRequestId: 0,
            paletteSearchTimer: null,
            paletteLastFocus: null,
            chordPending: null,
            chordTimer: null,
        };
    },
    created() {
        this.applyTheme();
        this.applyCardColumns();
    },
    mounted() {
        window.addEventListener("hashchange", () => this.applyRoute());
        window.addEventListener("keydown", this.onGlobalKeydown);
        this.loadLibrarySettings();
        this.connectLibraryEvents();
        this.applyRoute();
    },
    beforeUnmount() {
        window.removeEventListener("keydown", this.onGlobalKeydown);
        this.stopHomeSlider();
        this.stopLyricsSync();
        this.disconnectLibraryEvents();
        this.clearLibraryRefreshing();
        this.clearLibraryRefreshFlash();
        if (this.paletteSearchTimer) {
            clearTimeout(this.paletteSearchTimer);
            this.paletteSearchTimer = null;
        }
        if (this.chordTimer) {
            clearTimeout(this.chordTimer);
            this.chordTimer = null;
        }
        if (this.toastTimer) {
            clearTimeout(this.toastTimer);
            this.toastTimer = null;
        }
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
        layoutModel: {
            get() {
                return this.layout;
            },
            set(mode) {
                if (!LAYOUTS.includes(mode) || mode === this.layout) {
                    return;
                }
                this.layout = mode;
                try {
                    window.localStorage.setItem(LAYOUT_KEY, mode);
                } catch (err) {
                    // Keep the choice for this session if storage is unavailable.
                }
            },
        },
        themeFixedMode() {
            const family = THEMES.find((theme) => theme.id === this.theme) || THEMES[0];
            return family.fixedMode || null;
        },
        cardColumnsIndex() {
            const index = CARD_COLUMN_OPTIONS.indexOf(this.cardColumns);
            return index === -1
                ? CARD_COLUMN_OPTIONS.indexOf(DEFAULT_CARD_COLUMNS)
                : index;
        },
        homeSlideAlbums() {
            return (this.homeOverview && this.homeOverview.slider_albums) || [];
        },
        homeSlideAlbum() {
            if (!this.homeSlideAlbums.length) {
                return null;
            }
            return this.homeSlideAlbums[this.homeSlideIndex % this.homeSlideAlbums.length];
        },
        albumDiscGroups() {
            const tracks = (this.albumDetail && this.albumDetail.tracks) || [];
            const groups = [];
            const byDisc = new Map();
            for (const track of tracks) {
                const disc = normalizedDiscNumber(track);
                let group = byDisc.get(disc);
                if (!group) {
                    group = { number: disc, tracks: [] };
                    byDisc.set(disc, group);
                    groups.push(group);
                }
                group.tracks.push(track);
            }
            return groups;
        },
        albumHasMultipleDiscs() {
            return this.albumDiscGroups.length > 1;
        },
        lyricsNowPlaying() {
            return (
                this.lyricsOpen &&
                this.lyricsSynced &&
                this.lyricsLines.length > 0 &&
                this.isPlaying
            );
        },
        currentLyricLine() {
            if (!this.lyricsLines.length) {
                return null;
            }
            if (this.lyricsActiveIndex < 0) {
                return { time: this.lyricsLines[0].time, text: "…" };
            }
            return this.lyricsLines[this.lyricsActiveIndex] || this.lyricsLines[0];
        },
        lyricsBeforeSlots() {
            const lines = this.lyricsLines;
            const index = this.lyricsActiveIndex;
            const slots = [null, null];
            if (index > 1) {
                slots[0] = lines[index - 2] || null;
            }
            if (index > 0) {
                slots[1] = lines[index - 1] || null;
            }
            return slots;
        },
        lyricsAfterSlots() {
            const lines = this.lyricsLines;
            const start = Math.max(this.lyricsActiveIndex + 1, 0);
            return [lines[start] || null, lines[start + 1] || null];
        },
        playlistModalTitle() {
            if (this.playlistModalMode === "save-queue") {
                return "Save current queue";
            }
            if (this.playlistModalMode === "edit") {
                return "Rename playlist";
            }
            if (this.playlistModalMode === "delete") {
                return "Delete playlist";
            }
            return "New playlist";
        },
        playlistModalSubmitLabel() {
            if (this.playlistModalMode === "delete") {
                return "Delete";
            }
            if (this.playlistModalMode === "save-queue") {
                return this.playlistModalSaveTarget === "existing"
                    ? "Add to playlist"
                    : "Save";
            }
            if (this.playlistModalMode === "edit") {
                return "Save";
            }
            return "Create";
        },
        playlistModalSavingLabel() {
            if (this.playlistModalMode === "delete") {
                return "Deleting…";
            }
            if (
                this.playlistModalMode === "save-queue" &&
                this.playlistModalSaveTarget === "existing"
            ) {
                return "Adding…";
            }
            return "Saving…";
        },
        addToPlaylistChoices() {
            const currentPlaylistId =
                this.view.kind === "playlist" ? this.view.id : null;
            return this.playlists.filter((pl) => pl.id !== currentPlaylistId);
        },
        paletteCommands() {
            const commands = [
                {
                    key: "nav-home",
                    category: "Navigate",
                    title: "Go to Home",
                    subtitle: "Open your library dashboard",
                    icon: "house",
                    keywords: "home dashboard overview",
                    shortcut: "G then H",
                    always: true,
                    run: () => this.goHome(),
                },
                {
                    key: "nav-songs",
                    category: "Navigate",
                    title: "Go to Songs",
                    subtitle: "Browse every track in your library",
                    icon: "music",
                    keywords: "songs tracks music library all",
                    shortcut: "G then S",
                    always: true,
                    run: () => this.goSongs(),
                },
                {
                    key: "nav-albums",
                    category: "Navigate",
                    title: "Go to Albums",
                    subtitle: "Browse albums and releases",
                    icon: "disc-3",
                    keywords: "albums releases records",
                    shortcut: "G then A",
                    always: true,
                    run: () => this.goAlbums(),
                },
                {
                    key: "nav-artists",
                    category: "Navigate",
                    title: "Go to Artists",
                    subtitle: "Browse artists in your library",
                    icon: "mic-vocal",
                    keywords: "artists bands singers performers",
                    shortcut: "G then R",
                    always: true,
                    run: () => this.goArtists(),
                },
                {
                    key: "nav-genres",
                    category: "Navigate",
                    title: "Go to Genres",
                    subtitle: "Browse music by genre",
                    icon: "music-2",
                    keywords: "genres styles categories",
                    shortcut: "G then G",
                    always: true,
                    run: () => this.goGenres(),
                },
                {
                    key: "nav-playlists",
                    category: "Navigate",
                    title: "Go to Playlists",
                    subtitle: "Browse your saved playlists",
                    icon: "list-music",
                    keywords: "playlists mixes collections",
                    shortcut: "G then P",
                    always: true,
                    run: () => this.goPlaylists(),
                },
                {
                    key: "nav-settings",
                    category: "Navigate",
                    title: "Go to Settings",
                    subtitle: "Themes, library folder and refresh controls",
                    icon: "settings",
                    keywords: "settings preferences options themes library",
                    shortcut: "G then ,",
                    always: true,
                    run: () => this.goSettings(),
                },
                {
                    key: "playback-toggle",
                    category: "Playback",
                    title: "Play / Pause",
                    subtitle: this.currentTrack
                        ? `Now playing: ${this.currentTrack.title}`
                        : "Nothing playing",
                    icon: this.isPlaying ? "pause" : "play",
                    keywords: "play pause toggle music playback stop start",
                    shortcut: "Space",
                    always: true,
                    run: () => this.togglePlay(),
                },
                {
                    key: "playback-next",
                    category: "Playback",
                    title: "Next track",
                    subtitle: "Skip to the next track in the queue",
                    icon: "skip-forward",
                    keywords: "next skip forward track",
                    shortcut: "Shift+Right",
                    always: true,
                    run: () => this.next(),
                },
                {
                    key: "playback-prev",
                    category: "Playback",
                    title: "Previous track",
                    subtitle: "Go back to the previous track",
                    icon: "skip-back",
                    keywords: "previous prev back track",
                    shortcut: "Shift+Left",
                    always: true,
                    run: () => this.prev(),
                },
                {
                    key: "playback-shuffle",
                    category: "Playback",
                    title: "Toggle shuffle",
                    subtitle: this.isShuffled ? "Shuffle is on" : "Shuffle is off",
                    icon: "shuffle",
                    keywords: "shuffle random toggle playback",
                    shortcut: "S",
                    always: true,
                    run: () => this.toggleShuffle(),
                },
                {
                    key: "playback-lyrics",
                    category: "Playback",
                    title: "Show lyrics",
                    subtitle: this.currentTrack
                        ? this.currentTrack.title
                        : "Start a track to read its lyrics",
                    icon: "scroll-text",
                    keywords: "lyrics words text karaoke",
                    shortcut: "L",
                    always: true,
                    run: () => this.openLyrics(),
                },
                {
                    key: "playback-shuffle-all",
                    category: "Playback",
                    title: "Shuffle all tracks",
                    subtitle: "Play your whole library in random order",
                    icon: "dices",
                    keywords: "shuffle all random library play everything",
                    always: true,
                    run: () => this.shuffleAll(),
                },
                {
                    key: "library-refresh",
                    category: "Library",
                    title: "Refresh library",
                    subtitle: "Rescan your music folder for changes",
                    icon: "refresh-cw",
                    keywords: "refresh rescan reload update library",
                    always: true,
                    run: () => this.refreshLibrary(),
                },
                {
                    key: "library-folder",
                    category: "Library",
                    title: "Choose music folder",
                    subtitle: "Browse and import a different folder",
                    icon: "folder-open",
                    keywords: "choose folder directory import library music",
                    always: true,
                    run: () => this.openFolderPicker(),
                },
                {
                    key: "playlist-new",
                    category: "Playlists",
                    title: "New playlist",
                    subtitle: "Create an empty playlist",
                    icon: "plus",
                    keywords: "new create playlist",
                    always: true,
                    run: () => this.openCreatePlaylist(),
                },
            ];

            if (this.queueTracks.length) {
                commands.push({
                    key: "playlist-save-queue",
                    category: "Playlists",
                    title: "Save queue as playlist",
                    subtitle: `${this.countLabel(this.queueTracks.length, "track")} in the queue`,
                    icon: "bookmark-plus",
                    keywords: "save queue playlist current",
                    run: () => this.saveCurrentQueue(),
                });
            }
            if (this.currentTrack) {
                commands.push({
                    key: "playlist-add-current",
                    category: "Playlists",
                    title: "Add current track to playlist",
                    subtitle: this.currentTrack.title,
                    icon: "list-plus",
                    keywords: "add current track playlist song",
                    run: () => this.openAddToPlaylist(this.currentTrack),
                });
            }
            for (const playlist of this.playlists) {
                commands.push({
                    key: `open-playlist-${playlist.id}`,
                    kind: "playlist-open",
                    category: "Playlists",
                    title: playlist.name,
                    subtitle: `${this.countLabel(playlist.track_count || 0, "track")}${
                        playlist.description ? ` · ${playlist.description}` : ""
                    }`,
                    icon: "list-music",
                    keywords: `playlist ${playlist.name} ${playlist.description || ""}`,
                    run: () => this.openPlaylist(playlist.id),
                });
            }

            if (!this.themeFixedMode) {
                commands.push({
                    key: "appearance-toggle-mode",
                    category: "Appearance",
                    title: "Toggle light/dark mode",
                    subtitle: `Current mode: ${this.themeMode === "dark" ? "Dark" : "Light"}`,
                    icon: this.themeMode === "dark" ? "sun" : "moon",
                    keywords: "toggle theme appearance dark light mode",
                    shortcut: "T",
                    always: true,
                    run: () => this.toggleThemeMode(),
                });
            }
            for (const theme of THEMES) {
                commands.push({
                    key: `theme-${theme.id}`,
                    category: "Appearance",
                    title: `Use theme: ${theme.label}`,
                    subtitle: theme.description,
                    icon: "palette",
                    keywords: `theme palette color appearance ${theme.id} ${theme.label}`,
                    run: () => this.setTheme(theme.id),
                });
            }

            commands.push({
                key: "help-shortcuts",
                category: "Help",
                title: "Show keyboard shortcuts",
                subtitle: "See every shortcut available in TuneVault",
                icon: "keyboard",
                keywords: "help keyboard shortcuts hotkeys keys",
                shortcut: "?",
                always: true,
                run: () => this.openShortcuts(),
            });
            return commands;
        },
        paletteItems() {
            const query = (this.paletteQuery || "").trim().toLowerCase();
            const commands = this.paletteCommands;
            let items;
            if (!query) {
                items = commands.filter((item) => item.always);
            } else {
                const matched = commands
                    .map((item) => ({ item, score: paletteMatchScore(item, query) }))
                    .filter((entry) => entry.score > 0)
                    .sort((a, b) => b.score - a.score)
                    .map((entry) => entry.item);
                const playlistMatches = [];
                items = [];
                for (const item of matched) {
                    if (item.kind === "playlist-open") {
                        if (playlistMatches.length < PALETTE_SEARCH_LIMIT) {
                            playlistMatches.push(item);
                        }
                    } else {
                        items.push(item);
                    }
                }
                items.push(...playlistMatches);

                const trackResults = this.paletteTrackResults;
                for (const track of trackResults) {
                    const subtitle = [
                        this.artistsOf(track),
                        track.album && track.album.title,
                    ]
                        .filter(Boolean)
                        .join(" · ");
                    items.push({
                        key: `track-${track.id}`,
                        category: "Tracks",
                        title: track.title,
                        subtitle: subtitle || "Track",
                        icon: "music",
                        run: () => this.playTrack(track, trackResults),
                    });
                }
                for (const album of this.paletteAlbumResults) {
                    items.push({
                        key: `album-${album.id}`,
                        category: "Albums",
                        title: album.title,
                        subtitle: `Album · ${this.albumByline(album)}`,
                        icon: "disc-3",
                        run: () => this.openAlbum(album.id),
                    });
                }
                for (const artist of this.paletteArtistResults) {
                    items.push({
                        key: `artist-${artist.id}`,
                        category: "Artists",
                        title: artist.name,
                        subtitle: "Artist",
                        icon: "mic-vocal",
                        run: () => this.openArtist(artist.id),
                    });
                }
                const genreMatches = (this.genres || [])
                    .filter((genre) =>
                        (genre.name || "").toLowerCase().includes(query)
                    )
                    .slice(0, PALETTE_SEARCH_LIMIT);
                for (const genre of genreMatches) {
                    items.push({
                        key: `genre-${genre.id || genre.name}`,
                        category: "Genres",
                        title: genre.name,
                        subtitle: this.countLabel(
                            genre.track_count || 0,
                            "track"
                        ),
                        icon: "music-2",
                        run: () => this.openGenre(genre.name),
                    });
                }
            }
            return items.map((item, index) => ({ ...item, index }));
        },
        paletteSections() {
            const sections = [];
            const byCategory = new Map();
            for (const item of this.paletteItems) {
                let section = byCategory.get(item.category);
                if (!section) {
                    section = { category: item.category, items: [] };
                    byCategory.set(item.category, section);
                    sections.push(section);
                }
                section.items.push(item);
            }
            return sections;
        },
        paletteItemCount() {
            return this.paletteItems.length;
        },
        paletteActiveDescendant() {
            if (!this.paletteOpen || !this.paletteItems.length) {
                return null;
            }
            const index = Math.min(
                this.paletteSelectedIndex,
                this.paletteItems.length - 1
            );
            return `palette-option-${index}`;
        },
    },
    watch: {
        "currentTrack.id"() {
            if (this.lyricsOpen && this.currentTrack) {
                this.lyricsActiveIndex = -1;
                this.loadLyrics(this.currentTrack);
            }
        },
        paletteItemCount(count) {
            if (this.paletteSelectedIndex >= count) {
                this.paletteSelectedIndex = Math.max(0, count - 1);
            }
            if (this.paletteOpen) {
                this.scrollPaletteSelection();
            }
        },
        paletteSelectedIndex() {
            if (this.paletteOpen) {
                this.scrollPaletteSelection();
            }
        },
    },
    methods: {
        // ---------- theme ----------
        applyTheme() {
            const family = THEMES.find((theme) => theme.id === this.theme) || THEMES[0];
            if (family.fixedMode) {
                this.themeMode = family.fixedMode;
            }
            const themeId = family.fixedMode
                ? family.theme
                : family[this.themeMode] || family.dark;
            document.documentElement.dataset.theme = themeId;
            try {
                window.localStorage.setItem(THEME_KEY, family.id);
                window.localStorage.setItem(THEME_MODE_KEY, this.themeMode);
            } catch (err) {
                // Persisting the selection is best-effort.
            }
        },
        setTheme(familyId) {
            const family = THEMES.find((theme) => theme.id === familyId);
            if (!family) {
                return;
            }
            this.theme = familyId;
            if (family.fixedMode) {
                this.themeMode = family.fixedMode;
            }
            this.applyTheme();
        },
        setThemeMode(mode) {
            if (this.themeFixedMode || (mode !== "dark" && mode !== "light")) {
                return;
            }
            this.themeMode = mode;
            this.applyTheme();
        },
        toggleThemeMode() {
            this.setThemeMode(this.themeMode === "dark" ? "light" : "dark");
        },

        // ---------- card grid size ----------
        applyCardColumns() {
            document.documentElement.dataset.cardColumns = String(this.cardColumns);
        },
        setCardColumnsIndex(index) {
            const columns = CARD_COLUMN_OPTIONS[Number(index)];
            if (!columns || columns === this.cardColumns) {
                return;
            }
            this.cardColumns = columns;
            this.applyCardColumns();
            try {
                window.localStorage.setItem(CARD_COLUMNS_KEY, String(columns));
            } catch (err) {
                // Keep the choice for this session if storage is unavailable.
            }
        },

        // ---------- settings tabs ----------
        setSettingsTab(tab) {
            if (!SETTINGS_TABS.includes(tab)) {
                return;
            }
            this.settingsTab = tab;
        },
        onSettingsTabKeydown(event) {
            const keys = ["ArrowLeft", "ArrowRight", "Home", "End"];
            if (!keys.includes(event.key)) {
                return;
            }
            event.preventDefault();
            let index = SETTINGS_TABS.indexOf(this.settingsTab);
            if (event.key === "Home") {
                index = 0;
            } else if (event.key === "End") {
                index = SETTINGS_TABS.length - 1;
            } else if (event.key === "ArrowRight") {
                index = (index + 1) % SETTINGS_TABS.length;
            } else {
                index = (index - 1 + SETTINGS_TABS.length) % SETTINGS_TABS.length;
            }
            this.settingsTab = SETTINGS_TABS[index];
            const tabs = event.currentTarget.querySelectorAll('[role="tab"]');
            if (tabs[index]) {
                tabs[index].focus();
            }
        },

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
            if ((match = hash.match(/^#\/playlists\/([0-9a-f-]+)$/i))) {
                return { kind: "playlist", id: match[1] };
            }
            if (hash.startsWith("#/playlists")) {
                return { kind: "playlists", id: null };
            }
            if (hash.startsWith("#/settings")) {
                return { kind: "settings", id: null };
            }
            if (hash.startsWith("#/songs")) {
                return { kind: "songs", id: null };
            }
            return { kind: "welcome", id: null };
        },
        async applyRoute() {
            if (this.paletteOpen) {
                this.closePalette(false);
            }
            if (this.shortcutsOpen) {
                this.closeShortcuts(false);
            }
            if (this.addToPlaylistOpen) {
                this.closeAddToPlaylist();
            }
            if (this.playlistModalOpen) {
                this.closePlaylistModal();
            }
            this.stopHomeSlider();
            this.view = this.parseHash();
            if (this.view.kind === "welcome") {
                await this.loadHome();
            } else if (this.view.kind === "songs") {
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
            } else if (this.view.kind === "playlists") {
                await this.ensurePlaylists();
            } else if (this.view.kind === "playlist") {
                await this.loadPlaylistDetail(this.view.id);
            }
        },
        goHome() {
            window.location.hash = "#/";
        },
        goSongs() {
            window.location.hash = "#/songs";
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
        goSettings() {
            window.location.hash = "#/settings";
        },

        // ---------- command palette & keyboard shortcuts ----------
        openPalette() {
            if (this.paletteOpen) {
                return;
            }
            this.paletteLastFocus = document.activeElement;
            if (this.shortcutsOpen) {
                this.closeShortcuts(false);
            }
            if (this.folderPickerOpen) {
                this.closeFolderPicker();
            }
            if (this.addToPlaylistOpen) {
                this.closeAddToPlaylist();
            }
            if (this.playlistModalOpen) {
                this.closePlaylistModal();
            }
            if (this.lyricsOpen) {
                this.closeLyrics();
            }
            this.cancelChord();
            if (this.paletteSearchTimer) {
                clearTimeout(this.paletteSearchTimer);
                this.paletteSearchTimer = null;
            }
            this.paletteRequestId += 1;
            this.paletteOpen = true;
            this.paletteQuery = "";
            this.paletteSelectedIndex = 0;
            this.paletteLoading = false;
            this.paletteError = null;
            this.paletteTrackResults = [];
            this.paletteAlbumResults = [];
            this.paletteArtistResults = [];
            this.ensureGenres();
            this.ensurePlaylists();
            this.$nextTick(() => {
                const input = this.$refs.paletteInput;
                if (input && typeof input.focus === "function") {
                    input.focus();
                }
            });
        },
        closePalette(restoreFocus = true) {
            this.paletteOpen = false;
            if (this.paletteSearchTimer) {
                clearTimeout(this.paletteSearchTimer);
                this.paletteSearchTimer = null;
            }
            this.paletteRequestId += 1;
            this.paletteQuery = "";
            this.paletteSelectedIndex = 0;
            this.paletteLoading = false;
            this.paletteError = null;
            this.paletteTrackResults = [];
            this.paletteAlbumResults = [];
            this.paletteArtistResults = [];
            const target = this.paletteLastFocus;
            this.paletteLastFocus = null;
            if (
                restoreFocus &&
                target &&
                target.isConnected &&
                typeof target.focus === "function"
            ) {
                this.$nextTick(() => {
                    if (target.isConnected) {
                        target.focus();
                    }
                });
            }
        },
        onPaletteInput(event) {
            const value = event && event.target ? event.target.value : "";
            this.paletteQuery = value;
            this.paletteSelectedIndex = 0;
            this.paletteError = null;
            if (this.paletteSearchTimer) {
                clearTimeout(this.paletteSearchTimer);
                this.paletteSearchTimer = null;
            }
            this.paletteRequestId += 1;
            this.paletteTrackResults = [];
            this.paletteAlbumResults = [];
            this.paletteArtistResults = [];
            const query = value.trim();
            if (!query) {
                this.paletteLoading = false;
                return;
            }
            this.paletteLoading = true;
            this.paletteSearchTimer = setTimeout(() => {
                this.paletteSearchTimer = null;
                this.searchPaletteContent(query);
            }, PALETTE_DEBOUNCE_MS);
        },
        async searchPaletteContent(query) {
            const requestId = ++this.paletteRequestId;
            this.paletteLoading = true;
            this.paletteError = null;
            try {
                const [tracksRes, albumsRes, artistsRes] = await Promise.all([
                    fetch(
                        buildUrl("tracks", {
                            search: query,
                            limit: PALETTE_SEARCH_LIMIT,
                        })
                    ),
                    fetch(
                        buildUrl("albums", {
                            search: query,
                            limit: PALETTE_SEARCH_LIMIT,
                        })
                    ),
                    fetch(
                        buildUrl("artists", {
                            search: query,
                            limit: PALETTE_SEARCH_LIMIT,
                        })
                    ),
                ]);
                if (requestId !== this.paletteRequestId) {
                    return;
                }
                const failed = [tracksRes, albumsRes, artistsRes].find(
                    (res) => !res.ok
                );
                if (failed) {
                    throw new Error(`Search failed (${failed.status})`);
                }
                const [tracks, albums, artists] = await Promise.all([
                    tracksRes.json(),
                    albumsRes.json(),
                    artistsRes.json(),
                ]);
                if (requestId !== this.paletteRequestId) {
                    return;
                }
                this.paletteTrackResults = tracks;
                this.paletteAlbumResults = albums;
                this.paletteArtistResults = artists;
            } catch (err) {
                if (requestId !== this.paletteRequestId) {
                    return;
                }
                this.paletteTrackResults = [];
                this.paletteAlbumResults = [];
                this.paletteArtistResults = [];
                this.paletteError = err.message;
            } finally {
                if (requestId === this.paletteRequestId) {
                    this.paletteLoading = false;
                }
            }
        },
        setPaletteIndex(index) {
            if (typeof index !== "number") {
                return;
            }
            if (index !== this.paletteSelectedIndex) {
                this.paletteSelectedIndex = index;
            }
        },
        onPaletteKeydown(event) {
            if (event.isComposing) {
                return;
            }
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
                const count = this.paletteItems.length;
                if (!count) {
                    return;
                }
                event.preventDefault();
                event.stopPropagation();
                const delta = event.key === "ArrowDown" ? 1 : -1;
                this.paletteSelectedIndex =
                    (this.paletteSelectedIndex + delta + count) % count;
                return;
            }
            if (event.key === "Enter") {
                const item = this.paletteItems[this.paletteSelectedIndex];
                if (item) {
                    event.preventDefault();
                    event.stopPropagation();
                    this.selectPaletteItem(item);
                }
                return;
            }
            if (event.key === "Escape") {
                event.preventDefault();
                event.stopPropagation();
                this.closePalette();
                return;
            }
            if (event.key === "Tab") {
                event.preventDefault();
                event.stopPropagation();
            }
        },
        selectPaletteItem(item) {
            if (!item) {
                return;
            }
            const run = item.run;
            this.closePalette(false);
            if (typeof run === "function") {
                run();
            }
        },
        scrollPaletteSelection() {
            this.$nextTick(() => {
                const container = this.$refs.paletteResults;
                if (!container) {
                    return;
                }
                const option = container.querySelector(
                    `#palette-option-${this.paletteSelectedIndex}`
                );
                if (option && typeof option.scrollIntoView === "function") {
                    option.scrollIntoView({ block: "nearest" });
                }
            });
        },
        openShortcuts() {
            if (this.shortcutsOpen) {
                return;
            }
            this.cancelChord();
            this.shortcutsLastFocus = document.activeElement;
            this.shortcutsOpen = true;
            this.$nextTick(() => {
                const close = this.$refs.shortcutsClose;
                if (close && typeof close.focus === "function") {
                    close.focus();
                }
            });
        },
        closeShortcuts(restoreFocus = true) {
            this.shortcutsOpen = false;
            const target = this.shortcutsLastFocus;
            this.shortcutsLastFocus = null;
            if (
                restoreFocus &&
                target &&
                target.isConnected &&
                typeof target.focus === "function"
            ) {
                this.$nextTick(() => {
                    if (target.isConnected) {
                        target.focus();
                    }
                });
            }
        },
        startChord() {
            if (this.chordTimer) {
                clearTimeout(this.chordTimer);
            }
            this.chordPending = "g";
            this.chordTimer = setTimeout(() => {
                this.chordPending = null;
                this.chordTimer = null;
            }, CHORD_TIMEOUT_MS);
        },
        cancelChord() {
            if (this.chordTimer) {
                clearTimeout(this.chordTimer);
                this.chordTimer = null;
            }
            this.chordPending = null;
        },
        isEditableTarget(target) {
            if (!target || !target.tagName) {
                return false;
            }
            const tag = target.tagName.toLowerCase();
            return (
                tag === "input" ||
                tag === "textarea" ||
                tag === "select" ||
                !!target.isContentEditable
            );
        },
        isActivatableTarget(target) {
            if (!target || !target.tagName) {
                return false;
            }
            const tag = target.tagName.toLowerCase();
            return (
                tag === "button" ||
                tag === "a" ||
                target.getAttribute("role") === "button"
            );
        },
        onGlobalKeydown(event) {
            if (event.isComposing) {
                return;
            }
            const key = (event.key || "").toLowerCase();
            const mod = event.ctrlKey || event.metaKey;
            if (mod && !event.altKey && key === "k") {
                event.preventDefault();
                if (this.paletteOpen) {
                    this.closePalette();
                } else {
                    this.openPalette();
                }
                return;
            }
            if (this.paletteOpen) {
                if (event.key === "Escape") {
                    event.preventDefault();
                    this.closePalette();
                }
                return;
            }
            if (event.key === "Escape") {
                this.cancelChord();
                if (this.shortcutsOpen) {
                    this.closeShortcuts();
                } else if (this.folderPickerOpen) {
                    this.closeFolderPicker();
                } else if (this.addToPlaylistOpen) {
                    this.closeAddToPlaylist();
                } else if (this.playlistModalOpen) {
                    this.closePlaylistModal();
                } else if (this.lyricsOpen) {
                    this.closeLyrics();
                }
                return;
            }
            if (this.shortcutsOpen) {
                if (event.key === "?") {
                    event.preventDefault();
                    this.closeShortcuts();
                }
                return;
            }
            const target = event.target;
            if (this.isEditableTarget(target)) {
                return;
            }
            if (event.ctrlKey || event.metaKey || event.altKey) {
                return;
            }
            if (
                this.folderPickerOpen ||
                this.addToPlaylistOpen ||
                this.playlistModalOpen ||
                this.lyricsOpen
            ) {
                return;
            }
            if (this.chordPending === "g") {
                this.cancelChord();
                const destinations = {
                    h: () => this.goHome(),
                    s: () => this.goSongs(),
                    a: () => this.goAlbums(),
                    r: () => this.goArtists(),
                    g: () => this.goGenres(),
                    p: () => this.goPlaylists(),
                    ",": () => this.goSettings(),
                };
                const destination = destinations[key];
                if (destination) {
                    event.preventDefault();
                    destination();
                }
                return;
            }
            if (key === "g" && !event.shiftKey) {
                this.startChord();
                return;
            }
            if (event.key === "?") {
                event.preventDefault();
                this.openShortcuts();
                return;
            }
            if (key === "/") {
                event.preventDefault();
                this.openPalette();
                return;
            }
            if (event.key === " " || event.code === "Space") {
                if (this.isActivatableTarget(target)) {
                    return;
                }
                event.preventDefault();
                this.togglePlay();
                return;
            }
            if (event.shiftKey && event.key === "ArrowRight") {
                event.preventDefault();
                this.next();
                return;
            }
            if (event.shiftKey && event.key === "ArrowLeft") {
                event.preventDefault();
                this.prev();
                return;
            }
            if (!event.shiftKey && event.key === "ArrowRight") {
                if (this.currentTrack) {
                    event.preventDefault();
                    this.seekBy(5);
                }
                return;
            }
            if (!event.shiftKey && event.key === "ArrowLeft") {
                if (this.currentTrack) {
                    event.preventDefault();
                    this.seekBy(-5);
                }
                return;
            }
            if (event.key === "ArrowUp") {
                event.preventDefault();
                this.adjustVolume(0.05);
                return;
            }
            if (event.key === "ArrowDown") {
                event.preventDefault();
                this.adjustVolume(-0.05);
                return;
            }
            if (key === "l") {
                if (this.currentTrack || this.lyricsOpen) {
                    event.preventDefault();
                    this.toggleLyrics();
                }
                return;
            }
            if (key === "s") {
                event.preventDefault();
                this.toggleShuffle();
                return;
            }
            if (key === "t") {
                event.preventDefault();
                this.toggleThemeMode();
            }
        },

        // ---------- home / overview ----------
        async loadHome() {
            this.stopHomeSlider();
            this.homeSlideIndex = 0;
            this.homeLoading = true;
            this.homeError = null;
            try {
                const res = await fetch(API.overview);
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                this.homeOverview = await res.json();
                this.startHomeSlider();
            } catch (err) {
                this.homeError = err.message;
            } finally {
                this.homeLoading = false;
            }
        },
        startHomeSlider() {
            this.stopHomeSlider();
            const albums = this.homeSlideAlbums;
            if (albums.length < 2) {
                return;
            }
            this.homeSlideTimer = setInterval(() => {
                this.homeSlideIndex =
                    (this.homeSlideIndex + 1) % albums.length;
            }, HOME_SLIDE_INTERVAL);
        },
        stopHomeSlider() {
            if (this.homeSlideTimer) {
                clearInterval(this.homeSlideTimer);
                this.homeSlideTimer = null;
            }
        },
        setHomeSlide(index) {
            const albums = this.homeSlideAlbums;
            if (!albums.length) {
                return;
            }
            this.homeSlideIndex = index % albums.length;
            this.startHomeSlider();
        },
        greeting() {
            const hour = new Date().getHours();
            if (hour < 12) {
                return "Good morning";
            }
            if (hour < 18) {
                return "Good afternoon";
            }
            return "Good evening";
        },
        formatLibraryDuration(seconds) {
            const totalMinutes = Math.round((Number(seconds) || 0) / 60);
            if (totalMinutes < 60) {
                return `${totalMinutes} min`;
            }
            const hours = Math.floor(totalMinutes / 60);
            const minutes = totalMinutes % 60;
            return minutes ? `${hours} hr ${minutes} min` : `${hours} hr`;
        },
        homeHeroStyle() {
            const album = this.homeSlideAlbum;
            return album ? { "--home-art": `url(/albums/${album.id}/artwork)` } : {};
        },
        async shuffleAll() {
            if (this.shufflingAll) {
                return;
            }
            this.shufflingAll = true;
            try {
                const all = [];
                let offset = 0;
                let total = Infinity;
                while (all.length < total) {
                    const res = await fetch(
                        buildUrl("tracks", { offset, limit: 100 })
                    );
                    if (!res.ok) {
                        throw new Error(`request failed (${res.status})`);
                    }
                    const page = await res.json();
                    if (!page.length) {
                        break;
                    }
                    all.push(...page);
                    total =
                        Number(res.headers.get("x-total-count")) || all.length;
                    offset += page.length;
                }
                if (!all.length) {
                    this.showToast("No tracks to shuffle.");
                    return;
                }
                const shuffled = shuffle(all);
                this.playTrack(shuffled[0], shuffled);
            } catch (err) {
                this.showToast(err.message);
            } finally {
                this.shufflingAll = false;
            }
        },
        async fetchAlbum(id) {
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
            album.tracks = sortAlbumTracks(album.tracks).map((track) => ({
                ...track,
                album_id: album.id,
                album: albumBrief,
            }));
            return album;
        },
        async playAlbum(id) {
            if (this.playingAlbumId) {
                return;
            }
            this.playingAlbumId = id;
            try {
                const album = await this.fetchAlbum(id);
                if (!album.tracks.length) {
                    this.showToast("This album has no tracks.");
                    return;
                }
                this.playTrack(album.tracks[0], album.tracks);
            } catch (err) {
                this.showToast(err.message);
            } finally {
                this.playingAlbumId = null;
            }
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
            if (this.view.kind === "songs") {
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
                this.albumDetail = await this.fetchAlbum(id);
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
        // ---------- playlists ----------
        async ensurePlaylists() {
            if (!this.playlists.length && !this.playlistsLoading) {
                await this.loadPlaylists();
            }
        },
        async loadPlaylists() {
            this.playlistsLoading = true;
            this.playlistsError = null;
            try {
                const res = await fetch(API.playlists);
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                this.playlists = await res.json();
            } catch (err) {
                this.playlistsError = err.message;
            } finally {
                this.playlistsLoading = false;
            }
        },
        async loadPlaylistDetail(id) {
            this.playlistDetail = null;
            this.playlistError = null;
            this.playlistNotice = null;
            try {
                const res = await fetch(`${API.playlists}/${id}`);
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                this.playlistDetail = await res.json();
            } catch (err) {
                this.playlistError = err.message;
            }
        },
        openPlaylist(id) {
            window.location.hash = `#/playlists/${id}`;
        },
        playlistArtwork(playlist) {
            const tracks = (playlist && playlist.tracks) || [];
            const track = tracks.length ? tracks[0] : null;
            return this.albumArtwork(track);
        },
        playlistListArtwork(playlist) {
            const albumId = playlist && playlist.cover_album_id;
            return albumId ? `/albums/${albumId}/artwork` : null;
        },
        playlistBannerStyle(playlist) {
            const artwork = this.playlistArtwork(playlist);
            if (!artwork) {
                return {};
            }
            return { "--album-art": `url(${artwork})` };
        },
        openCreatePlaylist() {
            this.playlistModalMode = "create";
            this.playlistModalPlaylistId = null;
            this.playlistModalName = "";
            this.playlistModalDescription = "";
            this.playlistModalError = null;
            this.playlistModalPendingTrack = null;
            this.playlistModalOpen = true;
        },
        openEditPlaylist(playlist) {
            this.playlistModalMode = "edit";
            this.playlistModalPlaylistId = playlist.id;
            this.playlistModalName = playlist.name;
            this.playlistModalDescription = playlist.description || "";
            this.playlistModalError = null;
            this.playlistModalPendingTrack = null;
            this.playlistModalOpen = true;
        },
        openDeletePlaylist(playlist) {
            this.playlistModalMode = "delete";
            this.playlistModalPlaylistId = playlist.id;
            this.playlistModalName = playlist.name;
            this.playlistModalDescription = "";
            this.playlistModalError = null;
            this.playlistModalPendingTrack = null;
            this.playlistModalOpen = true;
        },
        openAddToPlaylist(track) {
            this.addToPlaylistTrack = track;
            this.addToPlaylistSavingId = null;
            this.addToPlaylistError = null;
            this.addToPlaylistOpen = true;
            this.loadPlaylists();
        },
        closeAddToPlaylist() {
            this.addToPlaylistOpen = false;
            this.addToPlaylistTrack = null;
            this.addToPlaylistSavingId = null;
            this.addToPlaylistError = null;
        },
        createPlaylistForTrack() {
            const track = this.addToPlaylistTrack;
            if (!track) {
                return;
            }
            this.closeAddToPlaylist();
            this.openCreatePlaylist();
            this.playlistModalPendingTrack = track;
        },
        async addTrackToPlaylist(playlist) {
            if (!this.addToPlaylistTrack || this.addToPlaylistSavingId) {
                return;
            }
            const track = this.addToPlaylistTrack;
            const before = playlist.track_count || 0;
            this.addToPlaylistSavingId = playlist.id;
            this.addToPlaylistError = null;
            try {
                const res = await fetch(`${API.playlists}/${playlist.id}/tracks`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ track_ids: [track.id] }),
                });
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                const updated = await res.json();
                const added = Math.max(0, updated.track_count - before);
                await this.loadPlaylists();
                if (this.playlistDetail && this.playlistDetail.id === playlist.id) {
                    await this.loadPlaylistDetail(playlist.id);
                }
                this.closeAddToPlaylist();
                this.showToast(
                    added
                        ? `Added “${track.title}” to “${playlist.name}”.`
                        : `“${track.title}” is already in “${playlist.name}”.`
                );
            } catch (err) {
                this.addToPlaylistError = err.message;
            } finally {
                this.addToPlaylistSavingId = null;
            }
        },
        closePlaylistModal() {
            this.playlistModalOpen = false;
            this.playlistModalPendingTrack = null;
        },
        async submitPlaylistModal() {
            if (this.playlistModalSaving) {
                return;
            }
            if (this.playlistModalMode === "save-queue") {
                return this.submitSaveQueue();
            }
            if (this.playlistModalMode === "delete") {
                return this.deletePlaylist({ id: this.playlistModalPlaylistId });
            }
            const name = this.playlistModalName.trim();
            if (!name) {
                this.playlistModalError = "Name is required.";
                return;
            }
            const pendingTrack = this.playlistModalPendingTrack;
            this.playlistModalSaving = true;
            this.playlistModalError = null;
            try {
                if (this.playlistModalMode === "edit") {
                    const res = await fetch(
                        `${API.playlists}/${this.playlistModalPlaylistId}`,
                        {
                            method: "PATCH",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({
                                name,
                                description: this.playlistModalDescription,
                            }),
                        }
                    );
                    if (!res.ok) {
                        throw new Error(`request failed (${res.status})`);
                    }
                    await this.loadPlaylists();
                    await this.loadPlaylistDetail(this.playlistModalPlaylistId);
                } else {
                    const res = await fetch(API.playlists, {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            name,
                            description: this.playlistModalDescription,
                            track_ids: pendingTrack ? [pendingTrack.id] : [],
                        }),
                    });
                    if (!res.ok) {
                        throw new Error(`request failed (${res.status})`);
                    }
                    const created = await res.json();
                    await this.loadPlaylists();
                    this.closePlaylistModal();
                    if (pendingTrack) {
                        this.showToast(
                            `Created “${created.name}” with “${pendingTrack.title}”.`
                        );
                    }
                    this.openPlaylist(created.id);
                    return;
                }
                this.closePlaylistModal();
            } catch (err) {
                this.playlistModalError = err.message;
            } finally {
                this.playlistModalSaving = false;
            }
        },
        saveCurrentQueue() {
            if (!this.queueTracks.length) {
                return;
            }
            this.playlistModalMode = "save-queue";
            this.playlistModalSaveTarget = "new";
            this.playlistModalTargetId = "";
            this.playlistModalName = "";
            this.playlistModalDescription = "";
            this.playlistModalError = null;
            this.playlistModalPendingTrack = null;
            this.playlistModalOpen = true;
            this.loadPlaylists();
        },
        async submitSaveQueue() {
            const trackIds = this.queueTracks.map((t) => t.id);
            if (this.playlistModalSaveTarget === "existing") {
                const playlist = this.playlists.find(
                    (pl) => pl.id === this.playlistModalTargetId
                );
                if (!playlist) {
                    this.playlistModalError = "Choose an existing playlist.";
                    return;
                }
                this.playlistModalSaving = true;
                this.playlistModalError = null;
                try {
                    const before = playlist.track_count || 0;
                    const res = await fetch(
                        `${API.playlists}/${playlist.id}/tracks`,
                        {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ track_ids: trackIds }),
                        }
                    );
                    if (!res.ok) {
                        throw new Error(`request failed (${res.status})`);
                    }
                    const updated = await res.json();
                    const added = Math.max(0, updated.track_count - before);
                    await this.loadPlaylists();
                    if (
                        this.playlistDetail &&
                        this.playlistDetail.id === playlist.id
                    ) {
                        await this.loadPlaylistDetail(playlist.id);
                    }
                    this.closePlaylistModal();
                    this.showToast(
                        added
                            ? `Added ${this.countLabel(added, "track")} to “${playlist.name}”.`
                            : `Those tracks are already in “${playlist.name}”.`
                    );
                    this.openPlaylist(playlist.id);
                } catch (err) {
                    this.playlistModalError = err.message;
                } finally {
                    this.playlistModalSaving = false;
                }
                return;
            }
            const name = this.playlistModalName.trim();
            if (!name) {
                this.playlistModalError = "Name is required.";
                return;
            }
            this.playlistModalSaving = true;
            this.playlistModalError = null;
            try {
                const res = await fetch(API.playlists, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        name,
                        description: this.playlistModalDescription,
                        track_ids: trackIds,
                    }),
                });
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                const created = await res.json();
                await this.loadPlaylists();
                this.closePlaylistModal();
                this.openPlaylist(created.id);
            } catch (err) {
                this.playlistModalError = err.message;
            } finally {
                this.playlistModalSaving = false;
            }
        },
        addQueueToCurrentPlaylist() {
            if (!this.queueTracks.length || !this.playlistDetail) {
                return;
            }
            this.postPlaylistTracks(
                this.playlistDetail.id,
                this.queueTracks.map((t) => t.id)
            );
        },
        async postPlaylistTracks(id, trackIds) {
            const before = this.playlistDetail ? this.playlistDetail.track_count : 0;
            try {
                const res = await fetch(`${API.playlists}/${id}/tracks`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ track_ids: trackIds }),
                });
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                const updated = await res.json();
                await this.loadPlaylistDetail(id);
                await this.loadPlaylists();
                const added = Math.max(0, updated.track_count - before);
                this.playlistNotice = added
                    ? `${this.countLabel(added, "track")} added to the playlist.`
                    : "Those tracks are already in this playlist.";
            } catch (err) {
                this.playlistError = err.message;
            }
        },
        async removeTrackFromPlaylist(track) {
            if (!this.playlistDetail) {
                return;
            }
            try {
                const res = await fetch(
                    `${API.playlists}/${this.playlistDetail.id}/tracks/${track.id}`,
                    { method: "DELETE" }
                );
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                await this.loadPlaylistDetail(this.playlistDetail.id);
                await this.loadPlaylists();
            } catch (err) {
                this.playlistError = err.message;
            }
        },
        async moveTrackInPlaylist(track, direction) {
            if (!this.playlistDetail) {
                return;
            }
            const tracks = this.playlistDetail.tracks;
            const index = tracks.findIndex((t) => t.id === track.id);
            const swapWith = index + direction;
            if (index < 0 || swapWith < 0 || swapWith >= tracks.length) {
                return;
            }
            const ids = tracks.map((t) => t.id);
            [ids[index], ids[swapWith]] = [ids[swapWith], ids[index]];
            try {
                const res = await fetch(
                    `${API.playlists}/${this.playlistDetail.id}/tracks`,
                    {
                        method: "PUT",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ track_ids: ids }),
                    }
                );
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                await this.loadPlaylistDetail(this.playlistDetail.id);
            } catch (err) {
                this.playlistError = err.message;
            }
        },
        async deletePlaylist(playlist) {
            const id =
                (playlist && playlist.id) ||
                (this.playlistDetail && this.playlistDetail.id);
            if (!id) {
                return;
            }
            this.playlistModalSaving = true;
            this.playlistModalError = null;
            try {
                const res = await fetch(`${API.playlists}/${id}`, {
                    method: "DELETE",
                });
                if (!res.ok) {
                    throw new Error(`request failed (${res.status})`);
                }
                await this.loadPlaylists();
                this.closePlaylistModal();
                this.goPlaylists();
            } catch (err) {
                this.playlistModalError = err.message;
            } finally {
                this.playlistModalSaving = false;
            }
        },

        releaseLabel(album) {
            const type = (album && album.release_type) || "album";
            return type === "ep"
                ? "EP"
                : type.charAt(0).toUpperCase() + type.slice(1);
        },
        releaseYear(album) {
            const date = album && album.release_date;
            return date ? String(date).slice(0, 4) : "";
        },
        albumByline(album) {
            const artist = this.artistsOf(album) || "Various artists";
            const year = this.releaseYear(album);
            return year ? `${artist} · ${year}` : artist;
        },
        isActive(track) {
            return !!(this.currentTrack && track && this.currentTrack.id === track.id);
        },
        countLabel(count, singular) {
            return `${count} ${singular}${count === 1 ? "" : "s"}`;
        },
        showToast(message) {
            this.toast = message;
            if (this.toastTimer) {
                clearTimeout(this.toastTimer);
            }
            this.toastTimer = setTimeout(() => {
                this.toast = null;
                this.toastTimer = null;
            }, 3500);
        },

        // ---------- library folder and refresh ----------
        async loadLibrarySettings() {
            this.librarySettingsLoading = true;
            this.librarySettingsError = null;
            try {
                const res = await fetch("/library/settings");
                if (!res.ok) {
                    throw new Error(await responseErrorDetail(res));
                }
                const data = await res.json();
                this.musicDir = data.music_dir || null;
                this.librarySettingsSource = data.source || null;
                this.librarySettingsExists = !!data.exists;
            } catch (err) {
                this.librarySettingsError = err.message;
            } finally {
                this.librarySettingsLoading = false;
            }
        },
        async openFolderPicker() {
            this.folderPickerOpen = true;
            this.folderPickerError = null;
            this.folderPathInput = "";
            this.folderBrowser = { path: "", parent: null, directories: [], roots: [] };
            await this.openFolder(null);
        },
        closeFolderPicker() {
            this.folderPickerOpen = false;
            this.folderPickerError = null;
            this.folderPickerLoading = false;
            this.folderPickerRequestId += 1;
        },
        async openFolder(path) {
            const requestId = ++this.folderPickerRequestId;
            this.folderPickerLoading = true;
            this.folderPickerError = null;
            this.folderBrowser = { path: "", parent: null, directories: [], roots: [] };
            try {
                const url = path
                    ? `/library/folders?path=${encodeURIComponent(path)}`
                    : "/library/folders";
                const res = await fetch(url);
                if (!res.ok) {
                    throw new Error(await responseErrorDetail(res));
                }
                const data = await res.json();
                if (requestId !== this.folderPickerRequestId) {
                    return;
                }
                this.folderBrowser = {
                    path: data.path || "",
                    parent: data.parent || null,
                    directories: data.directories || [],
                    roots: data.roots || [],
                };
                this.folderPathInput = data.path || "";
            } catch (err) {
                if (requestId === this.folderPickerRequestId) {
                    this.folderPickerError = err.message;
                }
            } finally {
                if (requestId === this.folderPickerRequestId) {
                    this.folderPickerLoading = false;
                }
            }
        },
        async goToFolderPath() {
            const path = (this.folderPathInput || "").trim();
            if (!path || this.folderPickerLoading) {
                return;
            }
            await this.openFolder(path);
        },
        async importSelectedFolder() {
            const path = this.folderBrowser.path;
            if (!path || this.folderPickerLoading || this.refreshing) {
                return;
            }
            this.folderPickerError = null;
            await this.runLibraryRefresh(path);
            if (this.folderPickerOpen && !this.refreshError) {
                this.folderPickerOpen = false;
            }
        },
        async refreshLibrary() {
            await this.runLibraryRefresh();
        },
        async runLibraryRefresh(directory = null) {
            if (this.refreshing) {
                return;
            }
            this.refreshing = true;
            this.refreshError = null;
            try {
                const res = directory
                    ? await fetch("/library/refresh", {
                          method: "POST",
                          headers: { "Content-Type": "application/json" },
                          body: JSON.stringify({ directory }),
                      })
                    : await fetch("/library/refresh", { method: "POST" });
                if (!res.ok) {
                    throw new Error(await responseErrorDetail(res));
                }
                const result = await res.json();
                this.refreshResult = result;
                this.rememberRefreshId(result.refresh_id);
                if (directory) {
                    await this.loadLibrarySettings();
                    this.folderPickerOpen = false;
                }
                this.resetLibraryData();
                const summary = this.refreshSummary(result);
                this.showToast(summary);
                this.flashLibraryRefreshDone();
                await this.applyRoute();
            } catch (err) {
                this.refreshResult = null;
                this.refreshError = err.message;
                if (this.folderPickerOpen) {
                    this.folderPickerError = err.message;
                }
            } finally {
                this.refreshing = false;
                this.clearLibraryRefreshing();
            }
        },
        // ---------- live library events (SSE) ----------
        connectLibraryEvents() {
            if (typeof EventSource === "undefined") {
                return;
            }
            if (this.libraryEvents) {
                return;
            }
            this.libraryEvents = new EventSource(API.events);
            const handle = (event, fn) => {
                let payload;
                try {
                    payload = JSON.parse(event.data);
                } catch (err) {
                    console.error("[TuneVault] Bad library event:", err);
                    return;
                }
                fn(payload);
            };
            this.libraryEvents.addEventListener("library-refresh-started", (event) =>
                handle(event, (payload) => this.onLibraryRefreshStarted(payload))
            );
            this.libraryEvents.addEventListener("library-refresh-failed", (event) =>
                handle(event, (payload) => this.onLibraryRefreshFailed(payload))
            );
            this.libraryEvents.addEventListener("library-refreshed", (event) =>
                handle(event, (payload) =>
                    this.onLibraryRefreshed(payload).catch((err) => {
                        console.error("[TuneVault] Library event handler failed:", err);
                    })
                )
            );
        },
        disconnectLibraryEvents() {
            if (this.libraryEvents) {
                this.libraryEvents.close();
                this.libraryEvents = null;
            }
        },
        onLibraryRefreshStarted() {
            this.libraryRefreshing = true;
            this.libraryRefreshFlash = false;
            if (this.libraryRefreshTimeout) {
                clearTimeout(this.libraryRefreshTimeout);
            }
            // Safety net: never leave the spinner stuck if a finish event is lost.
            this.libraryRefreshTimeout = setTimeout(() => {
                this.clearLibraryRefreshing();
            }, 60000);
        },
        onLibraryRefreshFailed(payload) {
            this.clearLibraryRefreshing();
            console.error(
                "[TuneVault] Background library refresh failed:",
                payload && payload.error
            );
        },
        clearLibraryRefreshing() {
            this.libraryRefreshing = false;
            if (this.libraryRefreshTimeout) {
                clearTimeout(this.libraryRefreshTimeout);
                this.libraryRefreshTimeout = null;
            }
        },
        clearLibraryRefreshFlash() {
            this.libraryRefreshFlash = false;
            if (this.libraryRefreshFlashTimer) {
                clearTimeout(this.libraryRefreshFlashTimer);
                this.libraryRefreshFlashTimer = null;
            }
        },
        flashLibraryRefreshDone() {
            this.clearLibraryRefreshing();
            this.libraryRefreshFlash = true;
            if (this.libraryRefreshFlashTimer) {
                clearTimeout(this.libraryRefreshFlashTimer);
            }
            this.libraryRefreshFlashTimer = setTimeout(() => {
                this.clearLibraryRefreshFlash();
            }, 2500);
        },
        rememberRefreshId(refreshId) {
            if (!refreshId || this.handledRefreshIds.includes(refreshId)) {
                return;
            }
            this.handledRefreshIds.push(refreshId);
            if (this.handledRefreshIds.length > 20) {
                this.handledRefreshIds.splice(
                    0,
                    this.handledRefreshIds.length - 20
                );
            }
        },
        async onLibraryRefreshed(payload) {
            this.clearLibraryRefreshing();
            // Own manual refresh covers this tab; ignore its SSE echo.
            if (this.refreshing) {
                return;
            }
            const refreshId = payload && payload.refresh_id;
            if (refreshId && this.handledRefreshIds.includes(refreshId)) {
                return;
            }
            this.rememberRefreshId(refreshId);
            const result = (payload && payload.result) || {};
            this.refreshResult = result;
            this.resetLibraryData();
            this.showToast(this.refreshSummary(result));
            this.flashLibraryRefreshDone();
            await this.loadLibrarySettings();
            await this.applyRoute();
        },
        refreshSummary(result) {
            const total = Number(result.tracks_scanned) || 0;
            const created = Number(result.tracks_created) || 0;
            const updated = Number(result.tracks_updated) || 0;
            const deleted = Number(result.tracks_deleted) || 0;
            const scanned = `Scanned ${this.countLabel(total, "track")}`;
            if (!created && !updated && !deleted) {
                return `${scanned} — no changes.`;
            }
            return `${scanned} — ${created} added, ${updated} updated, ${deleted} removed.`;
        },
        resetLibraryData() {
            this.stopHomeSlider();
            this.homeOverview = null;
            this.homeLoading = false;
            this.homeError = null;
            this.homeSlideIndex = 0;
            this.shufflingAll = false;
            this.playingAlbumId = null;
            this.views = {
                albums: initialView(),
                artists: initialView(),
                tracks: initialView(),
            };
            this.genres = [];
            this.genresLoading = false;
            this.genresError = null;
            this.activeGenreName = null;
            this.genreView = initialView();
            this.albumDetail = null;
            this.albumError = null;
            this.artistDetail = null;
            this.artistError = null;
            this.playlists = [];
            this.playlistsLoading = false;
            this.playlistsError = null;
            this.playlistDetail = null;
            this.playlistError = null;
            this.playlistNotice = null;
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
            this.startLyricsSync();
        },
        closeLyrics() {
            this.lyricsOpen = false;
            this.stopLyricsSync();
        },
        applyLyrics(entry) {
            this.lyricsText = entry.text;
            this.lyricsError = entry.error;
            this.lyricsSynced = Boolean(entry.synced);
            this.lyricsLines = entry.lines || [];
            this.lyricsLoading = false;
            this.lyricsActiveIndex = -1;
            this.updateActiveLyric(this.currentTime);
        },
        toggleLyrics() {
            if (this.lyricsOpen) {
                this.closeLyrics();
            } else {
                this.openLyrics();
            }
        },
        async loadLyrics(track) {
            if (!track) {
                return;
            }
            const cached = this.lyricsCache[track.id];
            if (cached) {
                this.applyLyrics(cached);
                return;
            }
            this.lyricsLoading = true;
            this.lyricsText = null;
            this.lyricsError = null;
            this.lyricsSynced = false;
            this.lyricsLines = [];
            this.lyricsActiveIndex = -1;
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
                const entry = {
                    text: data.lyrics,
                    synced: Boolean(data.synced),
                    lines: Array.isArray(data.lines) ? data.lines : [],
                    error: null,
                };
                this.lyricsCache[track.id] = entry;
                if (this.currentTrack && this.currentTrack.id === track.id) {
                    this.applyLyrics(entry);
                }
            } catch (err) {
                const entry = {
                    text: null,
                    synced: false,
                    lines: [],
                    error: err.message,
                };
                this.lyricsCache[track.id] = entry;
                if (this.currentTrack && this.currentTrack.id === track.id) {
                    this.applyLyrics(entry);
                }
            }
        },
        startLyricsSync() {
            this.stopLyricsSync();
            const tick = () => {
                if (!this.lyricsOpen) {
                    this._lyricsRaf = null;
                    return;
                }
                const audio = this.$refs.audio;
                if (audio && this.lyricsSynced && this.lyricsLines.length) {
                    this.updateActiveLyric(audio.currentTime);
                }
                this._lyricsRaf = window.requestAnimationFrame(tick);
            };
            this._lyricsRaf = window.requestAnimationFrame(tick);
        },
        stopLyricsSync() {
            if (this._lyricsRaf != null) {
                window.cancelAnimationFrame(this._lyricsRaf);
                this._lyricsRaf = null;
            }
        },
        updateActiveLyric(time) {
            if (!this.lyricsLines.length) {
                if (this.lyricsActiveIndex !== -1) {
                    this.lyricsActiveIndex = -1;
                }
                return;
            }
            let index = -1;
            for (let i = 0; i < this.lyricsLines.length; i++) {
                if (this.lyricsLines[i].time <= time + 0.05) {
                    index = i;
                } else {
                    break;
                }
            }
            if (index !== this.lyricsActiveIndex) {
                this.lyricsActiveIndex = index;
                this.$nextTick(() => this.scrollActiveLyric());
            }
        },
        scrollActiveLyric() {
            const container = this.$refs.lyricsBody;
            if (!container) {
                return;
            }
            const active = container.querySelector(".lyric-line.active");
            if (!active) {
                return;
            }
            const reduce =
                window.matchMedia &&
                window.matchMedia("(prefers-reduced-motion: reduce)").matches;
            const top =
                active.offsetTop -
                container.clientHeight / 2 +
                active.offsetHeight / 2;
            container.scrollTo({
                top: Math.max(0, top),
                behavior: reduce ? "auto" : "smooth",
            });
        },
        seekToLyric(line) {
            const audio = this.$refs.audio;
            if (!audio || !line || !Number.isFinite(Number(line.time))) {
                return;
            }
            const time = Number(line.time);
            audio.currentTime = time;
            this.currentTime = time;
            this.updateActiveLyric(time);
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
        handleGlobalKeydown(event) {
            if (event.key === "Escape") {
                if (this.folderPickerOpen) {
                    this.closeFolderPicker();
                } else if (this.addToPlaylistOpen) {
                    this.closeAddToPlaylist();
                } else if (this.playlistModalOpen) {
                    this.closePlaylistModal();
                } else if (this.lyricsOpen) {
                    this.closeLyrics();
                }
                return;
            }
            if (
                event.defaultPrevented ||
                event.ctrlKey ||
                event.metaKey ||
                event.altKey
            ) {
                return;
            }
            const target = event.target;
            if (
                target &&
                (target.isContentEditable ||
                    /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName || ""))
            ) {
                return;
            }
            if (
                this.folderPickerOpen ||
                this.addToPlaylistOpen ||
                this.playlistModalOpen
            ) {
                return;
            }
            const audio = this.$refs.audio;
            if (!this.currentTrack || !audio || !audio.src) {
                return;
            }
            const key =
                event.key.length === 1 ? event.key.toLowerCase() : event.key;
            const isSpace = event.code === "Space" || event.key === " ";
            if (isSpace || key === "k") {
                if (event.repeat) {
                    return;
                }
                event.preventDefault();
                this.togglePlay();
                return;
            }
            if (key === "ArrowLeft" || key === "ArrowRight") {
                event.preventDefault();
                if (event.shiftKey) {
                    if (event.repeat) {
                        return;
                    }
                    if (key === "ArrowLeft") {
                        this.prev();
                    } else {
                        this.next();
                    }
                } else {
                    this.seekBy(key === "ArrowLeft" ? -5 : 5);
                }
                return;
            }
            if (key === "ArrowUp" || key === "ArrowDown") {
                event.preventDefault();
                this.changeVolume(key === "ArrowUp" ? 0.05 : -0.05);
                return;
            }
            if (key === "m") {
                if (event.repeat) {
                    return;
                }
                event.preventDefault();
                this.toggleMute();
                return;
            }
            if (key === "n" || key === "p") {
                if (event.repeat) {
                    return;
                }
                event.preventDefault();
                if (key === "n") {
                    this.next();
                } else {
                    this.prev();
                }
            }
        },
        seekBy(seconds) {
            const audio = this.$refs.audio;
            if (!audio) {
                return;
            }
            const duration = Number.isFinite(audio.duration)
                ? audio.duration
                : this.duration;
            let nextTime = Math.max(0, audio.currentTime + seconds);
            if (Number.isFinite(duration) && duration > 0) {
                nextTime = Math.min(duration, nextTime);
            }
            audio.currentTime = nextTime;
            this.currentTime = nextTime;
            if (this.lyricsOpen) {
                this.updateActiveLyric(nextTime);
            }
        },
        changeVolume(delta) {
            const next = Math.min(
                1,
                Math.max(0, Math.round((this.volume + delta) * 100) / 100)
            );
            this.volume = next;
            const audio = this.$refs.audio;
            if (audio) {
                audio.volume = next;
                if (delta > 0 && next > 0) {
                    audio.muted = false;
                }
            }
        },
        toggleMute() {
            const audio = this.$refs.audio;
            if (audio) {
                audio.muted = !audio.muted;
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
            if (this.lyricsOpen && this.lyricsSynced) {
                this.updateActiveLyric(this.currentTime);
            }
        },
        onLoadedMeta() {
            this.duration = this.$refs.audio.duration;
        },
        onAudioError() {
            const audio = this.$refs.audio;
            if (!audio || !audio.error || !audio.currentSrc) {
                return;
            }
            this.isPlaying = false;
            const fallback = audioErrorMessage(audio.error);
            const trackId = this.currentTrack && this.currentTrack.id;
            const source = audio.currentSrc || audio.src;
            // A 4 (src not supported) error may be a server 503/422 JSON
            // response (for example, missing FFmpeg). Re-check the stream to
            // surface the server's specific explanation in the toast.
            if (!trackId || !source || audio.error.code !== 4) {
                this.showToast(fallback);
                return;
            }
            fetch(source, { headers: { Range: "bytes=0-0" } })
                .then(async (res) => {
                    let message = fallback;
                    if (!res.ok) {
                        message = await responseErrorDetail(res);
                    } else if (res.body && res.body.cancel) {
                        res.body.cancel().catch(() => {});
                    }
                    if (this.currentTrack && this.currentTrack.id === trackId) {
                        this.showToast(message);
                    }
                })
                .catch(() => {
                    if (this.currentTrack && this.currentTrack.id === trackId) {
                        this.showToast(fallback);
                    }
                });
        },
        seek(event) {
            const audio = this.$refs.audio;
            const value = Number(event.target.value);
            if (Number.isFinite(value)) {
                audio.currentTime = value;
                this.currentTime = value;
                if (this.lyricsOpen) {
                    this.updateActiveLyric(value);
                }
            }
        },
        seekBy(seconds) {
            const audio = this.$refs.audio;
            if (!this.currentTrack || !audio) {
                return;
            }
            const duration = Number.isFinite(audio.duration)
                ? audio.duration
                : this.duration;
            if (!Number.isFinite(duration) || duration <= 0) {
                return;
            }
            const target = Math.min(
                Math.max(0, audio.currentTime + seconds),
                duration
            );
            audio.currentTime = target;
            this.currentTime = target;
        },
        adjustVolume(delta) {
            const next = Math.min(
                1,
                Math.max(0, Math.round((this.volume + delta) * 100) / 100)
            );
            if (next === this.volume) {
                return;
            }
            this.volume = next;
            this.setVolume();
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
        formatFileType,
    },
});

// Surface runtime errors so the UI never fails silently (e.g. as a blank
// screen). Swapping the serve-mismatch of a stale cached app.js, log and
// continue instead of crashing the whole app.
app.config.errorHandler = (err, _instance, info) => {
    console.error("[TuneVault] Vue error:", err, info);
};
window.addEventListener("error", (e) => {
    console.error("[TuneVault] Uncaught error:", e.message, e.error);
});

app.mount("#app");
