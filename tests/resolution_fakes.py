"""Deterministic private-resolution repository and report model doubles."""

from datetime import datetime
from uuid import uuid4

from app.integrations.openai.reports import (
    ResolutionReportModelContractError,
    ResolutionReportModelResult,
)
from app.integrations.openai.responses import ModelUsage
from app.modules.action_plans.models import ActionPlanRecord
from app.modules.resolutions.errors import ResolutionIdempotencyConflictError
from app.modules.resolutions.models import (
    ResolutionRecord,
    ResolutionReportInput,
    ResolutionReportJobRecord,
    ResolutionReportOutput,
    ResolutionReportStatus,
    ResolutionReservation,
    ResolutionStatement,
)


def resolution_report_output(payload: ResolutionReportInput) -> ResolutionReportOutput:
    return ResolutionReportOutput(
        resolution_id=payload.resolution_id,
        action_plan_id=payload.action_plan_id,
        problem_id=payload.problem_id,
        title="Relato privado da ação climática",
        executive_summary=(
            "Segundo a declaração do gestor, as etapas do plano foram executadas e registradas."
        ),
        problem_context="O diagnóstico indicou uma oportunidade de fortalecimento institucional.",
        actions_reported=[
            "O gestor informou a validação interna e o encaminhamento institucional."
        ],
        outcomes_reported=["O gestor relatou que o encaminhamento ficou registrado."],
        pending_verifications=[
            "A referência oficial e os resultados declarados ainda requerem revisão humana."
        ],
        source_ids=[payload.allowed_source_ids[0]],
    )


class FakeResolutionReportModel:
    def __init__(self, *, contract_failures: int = 0, mutation: str | None = None) -> None:
        self.contract_failures = contract_failures
        self.mutation = mutation
        self.calls: list[tuple[ResolutionReportInput, bool, str]] = []

    async def generate(
        self,
        payload: ResolutionReportInput,
        *,
        ai_run_id: str,
        safety_identifier: str,
        repair: bool,
    ) -> ResolutionReportModelResult:
        del ai_run_id
        self.calls.append((payload, repair, safety_identifier))
        if len(self.calls) <= self.contract_failures:
            raise ResolutionReportModelContractError("Synthetic invalid report contract")
        output = resolution_report_output(payload)
        if self.mutation == "foreign_source":
            output = output.model_copy(update={"source_ids": ["foreign-source"]})
        elif self.mutation == "wrong_identity":
            output = output.model_copy(update={"resolution_id": "wrong-resolution"})
        elif self.mutation == "pii":
            output = output.model_copy(update={"executive_summary": "Contato pessoa@example.org"})
        return ResolutionReportModelResult(
            response_id=f"response-{uuid4()}",
            output=output,
            usage=ModelUsage(input_tokens=320, output_tokens=240, total_tokens=560),
            latency_ms=30,
        )


class InMemoryResolutionRepository:
    def __init__(self) -> None:
        self.resolutions: dict[str, ResolutionRecord] = {}
        self.jobs: dict[str, ResolutionReportJobRecord] = {}

    async def ensure_ready(self) -> None:
        return None

    async def reserve(
        self,
        *,
        plan: ActionPlanRecord,
        chat_session_id: str | None,
        statement: ResolutionStatement,
        input_hash: str,
        idempotency_key_hash: str,
        model: str,
        prompt_version: str,
        schema_version: str,
        report_disclaimer: str,
        created_at: datetime,
    ) -> ResolutionReservation:
        for existing in self.resolutions.values():
            if existing.action_plan_id != plan.id:
                continue
            if (
                existing.input_hash != input_hash
                or existing.idempotency_key_hash != idempotency_key_hash
            ):
                raise ResolutionIdempotencyConflictError
            return ResolutionReservation(resolution=existing, created=False)
        resolution_id = str(uuid4())
        job_id = str(uuid4())
        resolution = ResolutionRecord(
            id=resolution_id,
            action_plan_id=plan.id,
            questionnaire_id=plan.questionnaire_id,
            problem_id=plan.problem_id,
            manager_id=plan.manager_id,
            chat_session_id=chat_session_id,
            statement=statement,
            input_hash=input_hash,
            idempotency_key_hash=idempotency_key_hash,
            report_status=ResolutionReportStatus.PENDING,
            model=model,
            prompt_version=prompt_version,
            schema_version=schema_version,
            report_disclaimer=report_disclaimer,
            job_id=job_id,
            created_at=created_at,
            updated_at=created_at,
            reported_at=created_at,
        )
        self.resolutions[resolution_id] = resolution
        self.jobs[job_id] = ResolutionReportJobRecord(
            id=job_id,
            resolution_id=resolution_id,
            input_hash=input_hash,
            status=ResolutionReportStatus.PENDING,
            attempts=0,
            created_at=created_at,
            updated_at=created_at,
        )
        return ResolutionReservation(resolution=resolution, created=True)

    async def get(self, resolution_id: str) -> ResolutionRecord | None:
        return self.resolutions.get(resolution_id)

    async def get_by_plan(self, action_plan_id: str) -> ResolutionRecord | None:
        return next(
            (
                resolution
                for resolution in self.resolutions.values()
                if resolution.action_plan_id == action_plan_id
            ),
            None,
        )

    async def claim_next(
        self,
        *,
        now: datetime,
        lease_until: datetime,
    ) -> ResolutionReportJobRecord | None:
        for identifier, job in self.jobs.items():
            if job.attempts < job.max_attempts and (
                job.status is ResolutionReportStatus.PENDING
                or (
                    job.status is ResolutionReportStatus.RUNNING
                    and job.lease_until is not None
                    and job.lease_until <= now
                )
            ):
                claimed = job.model_copy(
                    update={
                        "status": ResolutionReportStatus.RUNNING,
                        "attempts": job.attempts + 1,
                        "lease_until": lease_until,
                        "updated_at": now,
                    }
                )
                self.jobs[identifier] = claimed
                resolution = self.resolutions[job.resolution_id]
                self.resolutions[job.resolution_id] = resolution.model_copy(
                    update={"report_status": ResolutionReportStatus.RUNNING, "updated_at": now}
                )
                return claimed
        return None

    async def mark_report_generated(
        self,
        job_id: str,
        *,
        output: ResolutionReportOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> ResolutionRecord:
        job = self.jobs[job_id]
        resolution = self.resolutions[job.resolution_id].model_copy(
            update={
                "report_status": ResolutionReportStatus.READY,
                "report": output,
                "ai_run_ids": ai_run_ids,
                "generation_error_code": None,
                "updated_at": updated_at,
            }
        )
        self.resolutions[resolution.id] = resolution
        self.jobs[job_id] = job.model_copy(
            update={
                "status": ResolutionReportStatus.READY,
                "lease_until": None,
                "error_code": None,
                "updated_at": updated_at,
            }
        )
        return resolution

    async def mark_report_failed(
        self,
        job_id: str,
        *,
        error_code: str,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> None:
        job = self.jobs.get(job_id)
        if job is None:
            return
        self.jobs[job_id] = job.model_copy(
            update={
                "status": ResolutionReportStatus.FAILED,
                "lease_until": None,
                "error_code": error_code,
                "updated_at": updated_at,
            }
        )
        resolution = self.resolutions[job.resolution_id]
        self.resolutions[resolution.id] = resolution.model_copy(
            update={
                "report_status": ResolutionReportStatus.FAILED,
                "ai_run_ids": ai_run_ids,
                "generation_error_code": error_code,
                "updated_at": updated_at,
            }
        )
