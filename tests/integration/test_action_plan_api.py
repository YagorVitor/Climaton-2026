"""Vertical action-plan workflow tests with synthetic users and model doubles."""

from app.modules.action_plans.service import ActionPlanService
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.service import QuestionnaireService
from tests.action_plan_fakes import FakeActionPlanModel, InMemoryActionPlanRepository
from tests.ai_fakes import InMemoryAiRunRepository
from tests.auth_fakes import InMemoryIdentityRepository
from tests.integration.test_problem_api import _authenticated_headers, _seed_ready_diagnostic
from tests.integration.test_questionnaire_api import _client
from tests.problem_fakes import InMemoryProblemRepository
from tests.questionnaire_fakes import FakeQuestionnaireModel, InMemoryQuestionnaireRepository


def _services(
    *,
    plan_contract_failures: int = 0,
) -> tuple[
    ProblemService,
    InMemoryProblemRepository,
    QuestionnaireService,
    ActionPlanService,
    InMemoryActionPlanRepository,
    FakeActionPlanModel,
]:
    problem_repository = InMemoryProblemRepository()
    problem_service = ProblemService(repository=problem_repository)
    questionnaire_repository = InMemoryQuestionnaireRepository()
    action_plan_repository = InMemoryActionPlanRepository()
    ai_repository = InMemoryAiRunRepository()
    action_model = FakeActionPlanModel(contract_failures=plan_contract_failures)
    action_plan_service = ActionPlanService(
        repository=action_plan_repository,
        questionnaire_repository=questionnaire_repository,
        ai_repository=ai_repository,
        model=action_model,
        model_name="gpt-5.6-terra",
        job_lease_seconds=90,
    )
    questionnaire_service = QuestionnaireService(
        repository=questionnaire_repository,
        ai_repository=ai_repository,
        problem_service=problem_service,
        model=FakeQuestionnaireModel(),
        model_name="gpt-5.6-terra",
        action_plan_coordinator=action_plan_service,
    )
    return (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        action_plan_repository,
        action_model,
    )


async def _create_answered_questionnaire(client: object, run_id: str, problem_id: str) -> tuple:
    headers = await _authenticated_headers(client)  # type: ignore[arg-type]
    selection = await client.post(  # type: ignore[attr-defined]
        f"/api/v1/manager/prioritizations/{run_id}/selection",
        json={"problem_id": problem_id},
        headers=headers,
    )
    assert selection.status_code == 200
    created = await client.post(  # type: ignore[attr-defined]
        f"/api/v1/manager/problems/{problem_id}/questionnaire",
        headers={**headers, "Idempotency-Key": "action-plan-questionnaire-0001"},
    )
    assert created.status_code == 200
    questionnaire = created.json()
    answers = {
        "answers": [
            {"question_id": question["id"], "option_id": question["options"][0]["id"]}
            for question in questionnaire["questions"]
        ]
    }
    answered = await client.post(  # type: ignore[attr-defined]
        f"/api/v1/manager/questionnaires/{questionnaire['id']}/answers",
        json=answers,
        headers={**headers, "Idempotency-Key": "action-plan-answers-0001"},
    )
    assert answered.status_code == 200
    return headers, answered.json()


