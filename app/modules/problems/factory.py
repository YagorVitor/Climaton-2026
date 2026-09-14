"""Composition root for problem diagnostics."""

from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongodb import Document
from app.modules.problems.repository import MongoProblemRepository
from app.modules.problems.service import ProblemService


def build_problem_service(database: AsyncDatabase[Document]) -> ProblemService:
    return ProblemService(
        repository=MongoProblemRepository(database), automatic_initial_diagnostic=True
    )
