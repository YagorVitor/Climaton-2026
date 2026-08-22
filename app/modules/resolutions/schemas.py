"""Authenticated manager contracts for private completion declarations."""

import ipaddress
from datetime import datetime
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.resolutions.models import (
    OfficialReferenceType,
    ResolutionPublicationStatus,
    ResolutionRecord,
    ResolutionReportOutput,
    ResolutionReportStatus,
    ResolutionStatement,
)


class SubmitResolutionRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    responsible_agency_name: str = Field(min_length=2, max_length=300)
    completion_description: str = Field(min_length=10, max_length=8_000)
    official_document_reference: str = Field(min_length=2, max_length=1_000)

    @field_validator(
        "responsible_agency_name",
        "completion_description",
        "official_document_reference",
    )
    @classmethod
    def strip_and_reject_control_characters(cls, value: str) -> str:
        normalized = value.strip()
        if any(ord(character) < 32 and character not in {"\n", "\t"} for character in normalized):
            raise ValueError("control characters are not allowed")
        return normalized

    @field_validator("official_document_reference")
    @classmethod
    def validate_official_reference(cls, value: str) -> str:
        cls._reference_type(value)
        return value

    def to_statement(self) -> ResolutionStatement:
        reference_type = self._reference_type(self.official_document_reference)
        return ResolutionStatement(
            responsible_agency_name=self.responsible_agency_name,
            completion_description=self.completion_description,
            official_document_reference=self.official_document_reference,
            official_reference_type=reference_type,
        )

    @staticmethod
    def _reference_type(reference: str) -> OfficialReferenceType:
        parsed = urlsplit(reference)
        if not parsed.scheme and not parsed.netloc:
            if "://" in reference:
                raise ValueError("official reference contains an invalid URL")
            return OfficialReferenceType.IDENTIFIER
        if (
            parsed.scheme != "https"
            or parsed.hostname is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
            or parsed.port not in {None, 443}
        ):
            raise ValueError("official URL must be a public HTTPS URL without credentials")
        hostname = parsed.hostname.casefold().rstrip(".")
        if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal")):
            raise ValueError("official URL host is not public")
        try:
            address = ipaddress.ip_address(hostname)
        except ValueError:
            pass
        else:
            if not address.is_global:
                raise ValueError("official URL host is not public")
        return OfficialReferenceType.HTTPS_URL


class ResolutionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    action_plan_id: str
    problem_id: str
    responsible_agency_name: str
    completion_description: str
    official_document_reference: str
    official_reference_type: OfficialReferenceType
    report_status: ResolutionReportStatus
    report: ResolutionReportOutput | None
    report_disclaimer: str
    publication_status: ResolutionPublicationStatus
    generation_error_code: str | None
    model: str
    prompt_version: str
    schema_version: str
    reported_at: datetime
    updated_at: datetime

    @classmethod
    def from_record(cls, record: ResolutionRecord) -> "ResolutionResponse":
        return cls(
            id=record.id,
            action_plan_id=record.action_plan_id,
            problem_id=record.problem_id,
            responsible_agency_name=record.statement.responsible_agency_name,
            completion_description=record.statement.completion_description,
            official_document_reference=record.statement.official_document_reference,
            official_reference_type=record.statement.official_reference_type,
            report_status=record.report_status,
            report=record.report,
            report_disclaimer=record.report_disclaimer,
            publication_status=record.publication_status,
            generation_error_code=record.generation_error_code,
            model=record.model,
            prompt_version=record.prompt_version,
            schema_version=record.schema_version,
            reported_at=record.reported_at,
            updated_at=record.updated_at,
        )
