"""MongoDB indexes backed by the climate-data ingestion access patterns."""

from pymongo import ASCENDING, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import Document


async def ensure_climate_data_indexes(database: AsyncDatabase[Document]) -> None:
    """Create only indexes required by import idempotency and scoped retrieval."""

    await database["data_imports"].create_indexes(
        [
            IndexModel(
                [("checksum_sha256", ASCENDING)],
                name="uq_data_imports_checksum_sha256",
                unique=True,
            )
        ]
    )
    await database["climate_assessments"].create_indexes(
        [
            IndexModel(
                [("data_import_id", ASCENDING), ("source_record_number", ASCENDING)],
                name="uq_climate_assessments_import_source_record",
                unique=True,
            ),
            IndexModel(
                [
                    ("data_import_id", ASCENDING),
                    ("entity_id", ASCENDING),
                    ("component_identifier", ASCENDING),
                    ("item_identifier", ASCENDING),
                ],
                name="ix_climate_assessments_import_entity_item",
            ),
        ]
    )
    await database["data_import_rejections"].create_indexes(
        [
            IndexModel(
                [("data_import_id", ASCENDING), ("source_record_number", ASCENDING)],
                name="uq_data_import_rejections_import_source_record",
                unique=True,
            )
        ]
    )


async def ensure_identity_indexes(database: AsyncDatabase[Document]) -> None:
    """Create indexes required for identity uniqueness, sessions, and auditing."""

    await database["users"].create_indexes(
        [
            IndexModel(
                [("normalized_email", ASCENDING)],
                name="uq_users_normalized_email",
                unique=True,
            ),
            IndexModel(
                [("cpf_lookup_hash", ASCENDING)],
                name="uq_users_cpf_lookup_hash",
                unique=True,
            ),
        ]
    )
    await database["sessions"].create_indexes(
        [
            IndexModel(
                [("access_token_hash", ASCENDING)],
                name="uq_sessions_access_token_hash",
                unique=True,
            ),
            IndexModel(
                [("refresh_token_hash", ASCENDING)],
                name="uq_sessions_refresh_token_hash",
                unique=True,
            ),
            IndexModel(
                [("user_id", ASCENDING), ("revoked_at", ASCENDING)],
                name="ix_sessions_user_revoked",
            ),
            IndexModel(
                [("refresh_expires_at", ASCENDING)],
                name="ttl_sessions_refresh_expiration",
                expireAfterSeconds=0,
            ),
        ]
    )
    await database["audit_events"].create_indexes(
        [
            IndexModel(
                [("user_id", ASCENDING), ("created_at", ASCENDING)],
                name="ix_audit_events_user_created",
            )
        ]
    )
    await database["auth_rate_limits"].create_indexes(
        [
            IndexModel(
                [("expires_at", ASCENDING)],
                name="ttl_auth_rate_limits_expiration",
                expireAfterSeconds=0,
            )
        ]
    )


async def ensure_problem_indexes(database: AsyncDatabase[Document]) -> None:
    """Create indexes for idempotent materialization and persisted ranking reads."""

    await database["problem_materialization_runs"].create_indexes(
        [
            IndexModel(
                [
                    ("data_import_id", ASCENDING),
                    ("entity_id", ASCENDING),
                    ("rule_version", ASCENDING),
                ],
                name="uq_problem_materialization_import_entity_rule",
                unique=True,
            )
        ]
    )
    await database["regional_geometries"].create_indexes(
        [
            IndexModel(
                [("entity_id", ASCENDING), ("mapping_version", ASCENDING)],
                name="uq_regional_geometries_entity_mapping",
                unique=True,
            ),
            IndexModel(
                [("geometry.source_id", ASCENDING), ("geometry.source_version", ASCENDING)],
                name="ix_regional_geometries_source_version",
            ),
        ]
    )
    await database["problems"].create_indexes(
        [
            IndexModel(
                [
                    ("materialization_run_id", ASCENDING),
                    ("source.climate_assessment_id", ASCENDING),
                ],
                name="uq_problems_materialization_assessment",
                unique=True,
            ),
            IndexModel(
                [
                    ("jurisdiction.entity_id", ASCENDING),
                    ("maturity_status", ASCENDING),
                ],
                name="ix_problems_jurisdiction_maturity",
            ),
        ]
    )
    await database["prioritization_runs"].create_indexes(
        [
            IndexModel(
                [
                    ("materialization_run_id", ASCENDING),
                    ("sector", ASCENDING),
                    ("run_version", ASCENDING),
                ],
                name="uq_prioritization_materialization_sector_version",
                unique=True,
            ),
            IndexModel(
                [
                    ("jurisdiction.city", ASCENDING),
                    ("jurisdiction.state", ASCENDING),
                    ("sector", ASCENDING),
                    ("created_at", ASCENDING),
                ],
                name="ix_prioritization_jurisdiction_sector_created",
            ),
        ]
    )
    await database["prioritization_results"].create_indexes(
        [
            IndexModel(
                [("prioritization_run_id", ASCENDING), ("problem_id", ASCENDING)],
                name="uq_prioritization_results_run_problem",
                unique=True,
            ),
            IndexModel(
                [("prioritization_run_id", ASCENDING), ("rank", ASCENDING)],
                name="ix_prioritization_results_run_rank",
            ),
        ]
    )
    await database["prioritization_selections"].create_indexes(
        [
            IndexModel(
                [("prioritization_run_id", ASCENDING), ("manager_id", ASCENDING)],
                name="uq_prioritization_selection_run_manager",
                unique=True,
            )
        ]
    )


