"""Deterministic action-plan repository and model doubles."""

from datetime import datetime
from uuid import uuid4

from app.integrations.openai.action_plans import (
    ActionPlanModelContractError,
    ActionPlanModelResult,
)
from app.integrations.openai.responses import ModelUsage
from app.modules.action_plans.errors import (
    ActionPlanInvalidStateError,
    ActionPlanNotFoundError,
    ActionPlanStepNotFoundError,
)
from app.modules.action_plans.models import (
    ActionPlanJobRecord,
    ActionPlanJobStatus,
    ActionPlanModelInput,
    ActionPlanModelOutput,
    ActionPlanRecord,
    ActionPlanState,
    ActionPlanStepDraft,
    ActionPlanStepRecord,
    ActionPlanTransition,
)


def action_plan_output(payload: ActionPlanModelInput) -> ActionPlanModelOutput:
    source_id = payload.context.source_id
    return ActionPlanModelOutput(
        action_plan_id=payload.action_plan_id,
        questionnaire_id=payload.questionnaire_id,
        problem_id=payload.problem_id,
        objective="Fortalecer de forma gradual a capacidade institucional indicada no diagnóstico.",
        rationale="A sequência sugerida começa pela validação interna e preserva revisão humana.",
        assumptions=["Há disponibilidade para validação técnica interna."],
        source_ids=[source_id],
        steps=[
            ActionPlanStepDraft(
                id="step_1",
                order=1,
                title="Validar o diagnóstico",
                description="Revisar o item priorizado com as áreas institucionais competentes.",
                suggested_responsible_role="Equipe técnica responsável",
                relative_deadline="Primeira etapa",
                dependencies=[],
                risks=["Contexto institucional incompleto"],
                resources=["Registro do diagnóstico"],
                execution_indicator="Revisão interna registrada",
                outcome_indicator="Diagnóstico validado ou contestado pela equipe",
                source_ids=[source_id],
            ),
            ActionPlanStepDraft(
                id="step_2",
                order=2,
                title="Definir encaminhamento",
                description=(
                    "Propor encaminhamento sujeito à análise técnica, legal e orçamentária."
                ),
                suggested_responsible_role="Gestor responsável",
                relative_deadline="Após a validação do diagnóstico",
                dependencies=["step_1"],
                risks=["Dependências institucionais não mapeadas"],
                resources=["Resultado da revisão interna"],
                execution_indicator="Encaminhamento documentado",
                outcome_indicator="Encaminhamento disponível para decisão competente",
                source_ids=[source_id],
            ),
        ],
    )


class FakeActionPlanModel:
    def __init__(
        self,
        *,
        contract_failures: int = 0,
        mutate_output: str | None = None,
    ) -> None:
        self.contract_failures = contract_failures
        self.mutate_output = mutate_output
        self.calls: list[bool] = []

    async def generate(
        self,
        payload: ActionPlanModelInput,
        *,
        ai_run_id: str,
        repair: bool,
    ) -> ActionPlanModelResult:
        self.calls.append(repair)
        if len(self.calls) <= self.contract_failures:
            raise ActionPlanModelContractError("Synthetic invalid contract")
        output = action_plan_output(payload)
        if self.mutate_output == "foreign_source":
            output = output.model_copy(update={"source_ids": ["foreign-source"]})
        elif self.mutate_output == "pii":
            output = output.model_copy(update={"objective": "Contatar pessoa@example.org"})
        elif self.mutate_output == "url":
            output = output.model_copy(update={"objective": "Consultar https://example.org"})
        return ActionPlanModelResult(
            response_id=f"response-{ai_run_id}",
            output=output,
            usage=ModelUsage(input_tokens=200, output_tokens=180, total_tokens=380),
            latency_ms=25,
        )


