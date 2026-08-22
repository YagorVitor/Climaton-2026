"""Deterministic identity validation, password hashing, and opaque token helpers."""

import hashlib
import hmac
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.low_level import Type

_NON_DIGIT_PATTERN = re.compile(r"\D")


def digits_only(value: str) -> str:
    return _NON_DIGIT_PATTERN.sub("", value)


def normalize_cpf(value: str) -> str:
    cpf = digits_only(value)
    if len(cpf) != 11 or len(set(cpf)) == 1:
        raise ValueError("CPF is invalid")

    for length in (9, 10):
        subtotal = sum(int(cpf[index]) * (length + 1 - index) for index in range(length))
        remainder = (subtotal * 10) % 11
        expected = 0 if remainder == 10 else remainder
        if int(cpf[length]) != expected:
            raise ValueError("CPF is invalid")
    return cpf


def normalize_cep(value: str) -> str:
    cep = digits_only(value)
    if len(cep) != 8:
        raise ValueError("CEP must contain exactly 8 digits")
    return cep


def normalize_phone(value: str) -> str:
    phone = digits_only(value)
    if len(phone) in {12, 13} and phone.startswith("55"):
        phone = phone[2:]
    if len(phone) not in {10, 11} or phone[0] == "0" or phone[2] not in "23456789":
        raise ValueError("Brazilian phone number is invalid")
    return f"+55{phone}"


def normalize_email(value: str) -> str:
    return value.strip().casefold()


class PasswordManager:
    """Argon2id hasher with fixed, reviewable parameters."""

    def __init__(
        self,
        *,
        time_cost: int = 3,
        memory_cost: int = 65_536,
        parallelism: int = 4,
    ) -> None:
        self._hasher = PasswordHasher(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )
        self._dummy_hash = self._hasher.hash(secrets.token_urlsafe(24))

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except (InvalidHashError, VerificationError, VerifyMismatchError):
            return False

    def consume_dummy_verification(self, password: str) -> None:
        self.verify(self._dummy_hash, password)


class OpaqueTokenManager:
    def __init__(self, hmac_key: str) -> None:
        self._key = hmac_key.encode("utf-8")

    @staticmethod
    def generate() -> str:
        return secrets.token_urlsafe(32)

    def digest(self, token: str) -> str:
        return hmac.new(self._key, token.encode("utf-8"), hashlib.sha256).hexdigest()


def lookup_digest(value: str, hmac_key: str) -> str:
    return hmac.new(hmac_key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
