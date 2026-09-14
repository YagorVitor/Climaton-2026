from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.auth.models import Sector


class RegionalSource(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    region_name: str
    region_type: str
    state: str
    assessment_version: str
    data_import_id: str
    item_count: int
    evaluated_count: int
    maturity_counts: dict[str, int]


class AssistantContext(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    city: str
    state: str
    sector: Sector
    scope: Literal["MUNICIPAL", "STATE", "DISTRICT", "UNAVAILABLE"]
    available: bool
    sources: list[RegionalSource]


class AssistantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=5, max_length=1500)


class RegionalModelInput(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: str
    context: AssistantContext
    user_message: str
    allowed_source_ids: list[str]


class AssistantResponse(BaseModel):
    answer: str
    sources: list[RegionalSource]
    ai_run_id: str
    scope: Literal["MUNICIPAL", "STATE", "DISTRICT", "UNAVAILABLE"]
    cached: bool
