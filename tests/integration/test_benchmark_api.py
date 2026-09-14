"""Reviewed benchmark cases expose contact only to authenticated managers."""

from app.modules.action_plans.service import ActionPlanService
from app.modules.auth.models import Role
from app.modules.benchmarks.models import BenchmarkStatus
from app.modules.benchmarks.service import BenchmarkService
from app.modules.chat.service import ChatService
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.service import QuestionnaireService
from app.modules.resolutions.service import ResolutionService
from tests.action_plan_fakes import FakeActionPlanModel, InMemoryActionPlanRepository
from tests.ai_fakes import InMemoryAiRunRepository
from tests.auth_fakes import InMemoryIdentityRepository
from tests.benchmark_fakes import FakeBenchmarkSimilarityModel, InMemoryBenchmarkRepository
from tests.chat_fakes import FakeChatModel, InMemoryChatRepository
from tests.integration.test_problem_api import _authenticated_headers, _seed_ready_diagnostic
from tests.integration.test_questionnaire_api import _client
from tests.integration.test_resolution_api import _advance_to_in_progress, _complete_steps, _payload
from tests.problem_fakes import InMemoryProblemRepository
from tests.questionnaire_fakes import FakeQuestionnaireModel, InMemoryQuestionnaireRepository
from tests.resolution_fakes import FakeResolutionReportModel, InMemoryResolutionRepository


def _services() -> tuple[
    ProblemService,
    InMemoryProblemRepository,
    QuestionnaireService,
    ActionPlanService,
    ChatService,
    ResolutionService,
    BenchmarkService,
]:
    problems = InMemoryProblemRepository()
    problem_service = ProblemService(repository=problems)
    questionnaires = InMemoryQuestionnaireRepository()
    plans = InMemoryActionPlanRepository()
    chats = InMemoryChatRepository()
    ai_runs = InMemoryAiRunRepository()
    chat_service = ChatService(
        repository=chats,
        action_plan_repository=plans,
        questionnaire_repository=questionnaires,
        ai_repository=ai_runs,
        model=FakeChatModel(),
        model_name="gpt-5.6-luna",
        max_turns=30,
        history_message_limit=12,
    )
    plan_service = ActionPlanService(
        repository=plans,
        questionnaire_repository=questionnaires,
        ai_repository=ai_runs,
        model=FakeActionPlanModel(),
        model_name="gpt-5.6-terra",
        job_lease_seconds=90,
        chat_session_coordinator=chat_service,
    )
    questionnaire_service = QuestionnaireService(
        repository=questionnaires,
        ai_repository=ai_runs,
        problem_service=problem_service,
        model=FakeQuestionnaireModel(),
        model_name="gpt-5.6-terra",
        action_plan_coordinator=plan_service,
    )
    resolutions = InMemoryResolutionRepository()
    resolution_service = ResolutionService(
        repository=resolutions,
        action_plan_repository=plans,
        action_plan_service=plan_service,
        questionnaire_repository=questionnaires,
        chat_repository=chats,
        ai_repository=ai_runs,
        model=FakeResolutionReportModel(),
        model_name="gpt-5.6-terra",
        job_lease_seconds=90,
        chat_transcript_message_limit=60,
        chat_session_coordinator=chat_service,
    )
    benchmark_service = BenchmarkService(
        repository=InMemoryBenchmarkRepository(),
        resolution_repository=resolutions,
        questionnaire_repository=questionnaires,
        problem_repository=problems,
        problem_service=problem_service,
        ai_repository=ai_runs,
        similarity_model=FakeBenchmarkSimilarityModel(),
        similarity_model_name="gpt-5.6-luna",
    )
    return (
        problem_service,
        problems,
        questionnaire_service,
        plan_service,
        chat_service,
        resolution_service,
        benchmark_service,
    )


