import pytest

from app.core.security import (
    OpaqueTokenManager,
    PasswordManager,
    lookup_digest,
    normalize_cep,
    normalize_cpf,
    normalize_phone,
)


def _synthetic_cpf(base: str = "246813579") -> str:
    digits = [int(value) for value in base]
    for length in (9, 10):
        subtotal = sum(digits[index] * (length + 1 - index) for index in range(length))
        remainder = (subtotal * 10) % 11
        digits.append(0 if remainder == 10 else remainder)
    return "".join(str(value) for value in digits)


def test_cpf_validation_accepts_formatted_synthetic_value() -> None:
    cpf = _synthetic_cpf()
    formatted = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"

    assert normalize_cpf(formatted) == cpf


@pytest.mark.parametrize("value", ["111.111.111-11", "123", "24681357900"])
def test_cpf_validation_rejects_invalid_values(value: str) -> None:
    with pytest.raises(ValueError, match="CPF"):
        normalize_cpf(value)


def test_contact_and_cep_normalization() -> None:
    assert normalize_phone("(61) 91234-5678") == "+5561912345678"
    assert normalize_cep("70040-900") == "70040900"


def test_passwords_use_argon2id_and_tokens_are_only_digestible() -> None:
    passwords = PasswordManager(time_cost=1, memory_cost=8_192, parallelism=1)
    password_hash = passwords.hash("synthetic-password-strong")
    tokens = OpaqueTokenManager("test-token-key-with-at-least-32-characters")

    assert password_hash.startswith("$argon2id$")
    assert passwords.verify(password_hash, "synthetic-password-strong") is True
    assert passwords.verify(password_hash, "incorrect") is False
    assert tokens.digest("opaque-token") != "opaque-token"
    assert lookup_digest(
        "synthetic-cpf", "test-cpf-key-with-at-least-32-characters"
    ) == lookup_digest("synthetic-cpf", "test-cpf-key-with-at-least-32-characters")
