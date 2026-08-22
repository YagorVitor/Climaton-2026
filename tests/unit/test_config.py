import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_have_safe_local_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.debug is False
    assert settings.cors_allowed_origins == []
    assert settings.cors_allow_credentials is False
    assert settings.mongodb_uri.get_secret_value() == "mongodb://localhost:27017"
    assert settings.openai_api_key is None
    assert settings.openai_diagnostic_model == "gpt-5.6-terra"
    assert settings.openai_questionnaire_model == "gpt-5.6-terra"
    assert settings.openai_action_plan_model == "gpt-5.6-terra"
    assert settings.openai_chat_model == "gpt-5.6-luna"
    assert settings.openai_resolution_report_model == "gpt-5.6-terra"
    assert settings.action_plan_job_lease_seconds == 90
    assert settings.openai_action_plan_timeout_seconds == 25
    assert settings.openai_action_plan_max_attempts == 1
    assert settings.openai_chat_reasoning_effort == "low"
    assert settings.openai_chat_timeout_seconds == 15
    assert settings.openai_chat_max_attempts == 1
    assert settings.openai_chat_max_output_tokens == 800
    assert settings.chat_max_turns == 30
    assert settings.chat_history_message_limit == 12
    assert settings.openai_resolution_report_reasoning_effort == "medium"
    assert settings.openai_resolution_report_timeout_seconds == 30
    assert settings.openai_resolution_report_max_attempts == 1
    assert settings.openai_resolution_report_max_output_tokens == 3_000
    assert settings.resolution_report_job_lease_seconds == 90
    assert settings.embedded_workers_enabled is True
    assert "mongodb://" not in repr(settings)


def test_settings_load_json_cors_origins_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "CORS_ALLOWED_ORIGINS",
        '["http://localhost:3000/", "https://gestor.example.gov.br"]',
    )

    settings = Settings(_env_file=None)

    assert settings.cors_allowed_origins == [
        "http://localhost:3000",
        "https://gestor.example.gov.br",
    ]


def test_settings_reject_wildcard_cors() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(_env_file=None, cors_allowed_origins=["*"])


def test_settings_reject_non_http_cors_origin() -> None:
    with pytest.raises(ValidationError, match="HTTP"):
        Settings(_env_file=None, cors_allowed_origins=["file:///tmp/client"])


def test_settings_reject_cors_origin_with_path() -> None:
    with pytest.raises(ValidationError, match="host, and port"):
        Settings(_env_file=None, cors_allowed_origins=["https://example.gov.br/application"])


def test_settings_reject_cors_origin_with_invalid_port() -> None:
    with pytest.raises(ValidationError, match="invalid port"):
        Settings(_env_file=None, cors_allowed_origins=["https://example.gov.br:not-a-port"])


def test_settings_reject_development_authentication_secrets_in_production() -> None:
    with pytest.raises(ValidationError, match="Authentication secrets"):
        Settings(_env_file=None, app_env="production")


def test_settings_reject_short_authentication_secrets() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(_env_file=None, auth_token_hmac_key="short")


def test_settings_reject_non_official_openai_origin() -> None:
    with pytest.raises(ValidationError, match="official HTTPS"):
        Settings(_env_file=None, openai_base_url="https://proxy.example.com/v1")