class InMemoryActionPlanRepository:
    def __init__(self) -> None:
        self.plans: dict[str, ActionPlanRecord] = {}
        self.jobs: dict[str, ActionPlanJobRecord] = {}

    async def ensure_ready(self) -> None:
        return None

    async def ensure_pending(
        self,
        *,
        questionnaire_id: str,
        problem_id: str,
        manager_id: str,
        model: str,
        prompt_version: str,
        schema_version: str,
        disclaimer_version: str,
        disclaimer: str,
        created_at: datetime,
    ) -> ActionPlanRecord:
        for plan in self.plans.values():
            if plan.questionnaire_id == questionnaire_id:
                return plan
        identifier = str(uuid4())
        record = ActionPlanRecord(
            id=identifier,
            questionnaire_id=questionnaire_id,
            problem_id=problem_id,
            manager_id=manager_id,
            state=ActionPlanState.QUESTIONNAIRE_PENDING,
            model=model,
            prompt_version=prompt_version,
            schema_version=schema_version,
            disclaimer_version=disclaimer_version,
            disclaimer=disclaimer,
            transitions=[
                ActionPlanTransition(
                    from_state=None,
                    to_state=ActionPlanState.DRAFT,
                    actor_type="system",
                    created_at=created_at,
                ),
                ActionPlanTransition(
                    from_state=ActionPlanState.DRAFT,
                    to_state=ActionPlanState.QUESTIONNAIRE_PENDING,
                    actor_type="system",
                    created_at=created_at,
                ),
            ],
            created_at=created_at,
            updated_at=created_at,
        )
        self.plans[identifier] = record
        return record

    async def get(self, action_plan_id: str) -> ActionPlanRecord | None:
        return self.plans.get(action_plan_id)

    async def enqueue(
        self,
        action_plan_id: str,
        *,
        input_hash: str,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        plan = self.plans[action_plan_id]
        if plan.state is not ActionPlanState.QUESTIONNAIRE_PENDING:
            if plan.input_hash == input_hash:
                return plan
            raise ActionPlanInvalidStateError
        job_id = str(uuid4())
        job = ActionPlanJobRecord(
            id=job_id,
            action_plan_id=action_plan_id,
            input_hash=input_hash,
            status=ActionPlanJobStatus.PENDING,
            attempts=0,
            created_at=updated_at,
            updated_at=updated_at,
        )
        self.jobs[job_id] = job
        transition = ActionPlanTransition(
            from_state=ActionPlanState.QUESTIONNAIRE_PENDING,
            to_state=ActionPlanState.GENERATING,
            actor_type="system",
            created_at=updated_at,
        )
        updated = plan.model_copy(
            update={
                "state": ActionPlanState.GENERATING,
                "input_hash": input_hash,
                "job_id": job_id,
                "job_status": ActionPlanJobStatus.PENDING,
                "transitions": [*plan.transitions, transition],
                "updated_at": updated_at,
            }
        )
        self.plans[action_plan_id] = updated
        return updated

    async def mark_completion_reported(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        resolution_id: str,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        plan = self.plans.get(action_plan_id)
        if plan is None or plan.manager_id != manager_id:
            raise ActionPlanNotFoundError
        if plan.state is ActionPlanState.COMPLETED_REPORTED and plan.resolution_id == resolution_id:
            return plan
        if (
            plan.state is not ActionPlanState.AWAITING_EVIDENCE
            or plan.total_steps == 0
            or plan.completed_steps != plan.total_steps
        ):
            raise ActionPlanInvalidStateError
        transition = ActionPlanTransition(
            from_state=ActionPlanState.AWAITING_EVIDENCE,
            to_state=ActionPlanState.COMPLETED_REPORTED,
            actor_type="manager",
            actor_id=manager_id,
            reason="Resolution completion was self-reported.",
            created_at=updated_at,
        )
        updated = plan.model_copy(
            update={
                "state": ActionPlanState.COMPLETED_REPORTED,
                "resolution_id": resolution_id,
                "transitions": [*plan.transitions, transition],
                "updated_at": updated_at,
            }
        )
        self.plans[action_plan_id] = updated
        return updated

    async def claim_next(
        self,
        *,
        now: datetime,
        lease_until: datetime,
    ) -> ActionPlanJobRecord | None:
        for identifier, job in self.jobs.items():
            if job.attempts < job.max_attempts and (
                job.status is ActionPlanJobStatus.PENDING
                or (
                    job.status is ActionPlanJobStatus.RUNNING
                    and job.lease_until is not None
                    and job.lease_until <= now
                )
            ):
                claimed = job.model_copy(
                    update={
                        "status": ActionPlanJobStatus.RUNNING,
                        "attempts": job.attempts + 1,
                        "lease_until": lease_until,
                        "updated_at": now,
                    }
                )
                self.jobs[identifier] = claimed
                plan = self.plans[job.action_plan_id]
                self.plans[job.action_plan_id] = plan.model_copy(
                    update={"job_status": ActionPlanJobStatus.RUNNING, "updated_at": now}
                )
                return claimed
        return None

    async def mark_generated(
        self,
        job_id: str,
        *,
        output: ActionPlanModelOutput,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> ActionPlanRecord:
        job = self.jobs[job_id]
        plan = self.plans[job.action_plan_id]
        ready = ActionPlanTransition(
            from_state=ActionPlanState.GENERATING,
            to_state=ActionPlanState.READY,
            actor_type="system",
            created_at=updated_at,
        )
        review = ActionPlanTransition(
            from_state=ActionPlanState.READY,
            to_state=ActionPlanState.PLAN_REVIEW,
            actor_type="system",
            created_at=updated_at,
        )
        steps = [ActionPlanStepRecord(**step.model_dump()) for step in output.steps]
        updated = plan.model_copy(
            update={
                "state": ActionPlanState.PLAN_REVIEW,
                "objective": output.objective,
                "rationale": output.rationale,
                "assumptions": output.assumptions,
                "source_ids": output.source_ids,
                "steps": steps,
                "total_steps": len(steps),
                "job_status": ActionPlanJobStatus.COMPLETED,
                "ai_run_ids": ai_run_ids,
                "generation_error_code": None,
                "transitions": [*plan.transitions, ready, review],
                "updated_at": updated_at,
            }
        )
        self.plans[plan.id] = updated
        self.jobs[job_id] = job.model_copy(
            update={
                "status": ActionPlanJobStatus.COMPLETED,
                "lease_until": None,
                "updated_at": updated_at,
            }
        )
        return updated

    async def mark_generation_failed(
        self,
        job_id: str,
        *,
        error_code: str,
        ai_run_ids: list[str],
        updated_at: datetime,
    ) -> None:
        job = self.jobs[job_id]
        self.jobs[job_id] = job.model_copy(
            update={
                "status": ActionPlanJobStatus.FAILED,
                "lease_until": None,
                "error_code": error_code,
                "updated_at": updated_at,
            }
        )
        plan = self.plans[job.action_plan_id]
        self.plans[plan.id] = plan.model_copy(
            update={
                "job_status": ActionPlanJobStatus.FAILED,
                "ai_run_ids": ai_run_ids,
                "generation_error_code": error_code,
                "updated_at": updated_at,
            }
        )

    async def decide(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        accept: bool,
        comment: str | None,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        plan = self.plans.get(action_plan_id)
        if plan is None or plan.manager_id != manager_id:
            raise ActionPlanNotFoundError
        if plan.state is not ActionPlanState.PLAN_REVIEW:
            raise ActionPlanInvalidStateError
        target = ActionPlanState.ACCEPTED if accept else ActionPlanState.REJECTED
        transitions = [
            *plan.transitions,
            ActionPlanTransition(
                from_state=ActionPlanState.PLAN_REVIEW,
                to_state=target,
                actor_type="manager",
                actor_id=manager_id,
                reason=comment,
                created_at=updated_at,
            ),
        ]
        final = target
        if accept:
            final = ActionPlanState.IN_PROGRESS
            transitions.append(
                ActionPlanTransition(
                    from_state=ActionPlanState.ACCEPTED,
                    to_state=final,
                    actor_type="system",
                    created_at=updated_at,
                )
            )
        updated = plan.model_copy(
            update={
                "state": final,
                "review_comment": comment,
                "transitions": transitions,
                "updated_at": updated_at,
            }
        )
        self.plans[action_plan_id] = updated
        return updated

    async def complete_step(
        self,
        action_plan_id: str,
        *,
        manager_id: str,
        step_id: str,
        updated_at: datetime,
    ) -> ActionPlanRecord:
        plan = self.plans.get(action_plan_id)
        if plan is None or plan.manager_id != manager_id:
            raise ActionPlanNotFoundError
        if plan.state is not ActionPlanState.IN_PROGRESS:
            raise ActionPlanInvalidStateError
        if not any(step.id == step_id for step in plan.steps):
            raise ActionPlanStepNotFoundError
        if any(step.id == step_id and step.completed for step in plan.steps):
            return plan
        steps = [
            step.model_copy(update={"completed": True, "completed_at": updated_at})
            if step.id == step_id
            else step
            for step in plan.steps
        ]
        completed = sum(step.completed for step in steps)
        state = plan.state
        transitions = list(plan.transitions)
        if completed == plan.total_steps:
            state = ActionPlanState.AWAITING_EVIDENCE
            transitions.append(
                ActionPlanTransition(
                    from_state=ActionPlanState.IN_PROGRESS,
                    to_state=state,
                    actor_type="system",
                    created_at=updated_at,
                )
            )
        updated = plan.model_copy(
            update={
                "state": state,
                "steps": steps,
                "completed_steps": completed,
                "transitions": transitions,
                "updated_at": updated_at,
            }
        )
        self.plans[action_plan_id] = updated
        return updated
