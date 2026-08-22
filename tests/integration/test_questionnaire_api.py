"""Vertical questionnaire API tests with synthetic identities and model doubles."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from httpx2 import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.security import OpaqueTokenManager, PasswordManager
from app.main import create_app
from app.modules.action_plans.service import ActionPlanService
from app.modules.auth.service import IdentityService
from app.modules.benchmarks.service import BenchmarkService
from app.modules.chat.service import ChatService
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.service import QuestionnaireService
from app.modules.resolutions.service import ResolutionService
from tests.ai_fakes import InMemoryAiRunRepository
from tests.auth_fakes import FakeCepProvider, InMemoryIdentityRepository
from tests.conftest import FakeDatabaseManager
from tests.integration.test_problem_api import (
    _authenticated_headers,
    _seed_ready_diagnostic,
)
from tests.problem_fakes import InMemoryProblemRepository
from tests.questionnaire_fakes import (
    FakeQuestionnaireModel,
    InMemoryQuestionnaireRepository,
)


@asynccontextmanager
async def _client(
    identity_repository: InMemoryIdentityRepository,
    problem_service: ProblemService,
    questionnaire_service: QuestionnaireService,
    action_plan_service: ActionPlanService | None = None,
    chat_service: ChatService | None = None,
    resolution_service: ResolutionService | None = None,
    benchmark_service: BenchmarkService | None = None,
) -> AsyncIterator[AsyncClient]:
    settings = Settings(_env_file=None, app_env="test", log_level="CRITICAL")
    identity_service = IdentityService(
        repository=identity_repository,
        cep_provider=FakeCepProvider(),
        password_manager=PasswordManager(time_cost=1, memory_cost=8_192, parallelism=1),
        token_manager=OpaqueTokenManager(settings.auth_token_hmac_key.get_secret_value()),
        cpf_hmac_key=settings.cpf_lookup_hmac_key.get_secret_value(),
        access_token_ttl_seconds=settings.access_token_ttl_seconds,
        refresh_token_ttl_seconds=settings.refresh_token_ttl_seconds,
        max_failed_attempts=settings.auth_max_failed_attempts,
        lockout_seconds=settings.auth_lockout_seconds,
        rate_limit_attempts=settings.auth_rate_limit_attempts,
        rate_limit_window_seconds=settings.auth_rate_limit_window_seconds,
    )
    application = create_app(
        settings,
        FakeDatabaseManager(),
        identity_service,
        problem_service,
        questionnaire_service=questionnaire_service,
        action_plan_service=action_plan_service,
        chat_service=chat_service,
        resolution_service=resolution_service,
        benchmark_service=benchmark_service,
    )
    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        yield client


def _services(
    *,
    contract_failures: int = 0,
) -> tuple[
    ProblemService,
    InMemoryProblemRepository,
    QuestionnaireService,
    InMemoryQuestionnaireRepository,
    InMemoryAiRunRepository,
    FakeQuestionnaireModel,
]:
    problem_repository = InMemoryProblemRepository()
    problem_service = ProblemService(repository=problem_repository)
    questionnaire_repository = InMemoryQuestionnaireRepository()
    ai_repository = InMemoryAiRunRepository()
    model = FakeQuestionnaireModel(contract_failures=contract_failures)
    questionnaire_service = QuestionnaireService(
        repository=questionnaire_repository,
        ai_repository=ai_repository,
        problem_service=problem_service,
        model=model,
        model_name="gpt-5.6-terra",
    )
    return (
        problem_service,
        problem_repository,
        questionnaire_service,
        questionnaire_repository,
        ai_repository,
        model,
    )


async def test_selected_problem_generates_exact_5x3_and_persists_answers_idempotently() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        _questionnaire_repository,
        _ai_repository,
        model,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(), problem_service, questionnaire_service
    ) as client:
        headers = await _authenticated_headers(client)
        create_headers = {**headers, "Idempotency-Key": "questionnaire-create-0001"}

        unauthorized = await client.post(
            f"/api/v1/manager/problems/{problem_ids[4]}/questionnaire",
            headers={"Idempotency-Key": "questionnaire-create-0000"},
        )
        assert unauthorized.status_code == 401

        not_selected = await client.post(
            f"/api/v1/manager/problems/{problem_ids[4]}/questionnaire",
            headers=create_headers,
        )
        assert not_selected.status_code == 409
        assert not_selected.json()["error"]["code"] == "PROBLEM_SELECTION_REQUIRED"

        selection = await client.post(
            f"/api/v1/manager/prioritizations/{run_id}/selection",
            json={"problem_id": problem_ids[4], "selection_reason": "Escolha sintética."},
            headers=headers,
        )
        assert selection.status_code == 200
        assert selection.json()["selection"]["selected_from_top_three"] is False

        created = await client.post(
            f"/api/v1/manager/problems/{problem_ids[4]}/questionnaire",
            headers=create_headers,
        )
        repeated = await client.post(
            f"/api/v1/manager/problems/{problem_ids[4]}/questionnaire",
            headers=create_headers,
        )

        assert created.status_code == repeated.status_code == 200
        body = created.json()
        assert body == repeated.json()
        assert body["status"] == "READY"
        assert len(body["questions"]) == 5
        assert all(len(question["options"]) == 3 for question in body["questions"])
        assert model.calls == [False]

        resumed_create = await client.post(
            f"/api/v1/manager/problems/{problem_ids[4]}/questionnaire",
            headers={**headers, "Idempotency-Key": "questionnaire-create-0002"},
        )
        assert resumed_create.status_code == 200
        assert resumed_create.json() == body

        answers = {
            "answers": [
                {
                    "question_id": question["id"],
                    "option_id": question["options"][0]["id"],
                }
                for question in body["questions"]
            ]
        }
        answer_headers = {**headers, "Idempotency-Key": "questionnaire-answer-0001"}
        submitted = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=answers,
            headers=answer_headers,
        )
        submitted_again = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=answers,
            headers=answer_headers,
        )
        assert submitted.status_code == submitted_again.status_code == 200
        assert submitted.json() == submitted_again.json()
        assert submitted.json()["status"] == "ANSWERED"
        assert len(submitted.json()["answers"]) == 5
        resumed_answer = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=answers,
            headers={**headers, "Idempotency-Key": "questionnaire-answer-0002"},
        )
        assert resumed_answer.status_code == 200
        assert resumed_answer.json() == submitted.json()

        conflicting_answers = {"answers": [dict(answer) for answer in answers["answers"]]}
        conflicting_answers["answers"][0]["option_id"] = body["questions"][0]["options"][1]["id"]
        conflicting_answer = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=conflicting_answers,
            headers={**headers, "Idempotency-Key": "questionnaire-answer-0003"},
        )
        assert conflicting_answer.status_code == 409
        assert conflicting_answer.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"


async def test_answers_enforce_owner_jurisdiction_and_available_options() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        _questionnaire_repository,
        _ai_repository,
        _model,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(), problem_service, questionnaire_service
    ) as client:
        first_headers = await _authenticated_headers(client)
        assert (
            await client.post(
                f"/api/v1/manager/prioritizations/{run_id}/selection",
                json={"problem_id": problem_ids[0]},
                headers=first_headers,
            )
        ).status_code == 200
        created = await client.post(
            f"/api/v1/manager/problems/{problem_ids[0]}/questionnaire",
            headers={**first_headers, "Idempotency-Key": "questionnaire-owner-0001"},
        )
        body = created.json()
        invalid_answers = {
            "answers": [
                {
                    "question_id": question["id"],
                    "option_id": "option-not-authorized",
                }
                for question in body["questions"]
            ]
        }
        invalid = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=invalid_answers,
            headers={**first_headers, "Idempotency-Key": "questionnaire-invalid-0001"},
        )
        assert invalid.status_code == 422
        assert invalid.json()["error"]["code"] == "QUESTIONNAIRE_ANSWER_INVALID"

        second_headers = await _authenticated_headers(
            client,
            email="second.questionnaire.manager@example.com",
            cpf_base="135792468",
        )
        other_manager = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=invalid_answers,
            headers={**second_headers, "Idempotency-Key": "questionnaire-owner-0002"},
        )
        assert other_manager.status_code == 404
        assert other_manager.json()["error"]["code"] == "QUESTIONNAIRE_NOT_FOUND"

        assert (
            await client.patch(
                "/api/v1/manager/profile",
                json={"cep": "01001-000"},
                headers=first_headers,
            )
        ).status_code == 200
        assert (
            await client.patch(
                "/api/v1/manager/profile",
                json={"jurisdiction_confirmed": True},
                headers=first_headers,
            )
        ).status_code == 200
        wrong_jurisdiction = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=invalid_answers,
            headers={**first_headers, "Idempotency-Key": "questionnaire-owner-0003"},
        )
        assert wrong_jurisdiction.status_code == 404

        assert (
            await client.patch(
                "/api/v1/manager/profile",
                json={"sector": "infraestrutura"},
                headers=first_headers,
            )
        ).status_code == 200
        wrong_sector = await client.post(
            f"/api/v1/manager/questionnaires/{body['id']}/answers",
            json=invalid_answers,
            headers={**first_headers, "Idempotency-Key": "questionnaire-owner-0004"},
        )
        assert wrong_sector.status_code == 404


async def test_obvious_pii_in_context_is_blocked_before_model_call() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        questionnaire_repository,
        _ai_repository,
        model,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    problem = problem_repository.problems[problem_ids[0]]
    problem_repository.problems[problem.id] = problem.model_copy(
        update={"source_description": "Contato pessoal: pessoa@example.org."}
    )
    async with _client(
        InMemoryIdentityRepository(), problem_service, questionnaire_service
    ) as client:
        headers = await _authenticated_headers(client)
        await client.post(
            f"/api/v1/manager/prioritizations/{run_id}/selection",
            json={"problem_id": problem_ids[0]},
            headers=headers,
        )
        response = await client.post(
            f"/api/v1/manager/problems/{problem_ids[0]}/questionnaire",
            headers={**headers, "Idempotency-Key": "questionnaire-privacy-0001"},
        )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "QUESTIONNAIRE_CONTEXT_UNSAFE"
    assert model.calls == []
    assert questionnaire_repository.questionnaires == {}


async def test_contract_failure_gets_one_repair_and_then_fails_closed() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        questionnaire_repository,
        ai_repository,
        model,
    ) = _services(contract_failures=2)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(), problem_service, questionnaire_service
    ) as client:
        headers = await _authenticated_headers(client)
        assert (
            await client.post(
                f"/api/v1/manager/prioritizations/{run_id}/selection",
                json={"problem_id": problem_ids[0]},
                headers=headers,
            )
        ).status_code == 200
        response = await client.post(
            f"/api/v1/manager/problems/{problem_ids[0]}/questionnaire",
            headers={**headers, "Idempotency-Key": "questionnaire-repair-0001"},
        )

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "QUESTIONNAIRE_GENERATION_UNAVAILABLE"
    assert model.calls == [False, True]
    assert len(ai_repository.runs) == 2
    assert {run.status.value for run in ai_repository.runs.values()} == {"FAILED"}
    persisted = next(iter(questionnaire_repository.questionnaires.values()))
    assert persisted.status.value == "FAILED"
    assert persisted.generation_attempts == 2


async def test_single_contract_failure_is_repaired_once() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        questionnaire_repository,
        ai_repository,
        model,
    ) = _services(contract_failures=1)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(), problem_service, questionnaire_service
    ) as client:
        headers = await _authenticated_headers(client)
        await client.post(
            f"/api/v1/manager/prioritizations/{run_id}/selection",
            json={"problem_id": problem_ids[0]},
            headers=headers,
        )
        response = await client.post(
            f"/api/v1/manager/problems/{problem_ids[0]}/questionnaire",
            headers={**headers, "Idempotency-Key": "questionnaire-repair-0002"},
        )

    assert response.status_code == 200
    assert model.calls == [False, True]
    assert len(ai_repository.runs) == 2
    persisted = next(iter(questionnaire_repository.questionnaires.values()))
    assert persisted.status.value == "READY"
    assert persisted.generation_attempts == 2
