"""Vertical private resolution and structured report workflow tests."""

from app.modules.action_plans.service import ActionPlanService
from app.modules.auth.models import Role
from app.modules.chat.service import ChatService
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.service import QuestionnaireService
from app.modules.resolutions.service import ResolutionService
from tests.action_plan_fakes import FakeActionPlanModel, InMemoryActionPlanRepository
from tests.ai_fakes import InMemoryAiRunRepository
from tests.auth_fakes import InMemoryIdentityRepository
from tests.chat_fakes import FakeChatModel, InMemoryChatRepository
from tests.integration.test_chat_api import _answer_questionnaire, _create_questionnaire
from tests.integration.test_problem_api import _authenticated_headers, _seed_ready_diagnostic
from tests.integration.test_questionnaire_api import _client
from tests.problem_fakes import InMemoryProblemRepository
from tests.questionnaire_fakes import FakeQuestionnaireModel, InMemoryQuestionnaireRepository
from tests.resolution_fakes import FakeResolutionReportModel, InMemoryResolutionRepository


def _services(
    *,
    report_mutation: str | None = None,
) -> tuple[
    ProblemService,
    InMemoryProblemRepository,
    QuestionnaireService,
    ActionPlanService,
    ChatService,
    ResolutionService,
    InMemoryResolutionRepository,
    FakeResolutionReportModel,
]:
    problem_repository = InMemoryProblemRepository()
    problem_service = ProblemService(repository=problem_repository)
    questionnaire_repository = InMemoryQuestionnaireRepository()
    action_plan_repository = InMemoryActionPlanRepository()
    chat_repository = InMemoryChatRepository()
    ai_repository = InMemoryAiRunRepository()
    chat_service = ChatService(
        repository=chat_repository,
        action_plan_repository=action_plan_repository,
        questionnaire_repository=questionnaire_repository,
        ai_repository=ai_repository,
        model=FakeChatModel(),
        model_name="gpt-5.6-luna",
        max_turns=30,
        history_message_limit=12,
    )
    action_plan_service = ActionPlanService(
        repository=action_plan_repository,
        questionnaire_repository=questionnaire_repository,
        ai_repository=ai_repository,
        model=FakeActionPlanModel(),
        model_name="gpt-5.6-terra",
        job_lease_seconds=90,
        chat_session_coordinator=chat_service,
    )
    questionnaire_service = QuestionnaireService(
        repository=questionnaire_repository,
        ai_repository=ai_repository,
        problem_service=problem_service,
        model=FakeQuestionnaireModel(),
        model_name="gpt-5.6-terra",
        action_plan_coordinator=action_plan_service,
    )
    resolution_repository = InMemoryResolutionRepository()
    report_model = FakeResolutionReportModel(mutation=report_mutation)
    resolution_service = ResolutionService(
        repository=resolution_repository,
        action_plan_repository=action_plan_repository,
        action_plan_service=action_plan_service,
        questionnaire_repository=questionnaire_repository,
        chat_repository=chat_repository,
        ai_repository=ai_repository,
        model=report_model,
        model_name="gpt-5.6-terra",
        job_lease_seconds=90,
        chat_transcript_message_limit=60,
        chat_session_coordinator=chat_service,
    )
    return (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        chat_service,
        resolution_service,
        resolution_repository,
        report_model,
    )


async def _advance_to_in_progress(
    client: object,
    *,
    run_id: str,
    problem_id: str,
    action_plan_service: ActionPlanService,
) -> tuple[dict[str, str], dict, str]:
    headers, questionnaire = await _create_questionnaire(client, run_id, problem_id)
    action_plan_id = questionnaire["action_plan_id"]
    await _answer_questionnaire(client, headers, questionnaire)
    generated = await action_plan_service.process_next()
    assert generated is not None
    accepted = await client.post(  # type: ignore[attr-defined]
        f"/api/v1/manager/action-plans/{action_plan_id}/decision",
        json={"decision": "ACCEPT"},
        headers=headers,
    )
    assert accepted.status_code == 200
    return headers, questionnaire, action_plan_id


async def _complete_steps(client: object, headers: dict[str, str], action_plan_id: str) -> None:
    for step_id in ("step_1", "step_2"):
        completed = await client.patch(  # type: ignore[attr-defined]
            f"/api/v1/manager/action-plans/{action_plan_id}/steps/{step_id}",
            json={"completed": True},
            headers=headers,
        )
        assert completed.status_code == 200


def _payload() -> dict[str, str]:
    return {
        "responsible_agency_name": "Secretaria Municipal de Meio Ambiente",
        "completion_description": (
            "As áreas técnicas registraram a revisão e o encaminhamento institucional sugerido."
        ),
        "official_document_reference": (
            "https://documentos.example.gov.br/processos/registro-sintetico-2026"
        ),
    }


