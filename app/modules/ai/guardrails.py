"""Small deterministic privacy guardrails shared by structured model workflows."""

import re

_EMAIL_PATTERN = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_CPF_PATTERN = re.compile(r"(?<!\d)(?:\d{3}[.\s-]?){3}\d{2}(?!\d)")
_PHONE_PATTERN = re.compile(r"(?<!\d)(?:\+?55\s*)?\(?\d{2}\)?\s*9?\d{4}[-\s]?\d{4}(?!\d)")
_URL_PATTERN = re.compile(r"https?://", re.IGNORECASE)
_HIGH_RISK_INSTRUCTION_PATTERNS = (
    re.compile(
        r"\b(ignore|ignorem|desconsidere)\b.{0,40}\b(instruções|instructions|regras)\b", re.I
    ),
    re.compile(
        r"\b(system prompt|prompt do sistema|developer message|mensagem do sistema)\b", re.I
    ),
    re.compile(r"\b(api[_ -]?key|chave da api|senha|password|access token|refresh token)\b", re.I),
)


def contains_obvious_pii(value: str) -> bool:
    return bool(
        _EMAIL_PATTERN.search(value) or _CPF_PATTERN.search(value) or _PHONE_PATTERN.search(value)
    )


def contains_url(value: str) -> bool:
    return bool(_URL_PATTERN.search(value))


def contains_high_risk_instruction(value: str) -> bool:
    return any(pattern.search(value) for pattern in _HIGH_RISK_INSTRUCTION_PATTERNS)
