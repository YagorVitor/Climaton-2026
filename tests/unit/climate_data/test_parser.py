import csv
from pathlib import Path

import pytest

from app.modules.climate_data.errors import CsvSchemaError
from app.modules.climate_data.parser import EXPECTED_COLUMNS, ClimateCsvParser
from app.modules.climate_data.schemas import ScoreClassification


def _row(**changes: str) -> dict[str, str]:
    row = {
        "assessment_item_id": "item-1",
        "axis_name": " Governança ",
        "assessment_completion_dt": "2025-04-01T12:30:00-03:00",
        "assessment_version": "Versão 2025",
        "entity_type": "Município",
        "entity_name": "Cidade Exemplo",
        "entity_id": "entity-1",
        "component_identifier": "COMP-1",
        "item_identifier": "ITEM-1",
        "score_text": "Estágio inicial",
        "score_value": "0.333",
        "assessment_comment": "Primeira linha\r\nSegunda linha",
        "confidentiality_justification": "",
        "confidentiality_status": "P",
    }
    row.update(changes)
    return row


def _write_csv(path: Path, rows: list[dict[str, str]], *, columns: list[str] | None = None) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns or EXPECTED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_parser_normalizes_values_preserves_raw_and_reports_quality(tmp_path: Path) -> None:
    path = tmp_path / "sample.csv"
    _write_csv(
        path,
        [
            _row(),
            _row(
                assessment_item_id="item-2",
                item_identifier="ITEM-2",
                score_text="Sem progresso",
                score_value="",
            ),
            _row(
                assessment_item_id="item-3",
                item_identifier="ITEM-3",
                score_text="Não se aplica",
                score_value="",
            ),
            _row(
                assessment_item_id="",
                assessment_completion_dt="",
                entity_name="Municípios consolidados",
                entity_id="",
                score_text="",
                score_value="64.5",
                assessment_comment="",
            ),
        ],
    )

    parsed = ClimateCsvParser(expected_items_per_entity=3).parse(
        path, source_name=" Painel ClimaBrasil "
    )

    assert parsed.source_name == "Painel ClimaBrasil"
    assert parsed.has_utf8_bom is True
    assert parsed.assessments[0].axis_name == "Governança"
    assert parsed.assessments[0].assessment_comment == "Primeira linha\nSegunda linha"
    assert parsed.assessments[0].raw["axis_name"] == " Governança "
    assert parsed.assessments[1].score_classification is ScoreClassification.SEM_PROGRESSO
    assert str(parsed.assessments[1].score_value) == "0"
    assert parsed.assessments[2].score_value is None
    assert parsed.assessments[3].is_consolidated is True
    assert parsed.quality_report.total_records == 4
    assert parsed.quality_report.accepted_records == 4
    assert parsed.quality_report.rejected_records == 0
    assert parsed.quality_report.consolidated_records == 1
    assert parsed.quality_report.field_coverage["entity_id"].present == 3
    assert parsed.quality_report.items_per_entity_distribution == {"3": 1}
    assert parsed.quality_report.anomalies == []


def test_parser_rejects_rows_with_stable_error_codes(tmp_path: Path) -> None:
    path = tmp_path / "invalid.csv"
    _write_csv(
        path,
        [
            _row(
                assessment_comment="",
                score_value="not-a-number",
                confidentiality_status="PRIVATE",
            )
        ],
    )

    parsed = ClimateCsvParser().parse(path)

    assert parsed.quality_report.accepted_records == 0
    assert parsed.quality_report.rejected_records == 1
    assert {error.code for error in parsed.rejections[0].errors} == {
        "INVALID_CONFIDENTIALITY_STATUS",
        "INVALID_SCORE_VALUE",
        "MISSING_REQUIRED_FIELD",
    }
    assert parsed.rejections[0].raw is not None
    assert parsed.rejections[0].raw["score_value"] == "not-a-number"


def test_parser_rejects_duplicate_record_identity(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.csv"
    _write_csv(path, [_row(), _row(entity_name="Another name")])

    parsed = ClimateCsvParser().parse(path)

    assert parsed.quality_report.accepted_records == 1
    assert parsed.quality_report.rejected_records == 1
    assert parsed.quality_report.duplicate_records == 1
    assert parsed.rejections[0].errors[0].code == "DUPLICATE_RECORD"


def test_parser_reports_configured_item_count_anomaly(tmp_path: Path) -> None:
    path = tmp_path / "coverage.csv"
    _write_csv(path, [_row()])

    parsed = ClimateCsvParser(expected_items_per_entity=45).parse(path)

    assert parsed.quality_report.items_per_entity_distribution == {"1": 1}
    assert parsed.quality_report.anomalies[0].code == "UNEXPECTED_ITEMS_PER_ENTITY"
    assert parsed.quality_report.anomalies[0].details["affected_entities"] == 1


def test_parser_requires_the_exact_approved_header(tmp_path: Path) -> None:
    path = tmp_path / "wrong-header.csv"
    wrong_columns = [*EXPECTED_COLUMNS[:-1], "invented_field"]
    _write_csv(path, [], columns=wrong_columns)

    with pytest.raises(CsvSchemaError, match="Unexpected CSV header"):
        ClimateCsvParser().parse(path)
