from decimal import Decimal
from uuid import uuid4

import pytest

from app.modules.climate_data.schemas import ScoreClassification
from app.modules.problems.errors import PrioritizationInputError
from app.modules.problems.models import ClimateAssessmentSource, MaterializationSpec
from app.modules.problems.service import ProblemService
from tests.problem_fakes import InMemoryProblemRepository


def _assessment(
    *,
    data_import_id: str,
    entity_id: str,
    record: int,
    classification: ScoreClassification,
    confidentiality: str = "P",
    consolidated: bool = False,
    comment: str | None = "Synthetic governance observation.",
) -> ClimateAssessmentSource:
    return ClimateAssessmentSource(
        id=str(uuid4()),
        data_import_id=data_import_id,
        assessment_item_id=f"assessment-{record}",
        source_record_number=record,
        assessment_version="Synthetic 2026",
        entity_id=entity_id,
        entity_name="Brasília",
        entity_type="Distrito Federal",
        axis_name="Governança",
        component_identifier=f"COMP-{record}",
        item_identifier=f"ITEM-{record}",
        score_classification=classification,
        score_value=Decimal("0"),
        assessment_comment=comment,
        confidentiality_status=confidentiality,
        is_consolidated=consolidated,
    )


async def test_materialization_is_filtered_versioned_and_idempotent() -> None:
    repository = InMemoryProblemRepository()
    import_id = str(uuid4())
    entity_id = "synthetic-entity"
    repository.completed_imports.add(import_id)
    repository.assessments[(import_id, entity_id)] = [
        _assessment(
            data_import_id=import_id,
            entity_id=entity_id,
            record=1,
            classification=ScoreClassification.SEM_PROGRESSO,
        ),
        _assessment(
            data_import_id=import_id,
            entity_id=entity_id,
            record=2,
            classification=ScoreClassification.INICIAL,
        ),
        _assessment(
            data_import_id=import_id,
            entity_id=entity_id,
            record=3,
            classification=ScoreClassification.SEM_PROGRESSO,
            confidentiality="C",
        ),
        _assessment(
            data_import_id=import_id,
            entity_id=entity_id,
            record=4,
            classification=ScoreClassification.SEM_PROGRESSO,
            consolidated=True,
        ),
        _assessment(
            data_import_id=import_id,
            entity_id=entity_id,
            record=5,
            classification=ScoreClassification.SEM_PROGRESSO,
            comment="   ",
        ),
    ]
    spec = MaterializationSpec(
        data_import_id=import_id,
        entity_id=entity_id,
        jurisdiction_city="Brasília",
        jurisdiction_state="DF",
        mapping_version="synthetic-map-v1",
        included_classifications=[ScoreClassification.SEM_PROGRESSO],
        rule_version="synthetic-candidates-v1",
    )
    service = ProblemService(repository=repository)

    first = await service.materialize(spec)
    second = await service.materialize(spec)

    assert first.report.candidates_created == 1
    assert first.report.ignored_by_reason == {
        "CLASSIFICATION_NOT_SELECTED": 1,
        "CONFIDENTIAL": 1,
        "CONSOLIDATED": 1,
        "INCOMPLETE_SOURCE": 1,
    }
    assert second.id == first.id
    assert second.already_materialized is True
    assert len(repository.problems) == 1

    changed_inputs = spec.model_copy(update={"mapping_version": "synthetic-map-v2"})
    with pytest.raises(PrioritizationInputError, match="different inputs"):
        await service.materialize(changed_inputs)


async def test_non_evaluated_classification_cannot_be_materialized() -> None:
    service = ProblemService(repository=InMemoryProblemRepository())
    spec = MaterializationSpec(
        data_import_id=str(uuid4()),
        entity_id="synthetic-entity",
        jurisdiction_city="Brasília",
        jurisdiction_state="DF",
        mapping_version="synthetic-map-v1",
        included_classifications=[ScoreClassification.NAO_AVALIADO],
        rule_version="synthetic-candidates-v1",
    )

    with pytest.raises(PrioritizationInputError):
        await service.materialize(spec)
