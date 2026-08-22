"""Problem materialization and persisted-ranking repository."""

import asyncio
from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from bson import Decimal128, ObjectId
from pymongo import DESCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_problem_indexes
from app.db.mongodb import Document
from app.modules.auth.models import Sector
from app.modules.climate_data.schemas import ScoreClassification
from app.modules.problems.models import (
    ClimateAssessmentSource,
    DiagnosticStatus,
    JurisdictionScope,
    MaterializationReport,
    MaterializationRun,
    MaterializationSpec,
    PrioritizationResult,
    PrioritizationRun,
    PriorityBand,
    PriorityBandRules,
    ProblemDraft,
    ProblemRecord,
    ProblemSelection,
    PublicAssessmentAggregate,
    RegionalGeometry,
)


class ProblemRepository(Protocol):
    async def ensure_ready(self) -> None: ...

    async def completed_import_exists(self, data_import_id: str) -> bool: ...

    async def list_assessments(
        self, data_import_id: str, entity_id: str
    ) -> list[ClimateAssessmentSource]: ...

    async def find_materialization(
        self, spec: MaterializationSpec
    ) -> MaterializationRun | None: ...

    async def save_materialization(
        self,
        *,
        spec: MaterializationSpec,
        jurisdiction: JurisdictionScope,
        report: MaterializationReport,
        problems: list[ProblemDraft],
        created_at: datetime,
    ) -> MaterializationRun: ...

    async def get_materialization(self, run_id: str) -> MaterializationRun | None: ...

    async def list_problems_for_materialization(self, run_id: str) -> list[ProblemRecord]: ...

    async def get_regional_geometry(
        self, *, entity_id: str, mapping_version: str
    ) -> RegionalGeometry | None: ...

    async def get_latest_regional_geometry(self, *, entity_id: str) -> RegionalGeometry | None: ...

    async def list_public_assessment_aggregates(
        self, *, limit: int
    ) -> list[PublicAssessmentAggregate]: ...

    async def save_regional_geometry(
        self,
        *,
        entity_id: str,
        mapping_version: str,
        geometry: RegionalGeometry,
        created_at: datetime,
    ) -> RegionalGeometry: ...

    async def find_prioritization(
        self, materialization_run_id: str, sector: Sector, run_version: str
    ) -> PrioritizationRun | None: ...

    async def save_prioritization(
        self,
        *,
        materialization: MaterializationRun,
        sector: Sector,
        status: DiagnosticStatus,
        rubric_version: str | None,
        weights_version: str,
        band_rules: PriorityBandRules | None,
        run_version: str,
        input_hash: str,
        results: list[PrioritizationResult],
        created_at: datetime,
    ) -> PrioritizationRun: ...

    async def find_current_prioritization(
        self, *, city: str, state: str, sector: Sector
    ) -> PrioritizationRun | None: ...

    async def list_ready_prioritizations(self, *, limit: int) -> list[PrioritizationRun]: ...

    async def list_ranked_results(
        self, run_id: str, *, after_rank: int, limit: int
    ) -> list[PrioritizationResult]: ...

    async def get_result(self, run_id: str, problem_id: str) -> PrioritizationResult | None: ...

    async def get_problem(self, problem_id: str) -> ProblemRecord | None: ...

    async def list_problems_by_ids(self, problem_ids: list[str]) -> list[ProblemRecord]: ...

    async def save_selection(
        self,
        *,
        run: PrioritizationRun,
        manager_id: str,
        problem_id: str,
        selection_reason: str | None,
        selected_at: datetime,
    ) -> ProblemSelection: ...

    async def get_selection(self, *, run_id: str, manager_id: str) -> ProblemSelection | None: ...

    async def add_selection_audit(
        self,
        *,
        run_id: str,
        problem_id: str,
        manager_id: str,
        selected_from_top_three: bool,
        request_id: str,
        created_at: datetime,
    ) -> None: ...


def _object_id(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


def _decimal(value: object) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, Decimal128):
        return value.to_decimal()
    return Decimal(str(value))


