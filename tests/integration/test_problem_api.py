from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import uuid4

from httpx2 import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.security import OpaqueTokenManager, PasswordManager
from app.main import create_app
from app.modules.auth.models import Sector
from app.modules.auth.service import IdentityService
from app.modules.climate_data.schemas import ScoreClassification
from app.modules.problems.errors import PrioritizationInputError
from app.modules.problems.models import (
    ClimateAssessmentSource,
    CriterionAssessment,
    CriterionAuthor,
    CriterionName,
    GeoBoundingBox,
    GeoPoint,
    GeoPolygon,
    MaterializationSpec,
    PrioritizationSpec,
    PriorityBandRules,
    ProblemCriteriaInput,
    PublicAssessmentAggregate,
    RegionalGeometry,
)
from app.modules.problems.service import ProblemService
from tests.auth_fakes import FakeCepProvider, InMemoryIdentityRepository
from tests.conftest import FakeDatabaseManager
from tests.problem_fakes import InMemoryProblemRepository


def _synthetic_cpf(base: str = "246813579") -> str:
    digits = [int(value) for value in base]
    for length in (9, 10):
        subtotal = sum(digits[index] * (length + 1 - index) for index in range(length))
        remainder = (subtotal * 10) % 11
        digits.append(0 if remainder == 10 else remainder)
    return "".join(str(value) for value in digits)


def _assessment(data_import_id: str, entity_id: str, record: int) -> ClimateAssessmentSource:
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
        score_classification=ScoreClassification.SEM_PROGRESSO,
        score_value=Decimal("0"),
        assessment_comment=f"Synthetic problem candidate {record}.",
        confidentiality_status="P",
        is_consolidated=False,
    )


def _criteria(problem_id: str, score: int, source_id: str) -> ProblemCriteriaInput:
    return ProblemCriteriaInput(
        problem_id=problem_id,
        criteria=[
            CriterionAssessment(
                criterion=criterion,
                score=score,
                explanation="Synthetic criterion explanation.",
                source_ids=[source_id],
                author=CriterionAuthor.HUMAN,
                confidence=Decimal("0.80"),
            )
            for criterion in CriterionName
        ],
    )


async def _seed_ready_diagnostic(
    repository: InMemoryProblemRepository,
    service: ProblemService,
) -> tuple[str, list[str]]:
    import_id = str(uuid4())
    entity_id = "synthetic-brasilia"
    repository.completed_imports.add(import_id)
    repository.assessments[(import_id, entity_id)] = [
        _assessment(import_id, entity_id, record) for record in range(1, 6)
    ]
    materialization = await service.materialize(
        MaterializationSpec(
            data_import_id=import_id,
            entity_id=entity_id,
            jurisdiction_city="Brasília",
            jurisdiction_state="DF",
            mapping_version="synthetic-map-v1",
            included_classifications=[ScoreClassification.SEM_PROGRESSO],
            rule_version="synthetic-candidates-v1",
            regional_geometry=RegionalGeometry(
                centroid=GeoPoint(coordinates=(-47.8825, -15.7942)),
                bounding_box=GeoBoundingBox(coordinates=(-48.30, -16.10, -47.30, -15.40)),
                boundary=GeoPolygon(
                    coordinates=[
                        [
                            (-48.20, -16.00),
                            (-47.40, -16.00),
                            (-47.40, -15.50),
                            (-48.20, -15.50),
                            (-48.20, -16.00),
                        ]
                    ]
                ),
                source_id="synthetic-regional-geometry",
                source_version="synthetic-v1",
            ),
        )
    )
    problems = await repository.list_problems_for_materialization(materialization.id)
    scores = [5, 4, 3, 2, 1]
    run = await service.prioritize(
        PrioritizationSpec(
            materialization_run_id=materialization.id,
            sector=Sector.ENVIRONMENT,
            rubric_version="synthetic-rubric-v1",
            band_rules=PriorityBandRules(
                red_min=Decimal("70"),
                yellow_min=Decimal("40"),
                version="synthetic-bands-v1",
            ),
            criteria_by_problem=[
                _criteria(problem.id, score, problem.source.climate_assessment_id)
                for problem, score in zip(problems, scores, strict=True)
            ],
            run_version="synthetic-run-v1",
        )
    )
    return run.id, [problem.id for problem in problems]


