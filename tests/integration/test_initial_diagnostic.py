"""Real-source bootstrap preserves unknown criteria and unlocks the selected workflow."""

from uuid import uuid4

from app.modules.ai.prompts import QUESTIONNAIRE_PROMPT_VERSION
from app.modules.climate_data.schemas import ScoreClassification
from app.modules.problems.models import PublicAssessmentAggregate
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.service import QuestionnaireService
from tests.ai_fakes import InMemoryAiRunRepository
from tests.auth_fakes import InMemoryIdentityRepository
from tests.integration.test_problem_api import _assessment, _authenticated_headers
from tests.integration.test_questionnaire_api import _client
from tests.problem_fakes import InMemoryProblemRepository
from tests.questionnaire_fakes import FakeQuestionnaireModel, InMemoryQuestionnaireRepository


def seed(repository: InMemoryProblemRepository, entity: str = "5300108") -> None:
    identifier = str(uuid4())
    repository.completed_imports.add(identifier)
    rows = [_assessment(identifier, entity, i) for i in range(1, 8)]
    rows[0] = rows[0].model_copy(update={"score_classification": ScoreClassification.INICIAL})
    rows[4] = rows[4].model_copy(update={"confidentiality_status": "C"})
    rows[5] = rows[5].model_copy(update={"score_classification": ScoreClassification.NAO_AVALIADO})
    rows[6] = rows[6].model_copy(update={"is_consolidated": True})
    repository.assessments[(identifier, entity)] = rows
    repository.public_assessment_aggregates = [
        PublicAssessmentAggregate(
            data_import_id=identifier,
            entity_id=entity,
            entity_name="Brasília",
            entity_type="Distrito Federal",
            assessment_version="Synthetic 2026",
            item_count=7,
            evaluated_count=6,
            maturity_counts={},
        )
    ]


async def test_bootstrap_ranks_once_and_generates_questions_with_unknown_criteria() -> None:
    repository = InMemoryProblemRepository()
    seed(repository)
    service = ProblemService(repository=repository, automatic_initial_diagnostic=True)
    questionnaires = QuestionnaireService(
        repository=InMemoryQuestionnaireRepository(),
        ai_repository=InMemoryAiRunRepository(),
        problem_service=service,
        model=FakeQuestionnaireModel(),
        model_name="synthetic",
    )
    async with _client(InMemoryIdentityRepository(), service, questionnaires) as client:
        headers = await _authenticated_headers(client)
        top = (await client.get("/api/v1/manager/problems/top", headers=headers)).json()
        assert top["status"] == "READY"
        assert [p["source"]["source_record_number"] for p in top["items"]] == [2, 3, 4]
        assert all(c["score"] is None for p in top["items"] for c in p["criteria"])
        repeated = (await client.get("/api/v1/manager/problems/top", headers=headers)).json()
        assert repeated["prioritization_run_id"] == top["prioritization_run_id"]
        assert len(repository.materializations) == len(repository.prioritizations) == 1
        full = (await client.get("/api/v1/manager/problems", headers=headers)).json()
        assert [p["source"]["source_record_number"] for p in full["items"]] == [2, 3, 4, 1]
        public = (await client.get("/api/v1/public/problems")).json()
        assert public["regions"] == []
        problem = top["items"][1]["id"]
        selected = await client.post(
            f"/api/v1/manager/prioritizations/{top['prioritization_run_id']}/selection",
            json={"problem_id": problem},
            headers=headers,
        )
        assert selected.status_code == 200
        question = await client.post(
            f"/api/v1/manager/problems/{problem}/questionnaire",
            headers={**headers, "Idempotency-Key": "initial-questionnaire-001"},
        )
        assert question.status_code == 200, question.text
        assert len(question.json()["questions"]) == 5
        assert question.json()["prompt_version"] == QUESTIONNAIRE_PROMPT_VERSION
        seed(repository)
        refreshed = (await client.get("/api/v1/manager/problems/top", headers=headers)).json()
        assert refreshed["prioritization_run_id"] != top["prioritization_run_id"]


async def test_bootstrap_requires_confirmation_and_never_uses_another_state() -> None:
    repository = InMemoryProblemRepository()
    seed(repository, "3500000")
    service = ProblemService(repository=repository, automatic_initial_diagnostic=True)
    questionnaires = QuestionnaireService(
        repository=InMemoryQuestionnaireRepository(),
        ai_repository=InMemoryAiRunRepository(),
        problem_service=service,
        model=FakeQuestionnaireModel(),
        model_name="synthetic",
    )
    async with _client(InMemoryIdentityRepository(), service, questionnaires) as client:
        assert (await client.get("/api/v1/manager/problems/top")).status_code == 401
        headers = await _authenticated_headers(client, confirm_jurisdiction=False)
        assert (
            await client.get("/api/v1/manager/problems/top", headers=headers)
        ).status_code == 409
        await client.patch(
            "/api/v1/manager/profile", json={"jurisdiction_confirmed": True}, headers=headers
        )
        top = (await client.get("/api/v1/manager/problems/top", headers=headers)).json()
        assert top["items"] == []
        assert repository.materializations == []

