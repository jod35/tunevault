from sqlalchemy import event
from sqlalchemy.engine import Engine

_SQLITE_MODULES = ("sqlite3", "sqlalchemy.dialects.sqlite")


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """Enforce foreign key constraints on every SQLite connection."""
    if not type(dbapi_connection).__module__.startswith(_SQLITE_MODULES):
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
