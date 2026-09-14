import pytest
from pydantic import ValidationError

from app.modules.benchmarks.schemas import BenchmarkSubmissionRequest


def test_blank_contact_is_rejected_before_service_normalization() -> None:
    with pytest.raises(ValidationError):
        BenchmarkSubmissionRequest(
            publication_authorized=True,
            contact_authorized=True,
            institutional_contact_label="   ",
            institutional_contact_email="contact@municipio.example.gov.br",
        )


def test_contact_label_is_normalized_before_persistence() -> None:
    request = BenchmarkSubmissionRequest(
        publication_authorized=True,
        contact_authorized=True,
        institutional_contact_label="  Secretaria de Meio Ambiente  ",
        institutional_contact_email="contact@municipio.example.gov.br",
    )
    assert request.institutional_contact_label == "Secretaria de Meio Ambiente"