async def test_resolution_is_idempotent_and_report_uses_full_private_context() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        chat_service,
        resolution_service,
        resolution_repository,
        report_model,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(),
        problem_service,
        questionnaire_service,
        action_plan_service,
        chat_service,
        resolution_service,
    ) as client:
        headers, _questionnaire, action_plan_id = await _advance_to_in_progress(
            client,
            run_id=run_id,
            problem_id=problem_ids[0],
            action_plan_service=action_plan_service,
        )
        chat = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/chat/messages",
            json={"message": "Como registrar o encaminhamento sugerido?"},
            headers={**headers, "Idempotency-Key": "resolution-chat-context-0001"},
        )
        assert chat.status_code == 200
        too_early = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json=_payload(),
            headers={**headers, "Idempotency-Key": "resolution-submit-early-0001"},
        )
        assert too_early.status_code == 409

        await _complete_steps(client, headers, action_plan_id)
        submit_headers = {**headers, "Idempotency-Key": "resolution-submit-valid-0002"}
        submitted = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json=_payload(),
            headers=submit_headers,
        )
        repeated = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json=_payload(),
            headers=submit_headers,
        )
        assert submitted.status_code == repeated.status_code == 202
        assert submitted.json() == repeated.json()
        assert submitted.json()["report_status"] == "PENDING"
        assert submitted.json()["publication_status"] == "PRIVATE"
        assert "não comprova" in submitted.json()["report_disclaimer"]
        persisted_resolution = resolution_repository.resolutions[submitted.json()["id"]]
        assert persisted_resolution.chat_session_id is not None

        plan = await client.get(f"/api/v1/manager/action-plans/{action_plan_id}", headers=headers)
        assert plan.json()["state"] == "COMPLETED_REPORTED"
        assert plan.json()["resolution_id"] == submitted.json()["id"]

        generated = await resolution_service.process_next()
        assert generated is not None
        assert generated.report_status == "READY"
        assert len(report_model.calls) == 1
        model_input, repair, safety_identifier = report_model.calls[0]
        assert repair is False
        assert safety_identifier
        assert len(model_input.questions) == len(model_input.answers) == 5
        assert len(model_input.plan.steps) == 2
        assert len(model_input.chat_history) == 2
        assert model_input.statement.official_reference_type == "HTTPS_URL"

        fetched = await client.get(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution", headers=headers
        )
        assert fetched.status_code == 200
        assert fetched.json()["report_status"] == "READY"
        assert fetched.json()["report"]["pending_verifications"]
        assert "ai_run_ids" not in fetched.json()
        assert "input_hash" not in fetched.json()

        resumed = await client.post(
            f"/api/v1/manager/problems/{problem_ids[0]}/questionnaire",
            headers={**headers, "Idempotency-Key": "questionnaire-resume-completed-0001"},
        )
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "ANSWERED"
        assert resumed.json()["action_plan_id"] == action_plan_id

        conflict = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json={**_payload(), "completion_description": "Uma declaração diferente e válida."},
            headers={**headers, "Idempotency-Key": "resolution-submit-conflict-0003"},
        )
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"


async def test_resolution_enforces_owner_jurisdiction_role_and_safe_reference() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        chat_service,
        resolution_service,
        _resolution_repository,
        _report_model,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    identity_repository = InMemoryIdentityRepository()
    async with _client(
        identity_repository,
        problem_service,
        questionnaire_service,
        action_plan_service,
        chat_service,
        resolution_service,
    ) as client:
        headers, _questionnaire, action_plan_id = await _advance_to_in_progress(
            client,
            run_id=run_id,
            problem_id=problem_ids[0],
            action_plan_service=action_plan_service,
        )
        await _complete_steps(client, headers, action_plan_id)
        second_headers = await _authenticated_headers(
            client,
            email="second.resolution.manager@example.com",
            cpf_base="135792468",
        )
        wrong_owner = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json=_payload(),
            headers={**second_headers, "Idempotency-Key": "resolution-wrong-owner-0001"},
        )
        assert wrong_owner.status_code == 404

        unsafe_url = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json={**_payload(), "official_document_reference": "https://127.0.0.1/private"},
            headers={**headers, "Idempotency-Key": "resolution-private-url-0002"},
        )
        assert unsafe_url.status_code == 422
        unsafe_pii = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json={**_payload(), "completion_description": "Contato pessoa@example.org registrado."},
            headers={**headers, "Idempotency-Key": "resolution-private-pii-0003"},
        )
        assert unsafe_pii.status_code == 422
        assert unsafe_pii.json()["error"]["code"] == "RESOLUTION_CONTENT_UNSAFE"

        changed = await client.patch(
            "/api/v1/manager/profile", json={"cep": "01001-000"}, headers=headers
        )
        assert changed.status_code == 200
        confirmed = await client.patch(
            "/api/v1/manager/profile",
            json={"jurisdiction_confirmed": True},
            headers=headers,
        )
        assert confirmed.status_code == 200
        wrong_jurisdiction = await client.get(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution", headers=headers
        )
        assert wrong_jurisdiction.status_code == 404

        manager = await identity_repository.find_user_by_email("diagnostic.manager@example.com")
        assert manager is not None
        identity_repository.set_role(manager.id, Role.ADMIN)
        wrong_role = await client.get(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution", headers=headers
        )
        assert wrong_role.status_code == 403


async def test_invalid_report_output_gets_one_repair_and_fails_closed() -> None:
    (
        problem_service,
        problem_repository,
        questionnaire_service,
        action_plan_service,
        chat_service,
        resolution_service,
        resolution_repository,
        report_model,
    ) = _services(report_mutation="foreign_source")
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, problem_service)
    async with _client(
        InMemoryIdentityRepository(),
        problem_service,
        questionnaire_service,
        action_plan_service,
        chat_service,
        resolution_service,
    ) as client:
        headers, _questionnaire, action_plan_id = await _advance_to_in_progress(
            client,
            run_id=run_id,
            problem_id=problem_ids[0],
            action_plan_service=action_plan_service,
        )
        await _complete_steps(client, headers, action_plan_id)
        submitted = await client.post(
            f"/api/v1/manager/action-plans/{action_plan_id}/resolution",
            json=_payload(),
            headers={**headers, "Idempotency-Key": "resolution-invalid-report-0001"},
        )
        assert submitted.status_code == 202
        assert await resolution_service.process_next() is None
        assert [repair for _payload_value, repair, _safety in report_model.calls] == [False, True]
        persisted = resolution_repository.resolutions[submitted.json()["id"]]
        assert persisted.report_status == "FAILED"
        assert persisted.generation_error_code == "MODEL_CONTRACT_ERROR"
        assert persisted.report is None