def _assessment(document: Document) -> ClimateAssessmentSource:
    return ClimateAssessmentSource(
        id=str(document["_id"]),
        data_import_id=str(document["data_import_id"]),
        assessment_item_id=document.get("assessment_item_id"),
        source_record_number=document["source_record_number"],
        assessment_version=document["assessment_version"],
        entity_id=document.get("entity_id"),
        entity_name=document["entity_name"],
        entity_type=document["entity_type"],
        axis_name=document["axis_name"],
        component_identifier=document["component_identifier"],
        item_identifier=document["item_identifier"],
        score_classification=(
            ScoreClassification(document["score_classification"])
            if document.get("score_classification") is not None
            else None
        ),
        score_value=_decimal(document.get("score_value")),
        assessment_comment=document.get("assessment_comment"),
        confidentiality_status=document["confidentiality_status"],
        is_consolidated=document["is_consolidated"],
    )


def _problem(document: Document) -> ProblemRecord:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    for field in ("materialization_run_id", "data_import_id"):
        values[field] = str(values[field])
    values["source_score_value"] = _decimal(values.get("source_score_value"))
    values["source"]["data_import_id"] = str(values["source"]["data_import_id"])
    values["source"]["climate_assessment_id"] = str(values["source"]["climate_assessment_id"])
    return ProblemRecord.model_validate(values)


def _materialization(document: Document, *, already: bool = False) -> MaterializationRun:
    return MaterializationRun(
        id=str(document["_id"]),
        spec=MaterializationSpec.model_validate(document["spec"]),
        jurisdiction=JurisdictionScope.model_validate(document["jurisdiction"]),
        report=MaterializationReport.model_validate(document["report"]),
        created_at=document["created_at"],
        already_materialized=already,
    )


def _result(document: Document) -> PrioritizationResult:
    values = dict(document)
    values["id"] = str(values.pop("_id"))
    values["prioritization_run_id"] = str(values["prioritization_run_id"])
    values["problem_id"] = str(values["problem_id"])
    for field in ("weighted_score", "priority_score", "coverage", "confidence"):
        values[field] = _decimal(values.get(field))
    if values.get("priority_band") is not None:
        values["priority_band"] = PriorityBand(values["priority_band"])
    return PrioritizationResult.model_validate(values)


def _run(document: Document) -> PrioritizationRun:
    return PrioritizationRun(
        id=str(document["_id"]),
        materialization_run_id=str(document["materialization_run_id"]),
        jurisdiction=JurisdictionScope.model_validate(document["jurisdiction"]),
        sector=Sector(document["sector"]),
        status=DiagnosticStatus(document["status"]),
        rubric_version=document.get("rubric_version"),
        weights_version=document["weights_version"],
        band_rules=(
            PriorityBandRules.model_validate(document["band_rules"])
            if document.get("band_rules") is not None
            else None
        ),
        run_version=document["run_version"],
        input_hash=document["input_hash"],
        candidate_count=document["candidate_count"],
        ranked_count=document["ranked_count"],
        top_problem_ids=[str(value) for value in document["top_problem_ids"]],
        recommended_problem_id=(
            str(document["recommended_problem_id"])
            if document.get("recommended_problem_id") is not None
            else None
        ),
        created_at=document["created_at"],
    )


