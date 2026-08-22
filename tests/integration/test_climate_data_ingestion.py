import csv
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import Document
from app.modules.climate_data.parser import EXPECTED_COLUMNS, ClimateCsvParser
from app.modules.climate_data.repository import MongoClimateDataRepository
from app.modules.climate_data.service import ClimateDataIngestionService


class InMemoryCollection:
    def __init__(self) -> None:
        self.documents: list[Document] = []
        self.indexes: list[Any] = []

    async def create_indexes(self, indexes: list[Any]) -> list[str]:
        self.indexes.extend(indexes)
        return [str(index.document) for index in indexes]

    async def find_one(self, query: Document) -> Document | None:
        return next(
            (
                document
                for document in self.documents
                if all(document.get(key) == value for key, value in query.items())
            ),
            None,
        )

    async def insert_one(self, document: Document) -> None:
        self.documents.append(document.copy())

    async def insert_many(self, documents: list[Document], *, ordered: bool) -> None:
        assert ordered is True
        self.documents.extend(document.copy() for document in documents)

    async def update_one(self, query: Document, update: Document) -> None:
        document = await self.find_one(query)
        if document is None:
            return
        document.update(update.get("$set", {}))
        for key in update.get("$unset", {}):
            document.pop(key, None)

    async def delete_many(self, query: Document) -> None:
        self.documents = [
            document
            for document in self.documents
            if not all(document.get(key) == value for key, value in query.items())
        ]


class InMemoryDatabase:
    def __init__(self) -> None:
        self.collections: defaultdict[str, InMemoryCollection] = defaultdict(InMemoryCollection)

    def __getitem__(self, name: str) -> InMemoryCollection:
        return self.collections[name]


def _write_csv(path: Path) -> None:
    row = dict.fromkeys(EXPECTED_COLUMNS, "")
    row.update(
        {
            "assessment_item_id": "assessment-1",
            "axis_name": "Governança",
            "assessment_completion_dt": "2025-04-01T12:30:00Z",
            "assessment_version": "Versão 2025",
            "entity_type": "Município",
            "entity_name": "Cidade Exemplo",
            "entity_id": "entity-1",
            "component_identifier": "COMP-1",
            "item_identifier": "ITEM-1",
            "score_text": "Sem progresso",
            "assessment_comment": "Sem evidência de progresso.",
            "confidentiality_status": "P",
        }
    )
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=EXPECTED_COLUMNS)
        writer.writeheader()
        writer.writerow(row)


async def test_ingestion_persists_versioned_records_and_is_idempotent(tmp_path: Path) -> None:
    path = tmp_path / "sample.csv"
    _write_csv(path)
    memory_database = InMemoryDatabase()
    database = cast(AsyncDatabase[Document], memory_database)
    fixed_time = datetime(2026, 8, 22, 12, tzinfo=UTC)
    service = ClimateDataIngestionService(
        parser=ClimateCsvParser(expected_items_per_entity=1),
        repository=MongoClimateDataRepository(database),
        clock=cast(Callable[[], datetime], lambda: fixed_time),
    )

    first = await service.ingest(path, source_name="fixture sintética")
    second = await service.ingest(path, source_name="fixture sintética")

    assert first.already_imported is False
    assert second.already_imported is True
    assert second.data_import_id == first.data_import_id
    assert len(memory_database["data_imports"].documents) == 1
    assert memory_database["data_imports"].documents[0]["status"] == "COMPLETED"
    assert len(memory_database["climate_assessments"].documents) == 1
    assessment = memory_database["climate_assessments"].documents[0]
    assert str(assessment["data_import_id"]) == first.data_import_id
    assert str(assessment["score_value"]) == "0"
    assert len(memory_database["data_imports"].indexes) == 2
