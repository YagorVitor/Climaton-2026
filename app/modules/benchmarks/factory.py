from pymongo.asynchronous.database import AsyncDatabase

from app.core.config import Settings
from app.db.mongodb import Document
from app.integrations.openai.benchmarks import (
    BenchmarkSimilarityModel,
    DisabledBenchmarkSimilarityModel,
    OpenAiResponsesBenchmarkSimilarityModel,
)
from app.modules.ai.prompts import (
    BENCHMARK_SIMILARITY_INSTRUCTIONS,
    BENCHMARK_SIMILARITY_PROMPT_VERSION,
    BENCHMARK_SIMILARITY_SCHEMA_VERSION,
)
from app.modules.ai.repository import MongoAiRunRepository
from app.modules.benchmarks.repository import MongoBenchmarkRepository
from app.modules.benchmarks.service import BenchmarkService
from app.modules.problems.repository import MongoProblemRepository
from app.modules.problems.service import ProblemService
from app.modules.questionnaires.repository import MongoQuestionnaireRepository
from app.modules.resolutions.repository import MongoResolutionRepository


def build_benchmark_service(
    settings: Settings,
    database: AsyncDatabase[Document],
    problem_service: ProblemService,
) -> BenchmarkService:
    api_key = settings.openai_api_key
    model: BenchmarkSimilarityModel
    if api_key is None or not api_key.get_secret_value().strip():
        model = DisabledBenchmarkSimilarityModel()
    else:
        model = OpenAiResponsesBenchmarkSimilarityModel(
            api_key=api_key.get_secret_value(),
            base_url=settings.openai_base_url,
            model=settings.openai_benchmark_similarity_model,
            reasoning_effort=settings.openai_benchmark_similarity_reasoning_effort,
            timeout_seconds=settings.openai_benchmark_similarity_timeout_seconds,
            max_attempts=settings.openai_benchmark_similarity_max_attempts,
            max_output_tokens=settings.openai_benchmark_similarity_max_output_tokens,
            instructions=BENCHMARK_SIMILARITY_INSTRUCTIONS,
            prompt_version=BENCHMARK_SIMILARITY_PROMPT_VERSION,
            schema_version=BENCHMARK_SIMILARITY_SCHEMA_VERSION,
        )
    return BenchmarkService(
        repository=MongoBenchmarkRepository(database),
        resolution_repository=MongoResolutionRepository(database),
        questionnaire_repository=MongoQuestionnaireRepository(database),
        problem_repository=MongoProblemRepository(database),
        problem_service=problem_service,
        ai_repository=MongoAiRunRepository(database),
        similarity_model=model,
        similarity_model_name=settings.openai_benchmark_similarity_model,
        candidate_limit=settings.benchmark_similarity_candidate_limit,
    )
