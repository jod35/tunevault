from dataclasses import asdict

from src.api.v1.playlists.serializers import playlist_to_read
from src.api.v1.serializers import artist_brief_from_credit

from .folders import LibraryFolderListingData
from .overview import LibraryOverviewData, OverviewAlbumData
from .schemas import (
    LibraryFolder,
    LibraryFolderListing,
    LibraryOverview,
    LibraryOverviewCounts,
    LibraryRefreshRead,
    LibrarySettingsRead,
    OverviewAlbum,
    OverviewGenre,
)
from .service import LibraryRefreshData, LibrarySettingsData


def settings_to_read(data: LibrarySettingsData) -> LibrarySettingsRead:
    return LibrarySettingsRead(
        music_dir=data.music_dir,
        source=data.source,
        exists=data.exists,
    )


def folders_to_read(data: LibraryFolderListingData) -> LibraryFolderListing:
    return LibraryFolderListing(
        path=data.path,
        parent=data.parent,
        directories=[
            LibraryFolder(name=entry.name, path=entry.path)
            for entry in data.directories
        ],
        roots=[
            LibraryFolder(name=entry.name, path=entry.path)
            for entry in data.roots
        ],
    )


def refresh_to_read(data: LibraryRefreshData) -> LibraryRefreshRead:
    return LibraryRefreshRead(**asdict(data.result), refresh_id=data.refresh_id)


def _overview_album_to_read(data: OverviewAlbumData) -> OverviewAlbum:
    album = data.album
    return OverviewAlbum(
        id=album.id,
        title=album.title,
        release_type=album.release_type,
        release_date=album.release_date,
        track_count=data.track_count,
        artists=[
            artist_brief_from_credit(credit)
            for credit in album.artist_credits
        ],
    )


def overview_to_read(data: LibraryOverviewData) -> LibraryOverview:
    return LibraryOverview(
        counts=LibraryOverviewCounts(
            tracks=data.counts.tracks,
            albums=data.counts.albums,
            artists=data.counts.artists,
            genres=data.counts.genres,
            playlists=data.counts.playlists,
            total_duration=data.counts.total_duration,
        ),
        slider_albums=[_overview_album_to_read(card) for card in data.slider_albums],
        recent_albums=[_overview_album_to_read(card) for card in data.recent_albums],
        album_picks=[_overview_album_to_read(card) for card in data.album_picks],
        top_genres=[
            OverviewGenre(
                id=genre.id, name=genre.name, track_count=genre.track_count
            )
            for genre in data.top_genres
        ],
        playlists=[playlist_to_read(playlist) for playlist in data.playlists],
    )