@asynccontextmanager
async def _client(
    identity_repository: InMemoryIdentityRepository,
    problem_service: ProblemService,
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
    )
    transport = ASGITransport(app=application, raise_app_exceptions=False)
    async with (
        application.router.lifespan_context(application),
        AsyncClient(transport=transport, base_url="http://testserver") as client,
    ):
        yield client


async def _authenticated_headers(
    client: AsyncClient,
    *,
    confirm_jurisdiction: bool = True,
    email: str = "diagnostic.manager@example.com",
    cpf_base: str = "246813579",
) -> dict[str, str]:
    payload = {
        "full_name": "Gestora Sintética",
        "cpf": _synthetic_cpf(cpf_base),
        "email": email,
        "phone": "(61) 91234-5678",
        "password": "synthetic-password-strong",
        "cep": "70040-900",
        "sector": "meio_ambiente",
    }
    assert (await client.post("/api/v1/auth/register", json=payload)).status_code == 201
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    headers = {"Authorization": f"Bearer {login.json()['tokens']['access_token']}"}
    if confirm_jurisdiction:
        confirmed = await client.patch(
            "/api/v1/manager/profile",
            json={"jurisdiction_confirmed": True},
            headers=headers,
        )
        assert confirmed.status_code == 200
    return headers


async def test_top_list_detail_and_outside_top_three_selection_use_one_ranking() -> None:
    problem_repository = InMemoryProblemRepository()
    service = ProblemService(repository=problem_repository)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, service)
    identity_repository = InMemoryIdentityRepository()

    async with _client(identity_repository, service) as client:
        assert (await client.get("/api/v1/manager/problems/top")).status_code == 401
        headers = await _authenticated_headers(client)

        top = await client.get("/api/v1/manager/problems/top", headers=headers)
        assert top.status_code == 200
        top_body = top.json()
        assert top_body["status"] == "READY"
        assert top_body["prioritization_run_id"] == run_id
        assert [item["rank"] for item in top_body["items"]] == [1, 2, 3]
        assert top_body["recommended_problem_id"] == top_body["items"][0]["id"]
        assert [item["priority_band"] for item in top_body["items"]] == [
            "RED",
            "RED",
            "YELLOW",
        ]

        first_page = await client.get(
            "/api/v1/manager/problems", params={"limit": 2}, headers=headers
        )
        first_body = first_page.json()
        second_page = await client.get(
            "/api/v1/manager/problems",
            params={"limit": 3, "cursor": first_body["next_cursor"]},
            headers=headers,
        )
        all_items = first_body["items"] + second_page.json()["items"]
        assert [item["rank"] for item in all_items] == [1, 2, 3, 4, 5]
        assert len(problem_repository.prioritizations) == 1

        invalid_cursor = await client.get(
            "/api/v1/manager/problems",
            params={"cursor": "invalid"},
            headers=headers,
        )
        assert invalid_cursor.status_code == 422

        detail = await client.get(f"/api/v1/manager/problems/{all_items[0]['id']}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["source"]["data_import_id"]
        assert len(detail.json()["criteria"]) == 4

        outside_top = all_items[4]["id"]
        assert outside_top in problem_ids
        selection = await client.post(
            f"/api/v1/manager/prioritizations/{run_id}/selection",
            json={
                "problem_id": outside_top,
                "selection_reason": "Synthetic human choice.",
            },
            headers=headers,
        )
        assert selection.status_code == 200
        assert selection.json()["selection"]["selected_from_top_three"] is False

    assert problem_repository.selection_audits[0]["selected_from_top_three"] is False


async def test_diagnostic_scope_follows_confirmed_jurisdiction_and_sector() -> None:
    problem_repository = InMemoryProblemRepository()
    service = ProblemService(repository=problem_repository)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, service)
    async with _client(InMemoryIdentityRepository(), service) as client:
        headers = await _authenticated_headers(client, confirm_jurisdiction=False)

        unconfirmed = await client.get("/api/v1/manager/problems/top", headers=headers)
        assert unconfirmed.status_code == 409
        assert unconfirmed.json()["error"]["code"] == "JURISDICTION_NOT_CONFIRMED"

        confirmed = await client.patch(
            "/api/v1/manager/profile",
            json={"jurisdiction_confirmed": True},
            headers=headers,
        )
        assert confirmed.status_code == 200
        assert (await client.get("/api/v1/manager/problems/top", headers=headers)).json()[
            "status"
        ] == "READY"

        changed_cep = await client.patch(
            "/api/v1/manager/profile",
            json={"cep": "01001-000"},
            headers=headers,
        )
        assert changed_cep.status_code == 200
        assert (
            await client.get("/api/v1/manager/problems/top", headers=headers)
        ).status_code == 409
        assert (
            await client.patch(
                "/api/v1/manager/profile",
                json={"jurisdiction_confirmed": True},
                headers=headers,
            )
        ).status_code == 200
        wrong_jurisdiction = await client.get("/api/v1/manager/problems/top", headers=headers)
        assert wrong_jurisdiction.json()["status"] == "PENDING_CONFIGURATION"

        changed_sector = await client.patch(
            "/api/v1/manager/profile",
            json={"sector": "infraestrutura"},
            headers=headers,
        )
        assert changed_sector.status_code == 200
        no_sector_mapping = await client.get("/api/v1/manager/problems/top", headers=headers)
        assert no_sector_mapping.json()["status"] == "PENDING_CONFIGURATION"

        forbidden_selection = await client.post(
            f"/api/v1/manager/prioritizations/{run_id}/selection",
            json={"problem_id": problem_ids[0]},
            headers=headers,
        )
        assert forbidden_selection.status_code == 404


