from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.setup import sqlal_config


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield a database session for the lifetime of a request."""
    async with sqlal_config.get_session() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]
