"""Typed contracts for climate CSV ingestion and quality reporting."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ScoreClassification(StrEnum):
    SEM_PROGRESSO = "SEM_PROGRESSO"
    INICIAL = "INICIAL"
    INTERMEDIARIO = "INTERMEDIARIO"
    AVANCADO = "AVANCADO"
    NAO_AVALIADO = "NAO_AVALIADO"
    NAO_SE_APLICA = "NAO_SE_APLICA"


class ClimateAssessment(BaseModel):
    """One validated and normalized CSV record, with its parsed raw values."""

    model_config = ConfigDict(frozen=True)

    source_record_number: int = Field(ge=1)
    source_line_end: int = Field(ge=2)
    assessment_item_id: str | None
    axis_name: str
    assessment_completion_dt: datetime | None
    assessment_version: str
    entity_type: str
    entity_name: str
    entity_id: str | None
    component_identifier: str
    item_identifier: str
    score_text: str | None
    score_classification: ScoreClassification | None
    score_value: Decimal | None
    assessment_comment: str | None
    confidentiality_justification: str | None
    confidentiality_status: str
    is_consolidated: bool
    raw: dict[str, str]


class FieldCoverage(BaseModel):
    model_config = ConfigDict(frozen=True)

    present: int = Field(ge=0)
    total: int = Field(ge=0)
    ratio: float = Field(ge=0, le=1)


class QualityAnomaly(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    details: dict[str, int | str] = Field(default_factory=dict)


class RowError(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    field: str | None = None
    message: str


class RowRejection(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_record_number: int = Field(ge=1)
    source_line_end: int = Field(ge=2)
    errors: list[RowError] = Field(min_length=1)
    raw: dict[str, str] | None = None
    raw_values: list[str] | None = None


class DataQualityReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    total_records: int = Field(ge=0)
    accepted_records: int = Field(ge=0)
    rejected_records: int = Field(ge=0)
    duplicate_records: int = Field(ge=0)
    consolidated_records: int = Field(ge=0)
    confidential_records: int = Field(ge=0)
    field_coverage: dict[str, FieldCoverage]
    observed_values: dict[str, list[str]]
    items_per_entity_distribution: dict[str, int]
    anomalies: list[QualityAnomaly] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ParsedDataImport:
    source_name: str
    file_name: str
    checksum_sha256: str
    size_bytes: int
    encoding: str
    has_utf8_bom: bool
    schema_version: str
    assessment_versions: list[str]
    assessments: list[ClimateAssessment]
    rejections: list[RowRejection]
    quality_report: DataQualityReport


class ImportOutcome(BaseModel):
    model_config = ConfigDict(frozen=True)

    data_import_id: str
    checksum_sha256: str
    already_imported: bool
    quality_report: DataQualityReport