async def test_geospatial_context_uses_the_authorized_run_and_persisted_metrics() -> None:
    problem_repository = InMemoryProblemRepository()
    service = ProblemService(repository=problem_repository)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, service)
    async with _client(InMemoryIdentityRepository(), service) as client:
        assert (await client.get("/api/v1/manager/geospatial-context")).status_code == 401
        headers = await _authenticated_headers(client, confirm_jurisdiction=False)
        unconfirmed = await client.get("/api/v1/manager/geospatial-context", headers=headers)
        assert unconfirmed.status_code == 409
        assert unconfirmed.json()["error"]["code"] == "JURISDICTION_NOT_CONFIRMED"
        confirmed = await client.patch(
            "/api/v1/manager/profile",
            json={"jurisdiction_confirmed": True},
            headers=headers,
        )
        assert confirmed.status_code == 200
        response = await client.get("/api/v1/manager/geospatial-context", headers=headers)

        assert response.status_code == 200
        payload = response.json()
        assert payload["status"] == "READY"
        assert payload["prioritization_run_id"] == run_id
        assert payload["scope"]["region_id"] == "synthetic-brasilia"
        assert payload["scope"]["state_code"] == "DF"
        assert payload["geometry"]["centroid"]["coordinates"] == [-47.8825, -15.7942]
        assert payload["geometry"]["source_version"] == "synthetic-v1"
        assert payload["metrics"] == {
            "candidate_count": 5,
            "ranked_count": 5,
            "top_three_count": 3,
            "high_priority_count": 2,
            "medium_priority_count": 2,
            "lower_priority_count": 1,
            "complete_coverage_count": 5,
            "confidence_available_count": 5,
        }
        assert payload["priority_clusters"][0]["top_problem_ids"] == problem_ids[:3]
        assert payload["physical_problem_points_available"] is False


