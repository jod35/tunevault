import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from src.api.v1 import Artist, Track


@pytest.mark.asyncio
async def test_artist_names_are_unique(session):
    session.add_all([Artist(name="Adele"), Artist(name="Adele")])

    with pytest.raises(IntegrityError):
        await session.commit()


@pytest.mark.asyncio
async def test_tracks_require_an_existing_album(session):
    session.add(
        Track(
            title="Orphan",
            file_path="/m/orphan.mp3",
            album_id=uuid.uuid4(),
        )
    )

    with pytest.raises(IntegrityError):
        await session.commit()
