"""Streaming parser and deterministic quality checks for Painel ClimaBrasil CSV files."""

import csv
import hashlib
import unicodedata
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.modules.climate_data.errors import CsvParsingError, CsvSchemaError
from app.modules.climate_data.schemas import (
    ClimateAssessment,
    DataQualityReport,
    FieldCoverage,
    ParsedDataImport,
    QualityAnomaly,
    RowError,
    RowRejection,
    ScoreClassification,
)

EXPECTED_COLUMNS = [
    "assessment_item_id",
    "axis_name",
    "assessment_completion_dt",
    "assessment_version",
    "entity_type",
    "entity_name",
    "entity_id",
    "component_identifier",
    "item_identifier",
    "score_text",
    "score_value",
    "assessment_comment",
    "confidentiality_justification",
    "confidentiality_status",
]

SCHEMA_VERSION = "climate-assessment-csv-v1"
UTF8_BOM = b"\xef\xbb\xbf"

_SCORE_CLASSIFICATIONS = {
    "SEM PROGRESSO": ScoreClassification.SEM_PROGRESSO,
    "ESTAGIO INICIAL": ScoreClassification.INICIAL,
    "ESTAGIO INTERMEDIARIO": ScoreClassification.INTERMEDIARIO,
    "ESTAGIO AVANCADO": ScoreClassification.AVANCADO,
    "NAO AVALIADO": ScoreClassification.NAO_AVALIADO,
    "NAO SE APLICA": ScoreClassification.NAO_SE_APLICA,
}


def _normalize_label(value: str) -> str:
    return " ".join(value.split())


def _normalize_multiline(value: str) -> str | None:
    normalized = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    return normalized or None


