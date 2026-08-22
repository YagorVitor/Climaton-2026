"""Reviewed benchmark cases expose contact only to authenticated managers."""

from app.modules.action_plans.service import ActionPlanService
from app.modules.auth.models import Role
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
        approved = await client.post(
            f"/api/v1/review/benchmark-cases/{submitted.json()['id']}/decision",
            json={"decision": "APPROVE", "review_comment": "Caso sintético revisado."},
            headers=admin_headers,
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "APPROVED"

        public = await client.get("/api/v1/public/benchmarks")
        assert public.status_code == 200
        point = public.json()["items"][0]
        assert point["marker_color"] == "PURPLE"
        assert point["position"] == {
            "type": "Point",
            "coordinates": [-47.8825, -15.7942],
        }
        assert "contact" not in public.text
        assert "email" not in public.text

        other_headers = await _authenticated_headers(
            client, email="other.benchmark.manager@example.com", cpf_base="987654321"
        )
        modal = await client.get(
            f"/api/v1/manager/problems/{problem_ids[0]}/benchmarks", headers=other_headers
        )
        assert modal.status_code == 200
        assert modal.json()["items"][0]["similarity_confidence"] == 0.87
        assert modal.json()["items"][0]["similarity_explanation"]
        assert modal.json()["items"][0]["similarity_ai_run_id"]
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
