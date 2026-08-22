"""Typed application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings.

    Environment variables use the field names in uppercase. A local ``.env`` file is
    supported for developer convenience and is intentionally excluded from Git.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "ClimatonBrasil API"
    app_version: str = "0.1.0"
    app_env: Literal["local", "test", "staging", "production"] = "local"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    mongodb_uri: SecretStr = SecretStr("mongodb://localhost:27017")
    mongodb_database: str = Field(default="climaton", pattern=r"^[A-Za-z0-9_-]+$")
    mongodb_server_selection_timeout_ms: int = Field(default=2_000, ge=100, le=30_000)
    mongodb_connect_timeout_ms: int = Field(default=2_000, ge=100, le=30_000)

    climate_expected_items_per_entity: int | None = Field(default=45, ge=1, le=1_000)

    auth_token_hmac_key: SecretStr = SecretStr("local-development-token-key-change-before-deploy")
    cpf_lookup_hmac_key: SecretStr = SecretStr("local-development-cpf-key-change-before-deploy")
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=3_600)
    refresh_token_ttl_seconds: int = Field(default=604_800, ge=3_600, le=2_592_000)
    auth_max_failed_attempts: int = Field(default=5, ge=3, le=20)
    auth_lockout_seconds: int = Field(default=900, ge=60, le=86_400)
    auth_rate_limit_attempts: int = Field(default=10, ge=3, le=100)
    auth_rate_limit_window_seconds: int = Field(default=900, ge=60, le=86_400)

    brasil_api_base_url: str = "https://brasilapi.com.br"
    brasil_api_timeout_seconds: float = Field(default=5.0, ge=0.5, le=30.0)
    brasil_api_max_attempts: int = Field(default=3, ge=1, le=5)
    brasil_api_circuit_failure_threshold: int = Field(default=5, ge=1, le=20)
    brasil_api_circuit_recovery_seconds: int = Field(default=30, ge=5, le=300)

    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_diagnostic_model: str = "gpt-5.6-terra"
    openai_questionnaire_model: str = "gpt-5.6-terra"
    openai_action_plan_model: str = "gpt-5.6-terra"
    openai_chat_model: str = "gpt-5.6-luna"
    openai_resolution_report_model: str = "gpt-5.6-terra"
    openai_benchmark_similarity_model: str = "gpt-5.6-luna"
    openai_reasoning_effort: Literal["none", "low", "medium", "high", "xhigh", "max"] = "medium"
    openai_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    openai_max_attempts: int = Field(default=3, ge=1, le=5)
    openai_run_max_attempts: int = Field(default=2, ge=1, le=3)
    openai_circuit_failure_threshold: int = Field(default=5, ge=1, le=20)
    openai_circuit_recovery_seconds: int = Field(default=60, ge=5, le=600)
    openai_max_output_tokens: int = Field(default=4_000, ge=256, le=32_000)
    openai_action_plan_timeout_seconds: float = Field(default=25.0, ge=1.0, le=60.0)
    openai_action_plan_max_attempts: int = Field(default=1, ge=1, le=1)
    action_plan_job_lease_seconds: int = Field(default=90, ge=30, le=600)
    openai_chat_reasoning_effort: Literal["none", "low", "medium"] = "low"
    openai_chat_timeout_seconds: float = Field(default=15.0, ge=1.0, le=30.0)
    openai_chat_max_attempts: int = Field(default=1, ge=1, le=1)
    openai_chat_max_output_tokens: int = Field(default=800, ge=128, le=2_000)
    chat_max_turns: int = Field(default=30, ge=1, le=200)
    chat_history_message_limit: int = Field(default=12, ge=2, le=40)
    openai_resolution_report_reasoning_effort: Literal[
        "none", "low", "medium", "high", "xhigh", "max"
    ] = "medium"
    openai_resolution_report_timeout_seconds: float = Field(default=30.0, ge=1.0, le=60.0)
    openai_resolution_report_max_attempts: int = Field(default=1, ge=1, le=1)
    openai_resolution_report_max_output_tokens: int = Field(default=3_000, ge=512, le=8_000)
    resolution_report_job_lease_seconds: int = Field(default=90, ge=30, le=600)
    embedded_workers_enabled: bool = True
    openai_benchmark_similarity_reasoning_effort: Literal["none", "low", "medium"] = "low"
    openai_benchmark_similarity_timeout_seconds: float = Field(default=15.0, ge=1.0, le=30.0)
    openai_benchmark_similarity_max_attempts: int = Field(default=1, ge=1, le=1)
    openai_benchmark_similarity_max_output_tokens: int = Field(default=2_000, ge=256, le=4_000)
    benchmark_similarity_candidate_limit: int = Field(default=50, ge=1, le=50)

    cors_allowed_origins: list[str] = Field(default_factory=list)
    cors_allow_credentials: bool = False

    @model_validator(mode="after")
    def reject_development_secrets_outside_local_environments(self) -> "Settings":
        if self.app_env in {"staging", "production"}:
            for secret in (self.auth_token_hmac_key, self.cpf_lookup_hmac_key):
                if secret.get_secret_value().startswith(("local-development-", "replace-with-")):
                    raise ValueError("Authentication secrets must be injected outside local/test")
        return self

    @field_validator("auth_token_hmac_key", "cpf_lookup_hmac_key")
    @classmethod
    def validate_hmac_keys(cls, key: SecretStr) -> SecretStr:
        if len(key.get_secret_value()) < 32:
            raise ValueError("HMAC keys must contain at least 32 characters")
        return key

    @field_validator("brasil_api_base_url")
    @classmethod
    def validate_brasil_api_base_url(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        parsed = urlsplit(normalized)
        if (
            parsed.scheme != "https"
            or parsed.netloc != "brasilapi.com.br"
            or parsed.path
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("BrasilAPI base URL must be the official HTTPS origin")
        return normalized

    @field_validator("openai_base_url")
    @classmethod
    def validate_openai_base_url(cls, value: str) -> str:
        normalized = value.strip().rstrip("/")
        parsed = urlsplit(normalized)
        if (
            parsed.scheme != "https"
            or parsed.netloc != "api.openai.com"
            or parsed.path != "/v1"
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("OpenAI base URL must be the official HTTPS v1 API origin")
        return normalized

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        """Accept only explicit HTTP(S) origins and normalize trailing slashes."""

        normalized: list[str] = []
        for origin in origins:
            value = origin.strip().rstrip("/")
            if value == "*":
                raise ValueError("CORS wildcard is not allowed; configure an explicit allowlist")
            parsed = urlsplit(value)
            try:
                _validated_port = parsed.port
            except ValueError as exc:
                raise ValueError("CORS origin contains an invalid port") from exc
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.netloc
                or parsed.hostname is None
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("CORS origins must contain only an HTTP(S) scheme, host, and port")
            normalized.append(value)
        return list(dict.fromkeys(normalized))


@lru_cache
def get_settings() -> Settings:
    """Return one immutable-by-convention settings instance per process."""

    return Settings()