async def test_answer_enqueue_worker_review_accept_and_backend_progress() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        _action_plan_repository,
        model,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(),
        problem_service,
        questionnaire_service,
        action_plan_service,
    ) as client:
        headers, answered = await _create_answered_questionnaire(client, run_id, problem_ids[0])
        action_plan_id = answered["action_plan_id"]
        assert action_plan_id

        queued = await client.get(f"/api/v1/manager/action-plans/{action_plan_id}", headers=headers)
        assert queued.status_code == 200
        assert queued.json()["state"] == "GENERATING"
        assert queued.json()["job_status"] == "PENDING"

        generated = await action_plan_service.process_next()
        assert generated is not None
        assert generated.state == "PLAN_REVIEW"
        assert model.calls == [False]
        assert await action_plan_service.process_next() is None
        assert model.calls == [False]

        review = await client.get(f"/api/v1/manager/action-plans/{action_plan_id}", headers=headers)
        assert review.status_code == 200
        assert review.json()["state"] == "PLAN_REVIEW"
        assert review.json()["progress_percent"] == 0
        assert len(review.json()["steps"]) == 2
        assert "adequação técnica" in review.json()["disclaimer"]

        accepted = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/decision",
            json={"decision": "ACCEPT", "review_comment": "Revisão sintética."},
            headers=headers,
        )
        assert accepted.status_code == 200
        assert accepted.json()["state"] == "IN_PROGRESS"

        first = await client.patch(
            f"/api/v1/manager/action-plans/{action_plan_id}/steps/step_1",
            json={"completed": True},
            headers=headers,
        )
        assert first.status_code == 200
        assert first.json()["state"] == "IN_PROGRESS"
        assert first.json()["progress_percent"] == 50

        repeated = await client.patch(
            f"/api/v1/manager/action-plans/{action_plan_id}/steps/step_1",
            json={"completed": True},
            headers=headers,
        )
        assert repeated.status_code == 200
        assert repeated.json()["progress_percent"] == 50

        final = await client.patch(
            f"/api/v1/manager/action-plans/{action_plan_id}/steps/step_2",
            json={"completed": True},
            headers=headers,
        )
        assert final.status_code == 200
        assert final.json()["state"] == "AWAITING_EVIDENCE"
        assert final.json()["completed_steps"] == final.json()["total_steps"] == 2
        assert final.json()["progress_percent"] == 100


async def test_action_plan_rejects_wrong_owner_and_invalid_state() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        _action_plan_repository,
        _model,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(),
        problem_service,
        questionnaire_service,
        action_plan_service,
    ) as client:
        headers, answered = await _create_answered_questionnaire(client, run_id, problem_ids[0])
        action_plan_id = answered["action_plan_id"]
        second_headers = await _authenticated_headers(
            client,
            email="second.action.plan.manager@example.com",
            cpf_base="135792468",
        )
        unauthorized = await client.get(
            f"/api/v1/manager/action-plans/{action_plan_id}", headers=second_headers
        )
        assert unauthorized.status_code == 404
        assert unauthorized.json()["error"]["code"] == "ACTION_PLAN_NOT_FOUND"

        too_early = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/decision",
            json={"decision": "ACCEPT"},
            headers=headers,
        )
        assert too_early.status_code == 409
        assert too_early.json()["error"]["code"] == "ACTION_PLAN_INVALID_STATE"

        await action_plan_service.process_next()
        rejected = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/decision",
            json={"decision": "REJECT", "review_comment": "Revisar premissas."},
            headers=headers,
        )
        assert rejected.status_code == 200
        assert rejected.json()["state"] == "REJECTED"
        step_after_rejection = await client.patch(
            f"/api/v1/manager/action-plans/{action_plan_id}/steps/step_1",
            json={"completed": True},
            headers=headers,
        )
        assert step_after_rejection.status_code == 409

        changed = await client.patch(
            "/api/v1/manager/profile",
            json={"cep": "01001-000"},
            headers=headers,
        )
        assert changed.status_code == 200
        confirmed = await client.patch(
            "/api/v1/manager/profile",
            json={"jurisdiction_confirmed": True},
            headers=headers,
        )
        assert confirmed.status_code == 200
        wrong_jurisdiction = await client.get(
            f"/api/v1/manager/action-plans/{action_plan_id}", headers=headers
        )
        assert wrong_jurisdiction.status_code == 404


async def test_contract_failure_gets_one_repair_and_fails_closed() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        action_plan_repository,
        model,
    ) = _services(plan_contract_failures=2)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(),
        problem_service,
        questionnaire_service,
        action_plan_service,
    ) as client:
        headers, answered = await _create_answered_questionnaire(client, run_id, problem_ids[0])
        action_plan_id = answered["action_plan_id"]
        assert await action_plan_service.process_next() is None
        failed = await client.get(f"/api/v1/manager/action-plans/{action_plan_id}", headers=headers)

    assert model.calls == [False, True]
    assert failed.status_code == 200
    assert failed.json()["state"] == "GENERATING"
    assert failed.json()["job_status"] == "FAILED"
    assert failed.json()["generation_error_code"] == "MODEL_CONTRACT_ERROR"
    assert action_plan_repository.plans[action_plan_id].steps == []
