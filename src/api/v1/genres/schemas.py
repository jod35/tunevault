from uuid import UUID

from pydantic import BaseModel


class GenreRead(BaseModel):
    id: UUID
    name: str
    track_count: int = 0
