from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class CampaignCreate(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    workspace_id: UUID
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    issue_type: Literal['pothole', 'garbage', 'streetlight', 'water_leak', 'drainage', 'other']
    latitude: float = Field(ge=-90, le=90, strict=True)
    longitude: float = Field(ge=-180, le=180, strict=True)
    photo_id: UUID
