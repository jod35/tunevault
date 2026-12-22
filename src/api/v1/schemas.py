from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ArtistBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    role: str = "primary"
    position: int = 1
