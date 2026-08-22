from datetime import UTC, datetime

from bson import ObjectId

from app.modules.action_plans.repository import _plan_record


def test_plan_document_converts_resolution_object_id() -> None:
    now = datetime.now(UTC)
    resolution_id = ObjectId()
    record = _plan_record(
        {
            "_id": ObjectId(),
            "questionnaire_id": ObjectId(),
            "problem_id": ObjectId(),
            "manager_id": ObjectId(),
            "state": "COMPLETED_REPORTED",
            "model": "synthetic-model",
            "prompt_version": "synthetic-prompt-v1",
            "schema_version": "synthetic-schema-v1",
            "disclaimer_version": "synthetic-disclaimer-v1",
            "disclaimer": "Synthetic consultative disclaimer.",
            "resolution_id": resolution_id,
            "transitions": [
                {
                    "from_state": None,
                    "to_state": "DRAFT",
                    "actor_type": "system",
                    "created_at": now,
                },
                {
                    "from_state": "DRAFT",
                    "to_state": "QUESTIONNAIRE_PENDING",
                    "actor_type": "system",
                    "created_at": now,
                },
            ],
            "created_at": now,
            "updated_at": now,
        }
    )

    assert record.resolution_id == str(resolution_id)
