"""MongoDB persistence for versioned climate-data imports."""

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from bson import Decimal128, ObjectId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.db.indexes import ensure_climate_data_indexes
from app.db.mongodb import Document
from app.modules.climate_data.errors import ImportInProgressError
from app.modules.climate_data.schemas import (
    ClimateAssessment,
    DataQualityReport,
    ImportOutcome,
    ParsedDataImport,
    RowRejection,
)

_BATCH_SIZE = 500


class ClimateDataRepository(Protocol):
    async def persist_import(
        self, parsed: ParsedDataImport, *, imported_at: datetime
    ) -> ImportOutcome: ...


def _batches(documents: list[Document]) -> Iterable[list[Document]]:
    for offset in range(0, len(documents), _BATCH_SIZE):
        yield documents[offset : offset + _BATCH_SIZE]


def _assessment_document(assessment: ClimateAssessment, *, data_import_id: ObjectId) -> Document:
    document: Document = assessment.model_dump(mode="python")
    document["data_import_id"] = data_import_id
    if isinstance(assessment.score_value, Decimal):
        document["score_value"] = Decimal128(assessment.score_value)
    if assessment.score_classification is not None:
        document["score_classification"] = assessment.score_classification.value
    return document


def _rejection_document(rejection: RowRejection, *, data_import_id: ObjectId) -> Document:
    document: Document = rejection.model_dump(mode="python")
    document["data_import_id"] = data_import_id
    return document


class MongoClimateDataRepository:
    """Persist one complete import, recoverably, and deduplicate it by checksum."""

    def __init__(self, database: AsyncDatabase[Document]) -> None:
        self._database = database

    async def persist_import(
        self, parsed: ParsedDataImport, *, imported_at: datetime
    ) -> ImportOutcome:
        await ensure_climate_data_indexes(self._database)
        existing = await self._database["data_imports"].find_one(
            {"checksum_sha256": parsed.checksum_sha256}
        )
        if existing is not None:
            return await self._resume_or_return(existing, parsed, imported_at=imported_at)

        data_import_id = ObjectId()
        try:
            await self._database["data_imports"].insert_one(
                self._new_import_document(parsed, data_import_id, imported_at=imported_at)
            )
        except DuplicateKeyError:
            raced = await self._database["data_imports"].find_one(
                {"checksum_sha256": parsed.checksum_sha256}
            )
            if raced is None:
                raise
            return await self._resume_or_return(raced, parsed, imported_at=imported_at)

        return await self._persist_records(parsed, data_import_id, imported_at=imported_at)

    async def _resume_or_return(
        self,
        existing: Document,
        parsed: ParsedDataImport,
        *,
        imported_at: datetime,
    ) -> ImportOutcome:
        status = existing.get("status")
        if status == "COMPLETED":
            return ImportOutcome(
                data_import_id=str(existing["_id"]),
                checksum_sha256=parsed.checksum_sha256,
                already_imported=True,
                quality_report=DataQualityReport.model_validate(existing["quality_report"]),
            )
        if status == "PERSISTING":
            raise ImportInProgressError("An import with this checksum is already in progress.")

        data_import_id = existing["_id"]
        if not isinstance(data_import_id, ObjectId):
            raise TypeError("The existing data import has an invalid identifier.")
        await self._delete_scoped_records(data_import_id)
        await self._database["data_imports"].update_one(
            {"_id": data_import_id},
            {
                "$set": {
                    **self._import_metadata(parsed),
                    "status": "PERSISTING",
                    "updated_at": imported_at,
                },
                "$unset": {"failure_code": "", "completed_at": ""},
            },
        )
        return await self._persist_records(parsed, data_import_id, imported_at=imported_at)

    async def _persist_records(
        self,
        parsed: ParsedDataImport,
        data_import_id: ObjectId,
        *,
        imported_at: datetime,
    ) -> ImportOutcome:
        assessments = [
            _assessment_document(assessment, data_import_id=data_import_id)
            for assessment in parsed.assessments
        ]
        rejections = [
            _rejection_document(rejection, data_import_id=data_import_id)
            for rejection in parsed.rejections
        ]
        try:
            for batch in _batches(assessments):
                await self._database["climate_assessments"].insert_many(batch, ordered=True)
            for batch in _batches(rejections):
                await self._database["data_import_rejections"].insert_many(batch, ordered=True)
            await self._database["data_imports"].update_one(
                {"_id": data_import_id, "status": "PERSISTING"},
                {
                    "$set": {
                        "status": "COMPLETED",
                        "quality_report": parsed.quality_report.model_dump(mode="json"),
                        "completed_at": imported_at,
                        "updated_at": imported_at,
                    }
                },
            )
        except Exception:
            await self._database["data_imports"].update_one(
                {"_id": data_import_id},
                {
                    "$set": {
                        "status": "FAILED",
                        "failure_code": "PERSISTENCE_ERROR",
                        "updated_at": imported_at,
                    }
                },
            )
            raise

        return ImportOutcome(
            data_import_id=str(data_import_id),
            checksum_sha256=parsed.checksum_sha256,
            already_imported=False,
            quality_report=parsed.quality_report,
        )

    async def _delete_scoped_records(self, data_import_id: ObjectId) -> None:
        await self._database["climate_assessments"].delete_many({"data_import_id": data_import_id})
        await self._database["data_import_rejections"].delete_many(
            {"data_import_id": data_import_id}
        )

    @staticmethod
    def _new_import_document(
        parsed: ParsedDataImport,
        data_import_id: ObjectId,
        *,
        imported_at: datetime,
    ) -> Document:
        return {
            "_id": data_import_id,
            **MongoClimateDataRepository._import_metadata(parsed),
            "status": "PERSISTING",
            "created_at": imported_at,
            "updated_at": imported_at,
        }

    @staticmethod
    def _import_metadata(parsed: ParsedDataImport) -> Document:
        return {
            "source_name": parsed.source_name,
            "file_name": parsed.file_name,
            "checksum_sha256": parsed.checksum_sha256,
            "size_bytes": parsed.size_bytes,
            "encoding": parsed.encoding,
            "has_utf8_bom": parsed.has_utf8_bom,
            "schema_version": parsed.schema_version,
            "assessment_versions": parsed.assessment_versions,
        }