class MongoProblemRepository:
    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database
        self._indexes_ready = False
        self._indexes_lock = asyncio.Lock()

    async def ensure_ready(self) -> None:
        if self._indexes_ready:
            return
        async with self._indexes_lock:
            await ensure_problem_indexes(self._database)
            self._indexes_ready = True

    async def completed_import_exists(self, data_import_id: str) -> bool:
        identifier = _object_id(data_import_id)
        if identifier is None:
            return False
        return (
            await self._database["data_imports"].find_one(
                {"_id": identifier, "status": "COMPLETED"}, {"_id": 1}
            )
            is not None
        )

    async def list_assessments(
        self, data_import_id: str, entity_id: str
    ) -> list[ClimateAssessmentSource]:
        identifier = _object_id(data_import_id)
        if identifier is None:
            return []
        cursor = (
            self._database["climate_assessments"]
            .find({"data_import_id": identifier, "entity_id": entity_id})
            .sort("source_record_number", 1)
        )
        return [_assessment(document) async for document in cursor]

    async def find_materialization(self, spec: MaterializationSpec) -> MaterializationRun | None:
        identifier = _object_id(spec.data_import_id)
        if identifier is None:
            return None
        document = await self._database["problem_materialization_runs"].find_one(
            {
                "data_import_id": identifier,
                "entity_id": spec.entity_id,
                "rule_version": spec.rule_version,
                "persistence_status": "COMPLETED",
            }
        )
        return _materialization(document, already=True) if document is not None else None

    async def save_materialization(
        self,
        *,
        spec: MaterializationSpec,
        jurisdiction: JurisdictionScope,
        report: MaterializationReport,
        problems: list[ProblemDraft],
        created_at: datetime,
    ) -> MaterializationRun:
        import_id = _object_id(spec.data_import_id)
        if import_id is None:
            raise ValueError("Invalid data import identifier")
        key: Document = {
            "data_import_id": import_id,
            "entity_id": spec.entity_id,
            "rule_version": spec.rule_version,
        }
        run_id = ObjectId()
        run_document: Document = {
            "_id": run_id,
            **key,
            "spec": spec.model_dump(mode="json"),
            "jurisdiction": jurisdiction.model_dump(mode="python"),
            "report": report.model_dump(mode="python"),
            "status": "COMPLETED",
            "persistence_status": "PERSISTING",
            "created_at": created_at,
        }
        try:
            await self._database["problem_materialization_runs"].insert_one(run_document)
        except DuplicateKeyError:
            existing_document = await self._database["problem_materialization_runs"].find_one(key)
            if existing_document is None:
                raise
            if existing_document.get("persistence_status") == "COMPLETED":
                return _materialization(existing_document, already=True)
            if existing_document.get("persistence_status") == "PERSISTING":
                raise RuntimeError("Materialization is already in progress") from None
            run_id = existing_document["_id"]
            run_document["_id"] = run_id
            await self._database["problems"].delete_many({"materialization_run_id": run_id})
            await self._database["problem_materialization_runs"].update_one(
                {"_id": run_id},
                {
                    "$set": {
                        key_name: value
                        for key_name, value in run_document.items()
                        if key_name != "_id"
                    }
                },
            )

        documents: list[Document] = []
        for draft in problems:
            assessment_id = _object_id(draft.source.climate_assessment_id)
            if assessment_id is None:
                raise ValueError("Invalid climate assessment identifier")
            document: Document = {
                "_id": ObjectId(),
                "materialization_run_id": run_id,
                "data_import_id": import_id,
                **draft.model_dump(mode="python"),
                "maturity_status": draft.maturity_status.value,
                "source_score_value": (
                    Decimal128(draft.source_score_value)
                    if draft.source_score_value is not None
                    else None
                ),
                "source": {
                    **draft.source.model_dump(mode="python"),
                    "data_import_id": import_id,
                    "climate_assessment_id": assessment_id,
                },
                "sector": None,
                "sector_context_status": "UNAVAILABLE_IN_SOURCE",
                "created_at": created_at,
            }
            documents.append(document)
        try:
            if documents:
                await self._database["problems"].insert_many(documents, ordered=True)
            await self._database["problem_materialization_runs"].update_one(
                {"_id": run_id}, {"$set": {"persistence_status": "COMPLETED"}}
            )
            run_document["persistence_status"] = "COMPLETED"
        except Exception:
            await self._database["problem_materialization_runs"].update_one(
                {"_id": run_id}, {"$set": {"persistence_status": "FAILED"}}
            )
            raise
        return _materialization(run_document)

    async def get_materialization(self, run_id: str) -> MaterializationRun | None:
        identifier = _object_id(run_id)
        if identifier is None:
            return None
        document = await self._database["problem_materialization_runs"].find_one(
            {
                "_id": identifier,
                "status": "COMPLETED",
                "persistence_status": "COMPLETED",
            }
        )
        return _materialization(document) if document is not None else None

    async def list_problems_for_materialization(self, run_id: str) -> list[ProblemRecord]:
        identifier = _object_id(run_id)
        if identifier is None:
            return []
        cursor = (
            self._database["problems"].find({"materialization_run_id": identifier}).sort("_id", 1)
        )
        return [_problem(document) async for document in cursor]

    async def get_regional_geometry(
        self, *, entity_id: str, mapping_version: str
    ) -> RegionalGeometry | None:
        document = await self._database["regional_geometries"].find_one(
            {"entity_id": entity_id, "mapping_version": mapping_version}
        )
        return (
            RegionalGeometry.model_validate(document["geometry"]) if document is not None else None
        )

    async def get_latest_regional_geometry(self, *, entity_id: str) -> RegionalGeometry | None:
        document = await self._database["regional_geometries"].find_one(
            {"entity_id": entity_id},
            sort=[("created_at", DESCENDING)],
        )
        return (
            RegionalGeometry.model_validate(document["geometry"]) if document is not None else None
        )

    async def list_public_assessment_aggregates(
        self, *, limit: int
    ) -> list[PublicAssessmentAggregate]:
        latest_import = await self._database["data_imports"].find_one(
            {"status": "COMPLETED"},
            {"_id": 1},
            sort=[("completed_at", DESCENDING), ("_id", DESCENDING)],
        )
        if latest_import is None:
            return []
        import_id = latest_import["_id"]
        metadata: dict[str, tuple[str, str, str]] = {}
        item_counts: Counter[str] = Counter()
        evaluated_counts: Counter[str] = Counter()
        maturity_counts: defaultdict[str, Counter[ScoreClassification]] = defaultdict(Counter)
        cursor = self._database["climate_assessments"].find(
            {
                "data_import_id": import_id,
                "confidentiality_status": "P",
                "is_consolidated": False,
                "entity_id": {"$nin": [None, ""]},
            },
            {
                "entity_id": 1,
                "entity_name": 1,
                "entity_type": 1,
                "assessment_version": 1,
                "score_classification": 1,
            },
        )
        async for document in cursor:
            entity_id = str(document["entity_id"])
            metadata.setdefault(
                entity_id,
                (
                    str(document["entity_name"]),
                    str(document["entity_type"]),
                    str(document["assessment_version"]),
                ),
            )
            item_counts[entity_id] += 1
            raw_classification = document.get("score_classification")
            if raw_classification is not None:
                classification = ScoreClassification(str(raw_classification))
                maturity_counts[entity_id][classification] += 1
                if classification not in {
                    ScoreClassification.NAO_AVALIADO,
                    ScoreClassification.NAO_SE_APLICA,
                }:
                    evaluated_counts[entity_id] += 1
        aggregates = [
            PublicAssessmentAggregate(
                data_import_id=str(import_id),
                entity_id=entity_id,
                entity_name=values[0],
                entity_type=values[1],
                assessment_version=values[2],
                item_count=item_counts[entity_id],
                evaluated_count=evaluated_counts[entity_id],
                maturity_counts=dict(maturity_counts[entity_id]),
            )
            for entity_id, values in metadata.items()
        ]
        aggregates.sort(key=lambda item: (item.entity_type, item.entity_name, item.entity_id))
        return aggregates[:limit]

    async def save_regional_geometry(
        self,
        *,
        entity_id: str,
        mapping_version: str,
        geometry: RegionalGeometry,
        created_at: datetime,
    ) -> RegionalGeometry:
        key: Document = {"entity_id": entity_id, "mapping_version": mapping_version}
        try:
            await self._database["regional_geometries"].insert_one(
                {
                    "_id": ObjectId(),
                    **key,
                    "geometry": geometry.model_dump(mode="python"),
                    "created_at": created_at,
                }
            )
        except DuplicateKeyError:
            existing = await self._database["regional_geometries"].find_one(key)
            if existing is None:
                raise
            persisted = RegionalGeometry.model_validate(existing["geometry"])
            if persisted != geometry:
                raise ValueError(
                    "Regional geometry mapping version already exists with different data"
                ) from None
            return persisted
        return geometry

    async def find_prioritization(
        self, materialization_run_id: str, sector: Sector, run_version: str
    ) -> PrioritizationRun | None:
        identifier = _object_id(materialization_run_id)
        if identifier is None:
            return None
        document = await self._database["prioritization_runs"].find_one(
            {
                "materialization_run_id": identifier,
                "sector": sector.value,
                "run_version": run_version,
                "persistence_status": "COMPLETED",
            }
        )
        return _run(document) if document is not None else None

    async def save_prioritization(
        self,
        *,
        materialization: MaterializationRun,
        sector: Sector,
        status: DiagnosticStatus,
        rubric_version: str | None,
        weights_version: str,
        band_rules: PriorityBandRules | None,
        run_version: str,
        input_hash: str,
        results: list[PrioritizationResult],
        created_at: datetime,
    ) -> PrioritizationRun:
        materialization_id = _object_id(materialization.id)
        if materialization_id is None:
            raise ValueError("Invalid materialization identifier")
        key: Document = {
            "materialization_run_id": materialization_id,
            "sector": sector.value,
            "run_version": run_version,
        }
        run_id = ObjectId()
        ordered = sorted(
            (result for result in results if result.rank is not None),
            key=lambda result: result.rank or 0,
        )
        top_ids = [result.problem_id for result in ordered[:3]]
        run_document: Document = {
            "_id": run_id,
            **key,
            "jurisdiction": materialization.jurisdiction.model_dump(mode="python"),
            "status": status.value,
            "persistence_status": "PERSISTING",
            "rubric_version": rubric_version,
            "weights_version": weights_version,
            "band_rules": band_rules.model_dump(mode="json") if band_rules else None,
            "input_hash": input_hash,
            "candidate_count": len(results),
            "ranked_count": len(ordered),
            "top_problem_ids": [ObjectId(value) for value in top_ids],
            "recommended_problem_id": ObjectId(top_ids[0]) if top_ids else None,
            "created_at": created_at,
        }
        try:
            await self._database["prioritization_runs"].insert_one(run_document)
        except DuplicateKeyError:
            existing_document = await self._database["prioritization_runs"].find_one(key)
            if existing_document is None:
                raise
            if existing_document.get("persistence_status") == "COMPLETED":
                return _run(existing_document)
            if existing_document.get("persistence_status") == "PERSISTING":
                raise RuntimeError("Prioritization is already in progress") from None
            run_id = existing_document["_id"]
            run_document["_id"] = run_id
            await self._database["prioritization_results"].delete_many(
                {"prioritization_run_id": run_id}
            )
            await self._database["prioritization_runs"].update_one(
                {"_id": run_id},
                {
                    "$set": {
                        key_name: value
                        for key_name, value in run_document.items()
                        if key_name != "_id"
                    }
                },
            )

        result_documents: list[Document] = []
        for result in results:
            problem_id = _object_id(result.problem_id)
            if problem_id is None:
                raise ValueError("Invalid problem identifier")
            result_documents.append(
                {
                    "_id": ObjectId(),
                    "prioritization_run_id": run_id,
                    "problem_id": problem_id,
                    "criteria": result.model_dump(mode="json")["criteria"],
                    "weighted_score": (
                        Decimal128(result.weighted_score)
                        if result.weighted_score is not None
                        else None
                    ),
                    "priority_score": (
                        Decimal128(result.priority_score)
                        if result.priority_score is not None
                        else None
                    ),
                    "priority_band": (result.priority_band.value if result.priority_band else None),
                    "rank": result.rank,
                    "coverage": Decimal128(result.coverage),
                    "confidence": (
                        Decimal128(result.confidence) if result.confidence is not None else None
                    ),
                }
            )
        try:
            if result_documents:
                await self._database["prioritization_results"].insert_many(
                    result_documents, ordered=True
                )
            await self._database["prioritization_runs"].update_one(
                {"_id": run_id}, {"$set": {"persistence_status": "COMPLETED"}}
            )
            run_document["persistence_status"] = "COMPLETED"
        except Exception:
            await self._database["prioritization_runs"].update_one(
                {"_id": run_id}, {"$set": {"persistence_status": "FAILED"}}
            )
            raise
        return _run(run_document)

    async def find_current_prioritization(
        self, *, city: str, state: str, sector: Sector
    ) -> PrioritizationRun | None:
        document = await self._database["prioritization_runs"].find_one(
            {
                "jurisdiction.city": city,
                "jurisdiction.state": state,
                "sector": sector.value,
                "persistence_status": "COMPLETED",
            },
            sort=[("created_at", DESCENDING)],
        )
        return _run(document) if document is not None else None

    async def list_ready_prioritizations(self, *, limit: int) -> list[PrioritizationRun]:
        cursor = (
            self._database["prioritization_runs"]
            .find(
                {
                    "status": DiagnosticStatus.READY.value,
                    "persistence_status": "COMPLETED",
                    "ranked_count": {"$gt": 0},
                }
            )
            .sort("created_at", DESCENDING)
            .limit(limit)
        )
        return [_run(document) async for document in cursor]

    async def list_ranked_results(
        self, run_id: str, *, after_rank: int, limit: int
    ) -> list[PrioritizationResult]:
        identifier = _object_id(run_id)
        if identifier is None:
            return []
        cursor = (
            self._database["prioritization_results"]
            .find(
                {
                    "prioritization_run_id": identifier,
                    "rank": {"$gt": after_rank},
                }
            )
            .sort("rank", 1)
            .limit(limit)
        )
        return [_result(document) async for document in cursor]

    async def get_result(self, run_id: str, problem_id: str) -> PrioritizationResult | None:
        run_identifier = _object_id(run_id)
        problem_identifier = _object_id(problem_id)
        if run_identifier is None or problem_identifier is None:
            return None
        document = await self._database["prioritization_results"].find_one(
            {
                "prioritization_run_id": run_identifier,
                "problem_id": problem_identifier,
            }
        )
        return _result(document) if document is not None else None

    async def get_problem(self, problem_id: str) -> ProblemRecord | None:
        identifier = _object_id(problem_id)
        if identifier is None:
            return None
        document = await self._database["problems"].find_one({"_id": identifier})
        return _problem(document) if document is not None else None

    async def list_problems_by_ids(self, problem_ids: list[str]) -> list[ProblemRecord]:
        identifiers = [identifier for value in problem_ids if (identifier := _object_id(value))]
        if not identifiers:
            return []
        cursor = self._database["problems"].find({"_id": {"$in": identifiers}})
        return [_problem(document) async for document in cursor]

    async def save_selection(
        self,
        *,
        run: PrioritizationRun,
        manager_id: str,
        problem_id: str,
        selection_reason: str | None,
        selected_at: datetime,
    ) -> ProblemSelection:
        run_id = _object_id(run.id)
        manager_object_id = _object_id(manager_id)
        problem_object_id = _object_id(problem_id)
        if run_id is None or manager_object_id is None or problem_object_id is None:
            raise ValueError("Invalid selection identifier")
        selected_from_top = problem_id in run.top_problem_ids
        document = await self._database["prioritization_selections"].find_one_and_update(
            {"prioritization_run_id": run_id, "manager_id": manager_object_id},
            {
                "$set": {
                    "problem_id": problem_object_id,
                    "selected_from_top_three": selected_from_top,
                    "selection_reason": selection_reason,
                    "selected_at": selected_at,
                },
                "$setOnInsert": {"_id": ObjectId()},
            },
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        if document is None:
            raise RuntimeError("Selection was not persisted")
        return ProblemSelection(
            id=str(document["_id"]),
            prioritization_run_id=str(document["prioritization_run_id"]),
            problem_id=str(document["problem_id"]),
            manager_id=str(document["manager_id"]),
            selected_from_top_three=document["selected_from_top_three"],
            selection_reason=document.get("selection_reason"),
            selected_at=document["selected_at"],
        )

    async def get_selection(self, *, run_id: str, manager_id: str) -> ProblemSelection | None:
        run_identifier = _object_id(run_id)
        manager_identifier = _object_id(manager_id)
        if run_identifier is None or manager_identifier is None:
            return None
        document = await self._database["prioritization_selections"].find_one(
            {
                "prioritization_run_id": run_identifier,
                "manager_id": manager_identifier,
            }
        )
        if document is None:
            return None
        return ProblemSelection(
            id=str(document["_id"]),
            prioritization_run_id=str(document["prioritization_run_id"]),
            problem_id=str(document["problem_id"]),
            manager_id=str(document["manager_id"]),
            selected_from_top_three=document["selected_from_top_three"],
            selection_reason=document.get("selection_reason"),
            selected_at=document["selected_at"],
        )

    async def add_selection_audit(
        self,
        *,
        run_id: str,
        problem_id: str,
        manager_id: str,
        selected_from_top_three: bool,
        request_id: str,
        created_at: datetime,
    ) -> None:
        run_object_id = _object_id(run_id)
        problem_object_id = _object_id(problem_id)
        manager_object_id = _object_id(manager_id)
        await self._database["audit_events"].insert_one(
            {
                "action": "PRIORITIZATION_PROBLEM_SELECTED",
                "outcome": "SUCCESS",
                "prioritization_run_id": run_object_id,
                "problem_id": problem_object_id,
                "user_id": manager_object_id,
                "selected_from_top_three": selected_from_top_three,
                "request_id": request_id,
                "created_at": created_at,
            }
        )