async def test_public_problems_exposes_ready_regions_without_authentication() -> None:
    problem_repository = InMemoryProblemRepository()
    service = ProblemService(repository=problem_repository)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, service)
    materialization = problem_repository.materializations[0]
    geometry = materialization.jurisdiction.regional_geometry
    assert geometry is not None
    problem_repository.regional_geometries[("5300108", "synthetic-map-v1")] = geometry
    problem_repository.public_assessment_aggregates = [
        PublicAssessmentAggregate(
            data_import_id="synthetic-import",
            entity_id="5300108",
            entity_name="Distrito Federal",
            entity_type="Distrito Federal",
            assessment_version="Synthetic 2026",
            item_count=45,
            evaluated_count=43,
            maturity_counts={
                ScoreClassification.SEM_PROGRESSO: 12,
                ScoreClassification.INICIAL: 31,
                ScoreClassification.NAO_AVALIADO: 2,
            },
        )
    ]
    async with _client(InMemoryIdentityRepository(), service) as client:
        response = await client.get("/api/v1/public/problems")

    assert response.status_code == 200
    regions = response.json()["regions"]
    assert len(regions) == 1
    region = regions[0]
    assert region["id"] == run_id
    assert region["region_name"] == "Brasília"
    assert region["sector"] == "meio_ambiente"
    assert region["geometry"]["centroid"]["coordinates"] == [-47.8825, -15.7942]
    assert region["ranked_problem_count"] == 5
    assert [item["id"] for item in region["items"]] == problem_ids[:3]
    assert all(item["is_top_three"] for item in region["items"])
    assessment_regions = response.json()["assessment_regions"]
    assert len(assessment_regions) == 1
    assert assessment_regions[0]["id"] == "5300108"
    assert assessment_regions[0]["evaluated_count"] == 43
    assert assessment_regions[0]["coverage"] == "0.9555555555555555555555555556"


async def test_pending_methodology_never_exposes_or_selects_a_fictitious_ranking() -> None:
    problem_repository = InMemoryProblemRepository()
    service = ProblemService(repository=problem_repository)
    _ready_run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, service)
    materialization_id = problem_repository.materializations[0].id
    pending = await service.prioritize(
        PrioritizationSpec(
            materialization_run_id=materialization_id,
            sector=Sector.ENVIRONMENT,
            run_version="synthetic-run-v2-pending",
        )
    )
    async with _client(InMemoryIdentityRepository(), service) as client:
        headers = await _authenticated_headers(client)
        top = await client.get("/api/v1/manager/problems/top", headers=headers)
        assert top.status_code == 200
        assert top.json()["status"] == "PENDING_METHODOLOGY"
        assert top.json()["items"] == []

        selection = await client.post(
            f"/api/v1/manager/prioritizations/{pending.id}/selection",
            json={"problem_id": problem_ids[0]},
            headers=headers,
        )
        assert selection.status_code == 409
        assert selection.json()["error"]["code"] == "DIAGNOSTIC_NOT_READY"


async def test_selection_is_owned_independently_by_each_manager() -> None:
    problem_repository = InMemoryProblemRepository()
    service = ProblemService(repository=problem_repository)
    run_id, problem_ids = await _seed_ready_diagnostic(problem_repository, service)
    async with _client(InMemoryIdentityRepository(), service) as client:
        first_headers = await _authenticated_headers(client)
        second_headers = await _authenticated_headers(
            client,
            email="second.diagnostic.manager@example.com",
            cpf_base="135792468",
        )

        first = await client.post(
            f"/api/v1/manager/prioritizations/{run_id}/selection",
            json={"problem_id": problem_ids[0]},
            headers=first_headers,
        )
        second = await client.post(
            f"/api/v1/manager/prioritizations/{run_id}/selection",
            json={"problem_id": problem_ids[4]},
            headers=second_headers,
        )

        assert first.status_code == second.status_code == 200
        assert first.json()["selection"]["manager_id"] != second.json()["selection"]["manager_id"]
        assert len(problem_repository.selections) == 2


async def test_prioritization_version_rejects_changed_inputs() -> None:
    problem_repository = InMemoryProblemRepository()
    service = ProblemService(repository=problem_repository)
    await _seed_ready_diagnostic(problem_repository, service)
    materialization = problem_repository.materializations[0]
    problems = await problem_repository.list_problems_for_materialization(materialization.id)
    changed_spec = PrioritizationSpec(
        materialization_run_id=materialization.id,
        sector=Sector.ENVIRONMENT,
        rubric_version="synthetic-rubric-v1",
        band_rules=PriorityBandRules(
            red_min=Decimal("70"),
            yellow_min=Decimal("40"),
            version="synthetic-bands-v1",
        ),
        criteria_by_problem=[
            _criteria(problem.id, 1, problem.source.climate_assessment_id) for problem in problems
        ],
        run_version="synthetic-run-v1",
    )

    try:
        await service.prioritize(changed_spec)
    except PrioritizationInputError as exc:
        assert "different inputs" in str(exc)
    else:
        raise AssertionError("Changed inputs reused an immutable run version")