def _comparison_key(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", _normalize_label(value))
    without_accents = "".join(
        character for character in decomposed if not unicodedata.combining(character)
    )
    return without_accents.upper()


def _parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(UTC)


def _parse_decimal(value: str) -> Decimal:
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("value is not a decimal number") from exc
    if not parsed.is_finite():
        raise ValueError("value must be finite")
    return parsed


class ClimateCsvParser:
    """Parse an import without persisting it or silently discarding invalid records."""

    def __init__(self, *, expected_items_per_entity: int | None = 45) -> None:
        self._expected_items_per_entity = expected_items_per_entity

    def parse(self, file_path: Path, *, source_name: str | None = None) -> ParsedDataImport:
        resolved_source_name = _normalize_label(source_name or file_path.name)
        if not resolved_source_name:
            raise ValueError("source_name cannot be empty")

        checksum = hashlib.sha256()
        with file_path.open("rb") as binary_stream:
            prefix = binary_stream.read(3)
            checksum.update(prefix)
            for chunk in iter(lambda: binary_stream.read(1024 * 1024), b""):
                checksum.update(chunk)

        has_utf8_bom = prefix == UTF8_BOM
        assessments: list[ClimateAssessment] = []
        rejections: list[RowRejection] = []
        present_by_field: Counter[str] = Counter()
        observed: dict[str, set[str]] = defaultdict(set)
        items_by_entity: Counter[str] = Counter()
        seen_keys: set[tuple[str, ...]] = set()
        duplicate_records = 0
        confidential_records = 0
        total_records = 0

        try:
            with file_path.open(encoding="utf-8-sig", newline="") as text_stream:
                reader = csv.reader(text_stream, dialect="excel", strict=True)
                header = next(reader, None)
                self._validate_header(header)

                for total_records, values in enumerate(reader, start=1):
                    source_line_end = reader.line_num
                    if len(values) != len(EXPECTED_COLUMNS):
                        rejections.append(
                            RowRejection(
                                source_record_number=total_records,
                                source_line_end=source_line_end,
                                errors=[
                                    RowError(
                                        code="INVALID_FIELD_COUNT",
                                        message=(
                                            f"Expected {len(EXPECTED_COLUMNS)} fields, "
                                            f"received {len(values)}."
                                        ),
                                    )
                                ],
                                raw_values=values,
                            )
                        )
                        continue

                    raw = dict(zip(EXPECTED_COLUMNS, values, strict=True))
                    for field, value in raw.items():
                        if value.strip():
                            present_by_field[field] += 1
                    if _normalize_label(raw["confidentiality_status"]).upper() == "C":
                        confidential_records += 1
                    for field in (
                        "axis_name",
                        "assessment_version",
                        "entity_type",
                        "score_text",
                        "confidentiality_status",
                    ):
                        normalized_value = _normalize_label(raw[field])
                        if normalized_value:
                            observed[field].add(normalized_value)

                    assessment, errors = self._parse_record(
                        raw,
                        source_record_number=total_records,
                        source_line_end=source_line_end,
                    )
                    if errors:
                        rejections.append(
                            RowRejection(
                                source_record_number=total_records,
                                source_line_end=source_line_end,
                                errors=errors,
                                raw=raw,
                            )
                        )
                        continue
                    assert assessment is not None

                    identity = self._identity_key(assessment)
                    if identity in seen_keys:
                        duplicate_records += 1
                        rejections.append(
                            RowRejection(
                                source_record_number=total_records,
                                source_line_end=source_line_end,
                                errors=[
                                    RowError(
                                        code="DUPLICATE_RECORD",
                                        message=(
                                            "The record identity already appeared in this file."
                                        ),
                                    )
                                ],
                                raw=raw,
                            )
                        )
                        continue
                    seen_keys.add(identity)
                    assessments.append(assessment)
                    if assessment.entity_id is not None:
                        items_by_entity[assessment.entity_id] += 1
        except UnicodeDecodeError as exc:
            raise CsvParsingError("The file is not valid UTF-8.") from exc
        except csv.Error as exc:
            raise CsvParsingError("The CSV stream is malformed.") from exc

        quality_report = self._build_quality_report(
            total_records=total_records,
            assessments=assessments,
            rejections=rejections,
            duplicate_records=duplicate_records,
            confidential_records=confidential_records,
            present_by_field=present_by_field,
            observed=observed,
            items_by_entity=items_by_entity,
        )
        return ParsedDataImport(
            source_name=resolved_source_name,
            file_name=file_path.name,
            checksum_sha256=checksum.hexdigest(),
            size_bytes=file_path.stat().st_size,
            encoding="utf-8-sig" if has_utf8_bom else "utf-8",
            has_utf8_bom=has_utf8_bom,
            schema_version=SCHEMA_VERSION,
            assessment_versions=quality_report.observed_values.get("assessment_version", []),
            assessments=assessments,
            rejections=rejections,
            quality_report=quality_report,
        )

    @staticmethod
    def _validate_header(header: list[str] | None) -> None:
        if header is None:
            raise CsvSchemaError("The CSV file is empty.")
        if header == EXPECTED_COLUMNS:
            return
        missing = sorted(set(EXPECTED_COLUMNS) - set(header))
        unexpected = sorted(set(header) - set(EXPECTED_COLUMNS))
        raise CsvSchemaError(
            f"Unexpected CSV header. Missing columns: {missing}; unexpected columns: {unexpected}."
        )

    def _parse_record(
        self,
        raw: dict[str, str],
        *,
        source_record_number: int,
        source_line_end: int,
    ) -> tuple[ClimateAssessment | None, list[RowError]]:
        errors: list[RowError] = []

        normalized = {
            field: _normalize_label(value)
            for field, value in raw.items()
            if field not in {"assessment_comment", "confidentiality_justification"}
        }
        comment = _normalize_multiline(raw["assessment_comment"])
        confidentiality_justification = _normalize_multiline(raw["confidentiality_justification"])

        for field in (
            "axis_name",
            "assessment_version",
            "entity_type",
            "entity_name",
            "component_identifier",
            "item_identifier",
            "confidentiality_status",
        ):
            if not normalized[field]:
                errors.append(
                    RowError(
                        code="MISSING_REQUIRED_FIELD",
                        field=field,
                        message="The required field is empty.",
                    )
                )

        entity_id = normalized["entity_id"] or None
        entity_name_key = _comparison_key(normalized["entity_name"])
        is_consolidated = entity_id is None and "CONSOLIDAD" in entity_name_key
        if entity_id is None and not is_consolidated:
            errors.append(
                RowError(
                    code="MISSING_ENTITY_ID",
                    field="entity_id",
                    message="A non-consolidated record must identify its entity.",
                )
            )

        assessment_item_id = normalized["assessment_item_id"] or None
        completion_dt: datetime | None = None
        score_classification: ScoreClassification | None = None
        score_value: Decimal | None = None

        if is_consolidated:
            if not normalized["score_value"]:
                errors.append(
                    RowError(
                        code="MISSING_CONSOLIDATED_SCORE",
                        field="score_value",
                        message="A consolidated record must contain a numeric score.",
                    )
                )
            else:
                try:
                    score_value = _parse_decimal(normalized["score_value"])
                    if not Decimal("0") <= score_value <= Decimal("100"):
                        raise ValueError("consolidated score must be between 0 and 100")
                except ValueError as exc:
                    errors.append(
                        RowError(
                            code="INVALID_SCORE_VALUE",
                            field="score_value",
                            message=str(exc),
                        )
                    )
        else:
            for field in ("assessment_item_id", "assessment_completion_dt", "score_text"):
                if not normalized[field]:
                    errors.append(
                        RowError(
                            code="MISSING_REQUIRED_FIELD",
                            field=field,
                            message="A territorial assessment requires this field.",
                        )
                    )
            if comment is None:
                errors.append(
                    RowError(
                        code="MISSING_REQUIRED_FIELD",
                        field="assessment_comment",
                        message="A territorial assessment requires a comment.",
                    )
                )
            if normalized["assessment_completion_dt"]:
                try:
                    completion_dt = _parse_datetime(normalized["assessment_completion_dt"])
                except ValueError:
                    errors.append(
                        RowError(
                            code="INVALID_DATETIME",
                            field="assessment_completion_dt",
                            message="The timestamp must be ISO 8601 and include a timezone.",
                        )
                    )

            if normalized["score_text"]:
                score_classification = _SCORE_CLASSIFICATIONS.get(
                    _comparison_key(normalized["score_text"])
                )
                if score_classification is None:
                    errors.append(
                        RowError(
                            code="INVALID_SCORE_TEXT",
                            field="score_text",
                            message="The score classification is not recognized.",
                        )
                    )

            if score_classification in {
                ScoreClassification.NAO_AVALIADO,
                ScoreClassification.NAO_SE_APLICA,
            }:
                if normalized["score_value"]:
                    errors.append(
                        RowError(
                            code="UNEXPECTED_SCORE_VALUE",
                            field="score_value",
                            message="Non-evaluated or non-applicable items must have a null score.",
                        )
                    )
            elif (
                score_classification == ScoreClassification.SEM_PROGRESSO
                and not normalized["score_value"]
            ):
                score_value = Decimal("0")
            elif normalized["score_value"]:
                try:
                    score_value = _parse_decimal(normalized["score_value"])
                    if not Decimal("0") <= score_value <= Decimal("1"):
                        raise ValueError("territorial item score must be between 0 and 1")
                except ValueError as exc:
                    errors.append(
                        RowError(
                            code="INVALID_SCORE_VALUE",
                            field="score_value",
                            message=str(exc),
                        )
                    )
            elif score_classification is not None:
                errors.append(
                    RowError(
                        code="MISSING_SCORE_VALUE",
                        field="score_value",
                        message="The evaluated item must contain a numeric score.",
                    )
                )

        confidentiality_status = normalized["confidentiality_status"].upper()
        if confidentiality_status not in {"C", "P"}:
            errors.append(
                RowError(
                    code="INVALID_CONFIDENTIALITY_STATUS",
                    field="confidentiality_status",
                    message="The confidentiality status must be C or P.",
                )
            )
        if confidentiality_status == "C" and confidentiality_justification is None:
            errors.append(
                RowError(
                    code="MISSING_CONFIDENTIALITY_JUSTIFICATION",
                    field="confidentiality_justification",
                    message="A confidential record requires a justification.",
                )
            )

        if errors:
            return None, errors
        return (
            ClimateAssessment(
                source_record_number=source_record_number,
                source_line_end=source_line_end,
                assessment_item_id=assessment_item_id,
                axis_name=normalized["axis_name"],
                assessment_completion_dt=completion_dt,
                assessment_version=normalized["assessment_version"],
                entity_type=normalized["entity_type"],
                entity_name=normalized["entity_name"],
                entity_id=entity_id,
                component_identifier=normalized["component_identifier"],
                item_identifier=normalized["item_identifier"],
                score_text=normalized["score_text"] or None,
                score_classification=score_classification,
                score_value=score_value,
                assessment_comment=comment,
                confidentiality_justification=confidentiality_justification,
                confidentiality_status=confidentiality_status,
                is_consolidated=is_consolidated,
                raw=dict(raw),
            ),
            [],
        )

    @staticmethod
    def _identity_key(assessment: ClimateAssessment) -> tuple[str, ...]:
        if assessment.assessment_item_id is not None:
            return ("assessment_item_id", assessment.assessment_item_id)
        return (
            "consolidated",
            assessment.assessment_version,
            assessment.entity_type,
            assessment.component_identifier,
            assessment.item_identifier,
        )

    def _build_quality_report(
        self,
        *,
        total_records: int,
        assessments: list[ClimateAssessment],
        rejections: list[RowRejection],
        duplicate_records: int,
        confidential_records: int,
        present_by_field: Counter[str],
        observed: dict[str, set[str]],
        items_by_entity: Counter[str],
    ) -> DataQualityReport:
        anomalies: list[QualityAnomaly] = []
        item_count_distribution = Counter(items_by_entity.values())
        if self._expected_items_per_entity is not None:
            unexpected_entities = sum(
                count
                for items, count in item_count_distribution.items()
                if items != self._expected_items_per_entity
            )
            if unexpected_entities:
                anomalies.append(
                    QualityAnomaly(
                        code="UNEXPECTED_ITEMS_PER_ENTITY",
                        message="Some territorial entities do not have the configured item count.",
                        details={
                            "expected": self._expected_items_per_entity,
                            "affected_entities": unexpected_entities,
                        },
                    )
                )

        coverage = {
            field: FieldCoverage(
                present=present_by_field[field],
                total=total_records,
                ratio=(present_by_field[field] / total_records if total_records else 0),
            )
            for field in EXPECTED_COLUMNS
        }
        return DataQualityReport(
            total_records=total_records,
            accepted_records=len(assessments),
            rejected_records=len(rejections),
            duplicate_records=duplicate_records,
            consolidated_records=sum(assessment.is_consolidated for assessment in assessments),
            confidential_records=confidential_records,
            field_coverage=coverage,
            observed_values={field: sorted(values) for field, values in observed.items()},
            items_per_entity_distribution={
                str(items): count for items, count in sorted(item_count_distribution.items())
            },
            anomalies=anomalies,
        )
