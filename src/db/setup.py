from advanced_alchemy.extensions.fastapi import (
    AdvancedAlchemy,
    AsyncSessionConfig,
    SQLAlchemyAsyncConfig,
)

from src.config import settings
from src.db import sqlite as _sqlite  # noqa: F401

session_config = AsyncSessionConfig(
    expire_on_commit=False,
)

sqlal_config = SQLAlchemyAsyncConfig(
    create_all=True,
    connection_string=settings.DB_URL,
    commit_mode="autocommit",
    session_config=session_config,
)

alchemy = AdvancedAlchemy(config=sqlal_config)