async def ensure_ai_indexes(database: AsyncDatabase[Document]) -> None:
    """Create indexes for idempotent, inspectable model executions."""

    await database["ai_runs"].create_indexes(
        [
            IndexModel(
                [
                    ("purpose", ASCENDING),
                    ("resource_id", ASCENDING),
                    ("input_hash", ASCENDING),
                ],
                name="uq_ai_runs_purpose_resource_input",
                unique=True,
            ),
            IndexModel(
                [("status", ASCENDING), ("created_at", ASCENDING)],
                name="ix_ai_runs_status_created",
            ),
        ]
    )


async def ensure_questionnaire_indexes(database: AsyncDatabase[Document]) -> None:
    """Create idempotency, ownership, and workflow lookup indexes."""

    await database["questionnaires"].create_indexes(
        [
            IndexModel(
                [("manager_id", ASCENDING), ("idempotency_key_hash", ASCENDING)],
                name="uq_questionnaires_manager_idempotency",
                unique=True,
            ),
            IndexModel(
                [
                    ("manager_id", ASCENDING),
                    ("problem_id", ASCENDING),
                    ("prioritization_run_id", ASCENDING),
                    ("context_hash", ASCENDING),
                ],
                name="uq_questionnaires_manager_problem_context",
                unique=True,
            ),
            IndexModel(
                [("manager_id", ASCENDING), ("status", ASCENDING), ("created_at", ASCENDING)],
                name="ix_questionnaires_manager_status_created",
            ),
        ]
    )


async def ensure_action_plan_indexes(database: AsyncDatabase[Document]) -> None:
    """Create ownership, idempotency, and recoverable worker lookup indexes."""

    await database["action_plans"].create_indexes(
        [
            IndexModel(
                [("questionnaire_id", ASCENDING)],
                name="uq_action_plans_questionnaire",
                unique=True,
            ),
            IndexModel(
                [
                    ("manager_id", ASCENDING),
                    ("problem_id", ASCENDING),
                    ("state", ASCENDING),
                ],
                name="ix_action_plans_manager_problem_state",
            ),
        ]
    )
    await database["action_plan_jobs"].create_indexes(
        [
            IndexModel(
                [("action_plan_id", ASCENDING), ("input_hash", ASCENDING)],
                name="uq_action_plan_jobs_plan_input",
                unique=True,
            ),
            IndexModel(
                [("status", ASCENDING), ("lease_until", ASCENDING), ("created_at", ASCENDING)],
                name="ix_action_plan_jobs_claim",
            ),
        ]
    )


async def ensure_chat_indexes(database: AsyncDatabase[Document]) -> None:
    """Create one-session-per-plan and bounded message-history lookup indexes."""

    await database["chat_sessions"].create_indexes(
        [
            IndexModel(
                [("action_plan_id", ASCENDING)],
                name="uq_chat_sessions_action_plan",
                unique=True,
            ),
            IndexModel(
                [("manager_id", ASCENDING), ("status", ASCENDING), ("updated_at", ASCENDING)],
                name="ix_chat_sessions_manager_status_updated",
            ),
        ]
    )
    await database["chat_messages"].create_indexes(
        [
            IndexModel(
                [("session_id", ASCENDING), ("turn_id", ASCENDING), ("role", ASCENDING)],
                name="uq_chat_messages_session_turn_role",
                unique=True,
            ),
            IndexModel(
                [("session_id", ASCENDING), ("idempotency_key_hash", ASCENDING)],
                name="uq_chat_messages_session_idempotency",
                unique=True,
                partialFilterExpression={"idempotency_key_hash": {"$type": "string"}},
            ),
            IndexModel(
                [("session_id", ASCENDING), ("created_at", ASCENDING)],
                name="ix_chat_messages_session_created",
            ),
        ]
    )


async def ensure_resolution_indexes(database: AsyncDatabase[Document]) -> None:
    """Create one private resolution per plan and recoverable report-job indexes."""

    await database["resolutions"].create_indexes(
        [
            IndexModel(
                [("action_plan_id", ASCENDING)],
                name="uq_resolutions_action_plan",
                unique=True,
            ),
            IndexModel(
                [
                    ("manager_id", ASCENDING),
                    ("report_status", ASCENDING),
                    ("created_at", ASCENDING),
                ],
                name="ix_resolutions_manager_status_created",
            ),
        ]
    )
    await database["resolution_report_jobs"].create_indexes(
        [
            IndexModel(
                [("resolution_id", ASCENDING), ("input_hash", ASCENDING)],
                name="uq_resolution_report_jobs_resolution_input",
                unique=True,
            ),
            IndexModel(
                [("status", ASCENDING), ("lease_until", ASCENDING), ("created_at", ASCENDING)],
                name="ix_resolution_report_jobs_claim",
            ),
        ]
    )


async def ensure_benchmark_indexes(database: AsyncDatabase[Document]) -> None:
    """Create review and eligible-candidate lookup indexes for benchmark cases."""

    await database["benchmark_cases"].create_indexes(
        [
            IndexModel(
                [("resolution_id", ASCENDING)],
                name="uq_benchmark_cases_resolution",
                unique=True,
            ),
            IndexModel(
                [("status", ASCENDING), ("created_at", ASCENDING)],
                name="ix_benchmark_cases_review_queue",
            ),
            IndexModel(
                [
                    ("status", ASCENDING),
                    ("publication_authorized", ASCENDING),
                    ("contact_authorized", ASCENDING),
                    ("reviewed_at", ASCENDING),
                ],
                name="ix_benchmark_cases_ai_candidates",
            ),
        ]
    )
