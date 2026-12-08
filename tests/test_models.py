import pytest
from sqlalchemy.exc import IntegrityError

from src.api.v1 import Artist


@pytest.mark.asyncio
async def test_artist_names_are_unique(session):
    session.add_all([Artist(name="Adele"), Artist(name="Adele")])

    with pytest.raises(IntegrityError):
        await session.commit()
