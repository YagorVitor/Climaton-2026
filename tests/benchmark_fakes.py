from datetime import datetime
from uuid import uuid4

from app.integrations.openai.benchmarks import BenchmarkSimilarityModelResult
from app.integrations.openai.responses import ModelUsage
from app.modules.benchmarks.errors import BenchmarkConflictError, BenchmarkNotFoundError
from app.modules.benchmarks.models import (
    BenchmarkCaseRecord,
    BenchmarkSimilarityInput,
    BenchmarkSimilarityMatch,
    BenchmarkSimilarityOutput,
    BenchmarkStatus,
)


class FakeBenchmarkSimilarityModel:
    def __init__(self) -> None:
        self.calls = 0
        self.payloads: list[BenchmarkSimilarityInput] = []

    async def classify(
        self,
        payload: BenchmarkSimilarityInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
    ) -> BenchmarkSimilarityModelResult:
        del ai_run_id
        assert len(safety_identifier) == 64
        self.calls += 1
        self.payloads.append(payload)
        return BenchmarkSimilarityModelResult(
            response_id="resp_benchmark_fake",
            output=BenchmarkSimilarityOutput(
                matches=[
                    BenchmarkSimilarityMatch(
                        benchmark_case_id=candidate.benchmark_case_id,
                        similar=True,
                        confidence=0.87,
                        explanation="Contexto institucional e ação relatada são semelhantes.",
                        case_title="Formalização de um fluxo de governança",
                        case_summary=(
                            "O relato descreve uma lacuna de governança e a formalização "
                            "de um fluxo interno para organizar os encaminhamentos."
                        ),
                    )
                    for candidate in payload.candidates
                ]
            ),
            usage=ModelUsage(input_tokens=40, output_tokens=20, total_tokens=60),
            latency_ms=5,
        )


class InMemoryBenchmarkRepository:
    def __init__(self) -> None:
        self.cases: dict[str, BenchmarkCaseRecord] = {}

    async def ensure_ready(self) -> None:
        return None

    async def create(self, case: BenchmarkCaseRecord) -> BenchmarkCaseRecord:
        if any(item.resolution_id == case.resolution_id for item in self.cases.values()):
            raise BenchmarkConflictError
        persisted = case.model_copy(update={"id": str(uuid4())})
        self.cases[persisted.id] = persisted
        return persisted

    async def get(self, case_id: str) -> BenchmarkCaseRecord | None:
        return self.cases.get(case_id)

    async def get_by_resolution(self, resolution_id: str) -> BenchmarkCaseRecord | None:
        return next(
            (item for item in self.cases.values() if item.resolution_id == resolution_id), None
        )

    async def review(
        self,
        case_id: str,
        *,
        approved: bool,
        reviewer_id: str,
        comment: str | None,
        reviewed_at: datetime,
        public_summary: str | None = None,
    ) -> BenchmarkCaseRecord:
        case = self.cases.get(case_id)
        if case is None or case.status is not BenchmarkStatus.PENDING_REVIEW:
            raise BenchmarkNotFoundError
        updated = case.model_copy(
            update={
                "status": BenchmarkStatus.APPROVED if approved else BenchmarkStatus.REJECTED,
                **({"public_summary": public_summary} if public_summary is not None else {}),
                "review_comment": comment,
                "reviewed_by": reviewer_id,
                "reviewed_at": reviewed_at,
                "updated_at": reviewed_at,
            }
        )
        self.cases[case_id] = updated
        return updated

    async def list_for_review(
        self, *, status: BenchmarkStatus, limit: int, offset: int
    ) -> list[BenchmarkCaseRecord]:
        cases = sorted(
            (case for case in self.cases.values() if case.status is status),
            key=lambda case: (case.created_at, case.id),
        )
        return cases[offset : offset + limit]

    async def list_candidates(
        self, *, limit: int, exclude_manager_id: str | None = None
    ) -> list[BenchmarkCaseRecord]:
        return [
            item
            for item in self.cases.values()
            if item.status is BenchmarkStatus.APPROVED
            and item.publication_authorized
            and item.contact_authorized
            and item.manager_id != exclude_manager_id
        ][:limit]

    async def list_approved(self, *, limit: int) -> list[BenchmarkCaseRecord]:
        return [
            item
            for item in self.cases.values()
            if item.status is BenchmarkStatus.APPROVED and item.publication_authorized
        ][:limit]