async def test_reviewed_purple_point_hides_public_contact_and_shows_it_to_managers() -> None:
    (
        problem_service,
        problems,
        questionnaire_service,
        plan_service,
        chat_service,
        resolution_service,
        benchmark_service,
    ) = _services()
    run_id, problem_ids = await _seed_ready_diagnostic(problems, problem_service)
    identities = InMemoryIdentityRepository()
    async with _client(
        identities,
        problem_service,
        questionnaire_service,
        plan_service,
        chat_service,
        resolution_service,
        benchmark_service,
    ) as client:
        owner_headers, _questionnaire, plan_id = await _advance_to_in_progress(
            client, run_id=run_id, problem_id=problem_ids[0], action_plan_service=plan_service
        )
        await _complete_steps(client, owner_headers, plan_id)
        resolution = await client.post(
            f"/api/v1/manager/action-plans/{plan_id}/resolution",
            json=_payload(),
            headers={**owner_headers, "Idempotency-Key": "benchmark-resolution-0001"},
        )
        assert resolution.status_code == 202
        assert await resolution_service.process_next() is not None

        submitted = await client.post(
            f"/api/v1/manager/resolutions/{resolution.json()['id']}/benchmark",
            json={
                "publication_authorized": True,
                "contact_authorized": True,
                "institutional_contact_label": "Coordenação Municipal de Meio Ambiente",
                "institutional_contact_email": "coordenacao@municipio.example.gov.br",
            },
            headers=owner_headers,
        )
        assert submitted.status_code == 201
        assert submitted.json()["status"] == "PENDING_REVIEW"
        assert (await client.get("/api/v1/public/benchmarks")).json()["items"] == []

        admin_headers = await _authenticated_headers(
            client, email="benchmark.admin@example.com", cpf_base="135792468"
        )
        admin = await identities.find_user_by_email("benchmark.admin@example.com")
        assert admin is not None
        identities.set_role(admin.id, Role.ADMIN)
        case_id = submitted.json()["id"]
        review_path = f"/api/v1/review/benchmark-cases/{case_id}"
        for path in ["/api/v1/review/benchmark-cases", review_path]:
            assert (await client.get(path)).status_code == 401
            assert (await client.get(path, headers=owner_headers)).status_code == 403
        assert (
            await client.post(
                f"{review_path}/decision", json={"decision": "APPROVE"}, headers=owner_headers
            )
        ).status_code == 403
        queue = await client.get("/api/v1/review/benchmark-cases", headers=admin_headers)
        assert queue.status_code == 200
        assert queue.json()["items"][0]["id"] == case_id
        assert queue.json()["next_offset"] is None
        detail = await client.get(review_path, headers=admin_headers)
        assert detail.status_code == 200
        assert detail.json()["report_ready"] is True
        assert detail.json()["actions_reported"]
        assert detail.json()["statement"]["official_document_reference"]
        assert detail.json()["position"]["coordinates"] == [-47.8825, -15.7942]
        assert "chat_history" not in detail.text
        unsafe = await client.post(
            f"{review_path}/decision",
            json={
                "decision": "APPROVE",
                "public_summary": "Fale com pessoa@example.com para saber mais.",
            },
            headers=admin_headers,
        )
        assert unsafe.status_code == 422
        approved = await client.post(
            f"/api/v1/review/benchmark-cases/{submitted.json()['id']}/decision",
            json={
                "decision": "APPROVE",
                "review_comment": "Caso sintético revisado.",
                "public_summary": "Caso sintético de governança climática municipal.",
            },
            headers=admin_headers,
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "APPROVED"
        assert (
            await client.post(
                f"{review_path}/decision", json={"decision": "REJECT"}, headers=admin_headers
            )
        ).status_code == 409
        assert (await client.get("/api/v1/review/benchmark-cases", headers=admin_headers)).json()[
            "items"
        ] == []
        history = await client.get(
            "/api/v1/review/benchmark-cases?status=APPROVED", headers=admin_headers
        )
        assert history.json()["items"][0]["review_comment"] == "Caso sintético revisado."

        public = await client.get("/api/v1/public/benchmarks")
        assert public.status_code == 200
        point = public.json()["items"][0]
        assert point["marker_color"] == "PURPLE"
        assert point["public_summary"] == approved.json()["public_summary"]
        assert point["position"] == {
            "type": "Point",
            "coordinates": [-47.8825, -15.7942],
        }
        assert "contact" not in public.text
        assert "email" not in public.text

        other_headers = await _authenticated_headers(
            client, email="other.benchmark.manager@example.com", cpf_base="987654321"
        )
        # A full candidate window of the requesting manager's own cases must not
        # hide an eligible case from another manager.
        other = await identities.find_user_by_email("other.benchmark.manager@example.com")
        assert other is not None
        repository = benchmark_service._repository
        assert isinstance(repository, InMemoryBenchmarkRepository)
        approved_case = repository.cases[submitted.json()["id"]]
        repository.cases = {
            "own-case": approved_case.model_copy(update={"id": "own-case", "manager_id": other.id}),
            **repository.cases,
        }
        benchmark_service._candidate_limit = 1
        modal = await client.get(
            f"/api/v1/manager/problems/{problem_ids[0]}/benchmarks", headers=other_headers
        )
        assert modal.status_code == 200
        assert modal.json()["items"][0]["similarity_confidence"] == 0.87
        assert modal.json()["items"][0]["similarity_explanation"]
        assert modal.json()["items"][0]["case_title"]
        assert modal.json()["items"][0]["case_summary"]
        assert modal.json()["items"][0]["similarity_ai_run_id"]
        assert modal.json()["items"][0]["position"] == point["position"]
        assert modal.json()["items"][0]["axis_name"] == point["axis_name"]
        assert (
            modal.json()["items"][0]["institutional_contact_label"]
            == "Coordenação Municipal de Meio Ambiente"
        )
        assert (
            modal.json()["items"][0]["institutional_contact_email"]
            == "coordenacao@municipio.example.gov.br"
        )

        duplicate = await client.post(
            f"/api/v1/manager/resolutions/{resolution.json()['id']}/benchmark",
            json={
                "publication_authorized": True,
                "contact_authorized": True,
                "institutional_contact_label": "Outro canal",
                "institutional_contact_email": "outro@municipio.example.gov.br",
            },
            headers=owner_headers,
        )
        assert duplicate.status_code == 409

        # Missing consent must block approval, and missing geometry must never
        # produce a fabricated map position. Rejection remains possible.
        withheld = approved_case.model_copy(
            update={
                "id": "withheld-case",
                "problem_id": "missing-problem",
                "status": BenchmarkStatus.PENDING_REVIEW,
                "contact_authorized": False,
            }
        )
        repository.cases[withheld.id] = withheld
        missing_position = await client.get(
            "/api/v1/review/benchmark-cases/withheld-case", headers=admin_headers
        )
        assert missing_position.json()["position"] is None
        assert (
            await client.post(
                "/api/v1/review/benchmark-cases/withheld-case/decision",
                json={"decision": "APPROVE"},
                headers=admin_headers,
            )
        ).status_code == 409
        rejected = await client.post(
            "/api/v1/review/benchmark-cases/withheld-case/decision",
            json={"decision": "REJECT", "review_comment": "Contato não autorizado."},
            headers=admin_headers,
        )
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "REJECTED"
        assert withheld.id not in {
            item["id"] for item in (await client.get("/api/v1/public/benchmarks")).json()["items"]
        }
        page_one = await client.get(
            "/api/v1/review/benchmark-cases?status=APPROVED&limit=1", headers=admin_headers
        )
        assert page_one.json()["next_offset"] == 1
        page_two = await client.get(
            "/api/v1/review/benchmark-cases?status=APPROVED&limit=1&offset=1",
            headers=admin_headers,
        )
        assert page_one.json()["items"][0]["id"] != page_two.json()["items"][0]["id"]
        assert page_two.json()["next_offset"] is None
