from advanced_alchemy.extensions.fastapi import (
    SQLAlchemyAsyncConfig,
    AsyncSessionConfig,
    AdvancedAlchemy,
)
from src.config import settings


session_config = AsyncSessionConfig(
    expire_on_commit=False,
)

sqlal_config = SQLAlchemyAsyncConfig(
    create_all=False,
    connection_string=settings.DB_URL,
    commit_mode="autocommit"
)

alchemy = AdvancedAlchemy(config=sqlal_config)