"""Initial governance-gap ordering from observed public maturity, without imputed criteria."""

import hashlib
import unicodedata
from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from app.modules.auth.models import UserRecord
from app.modules.climate_data.schemas import ScoreClassification
from app.modules.problems.models import (
    CriterionAssessment,
    CriterionName,
    DiagnosticStatus,
    MaterializationSpec,
    PrioritizationResult,
    PrioritizationRun,
    PriorityBand,
    PriorityBandRules,
)
from app.modules.problems.repository import ProblemRepository

if TYPE_CHECKING:
    from app.modules.problems.service import ProblemService

VERSION = "governance-gap-v1"


def normalize(value: str) -> str:
    return " ".join(
        "".join(c for c in unicodedata.normalize("NFD", value) if not unicodedata.combining(c))
        .casefold()
        .split()
    )


async def ensure_initial_diagnostic(
    service: "ProblemService",
    repository: ProblemRepository,
    user: UserRecord,
    current: PrioritizationRun | None,
) -> None:
    from app.modules.problems.service import IBGE_STATE_CODES

    if current and current.status is DiagnosticStatus.READY and current.weights_version != VERSION:
        return
    aggregates = await repository.list_public_assessment_aggregates(limit=6000)
    regional = [
        a for a in aggregates if IBGE_STATE_CODES.get(a.entity_id[:2]) == user.jurisdiction.state
    ]
    municipal = [
        a
        for a in regional
        if normalize(a.entity_type) == "municipio"
        and normalize(a.entity_name) == normalize(user.jurisdiction.city)
    ]
    broader = [a for a in regional if normalize(a.entity_type) in {"estado", "distrito federal"}]
    source = next(iter(municipal or broader), None)
    if source is None:
        return
    if current and current.weights_version == VERSION:
        previous = await repository.get_materialization(current.materialization_run_id)
        if previous and previous.spec.data_import_id == source.data_import_id:
            # Keep geometry and source snapshots frozen for this imported version.
            return
    scope_hash = hashlib.sha256(
        f"{user.jurisdiction.city}:{user.jurisdiction.state}".encode()
    ).hexdigest()[:16]
    materialization = await service.materialize(
        MaterializationSpec(
            data_import_id=source.data_import_id,
            entity_id=source.entity_id,
            jurisdiction_city=user.jurisdiction.city,
            jurisdiction_state=user.jurisdiction.state,
            mapping_version=f"public-entity-match-v1:{scope_hash}",
            included_classifications=[
                ScoreClassification.SEM_PROGRESSO,
                ScoreClassification.INICIAL,
            ],
            rule_version=f"{VERSION}:{scope_hash}",
            regional_geometry=await repository.get_latest_regional_geometry(
                entity_id=source.entity_id
            ),
        )
    )
    if await repository.find_prioritization(materialization.id, user.sector, VERSION):
        return
    problems = await repository.list_problems_for_materialization(materialization.id)
    # Stable source order resolves equal maturity without inventing relative urgency.
    problems.sort(
        key=lambda p: (
            0 if p.maturity_status is ScoreClassification.SEM_PROGRESSO else 1,
            p.source.source_record_number,
            p.id,
        )
    )
    results = []
    for rank, problem in enumerate(problems, 1):
        absent = problem.maturity_status is ScoreClassification.SEM_PROGRESSO
        results.append(
            PrioritizationResult(
                id=problem.id,
                prioritization_run_id="pending-persistence",
                problem_id=problem.id,
                criteria=[
                    CriterionAssessment(
                        criterion=name,
                        explanation=(
                            "Não estimado pela avaliação de maturidade. A confirmar com o gestor."
                        ),
                    )
                    for name in CriterionName
                ],
                weighted_score=None,
                priority_score=Decimal(100 if absent else 50),
                priority_band=PriorityBand.RED if absent else PriorityBand.YELLOW,
                rank=rank,
                coverage=Decimal(0),
                confidence=None,
            )
        )
    await repository.save_prioritization(
        materialization=materialization,
        sector=user.sector,
        status=DiagnosticStatus.READY if results else DiagnosticStatus.PENDING_EVIDENCE,
        rubric_version=VERSION,
        weights_version=VERSION,
        band_rules=PriorityBandRules(red_min=Decimal(100), yellow_min=Decimal(50), version=VERSION),
        run_version=VERSION,
        input_hash=hashlib.sha256(
            f"{materialization.id}:{user.sector}:{VERSION}".encode()
        ).hexdigest(),
        results=results,
        created_at=datetime.now(UTC),
    )
