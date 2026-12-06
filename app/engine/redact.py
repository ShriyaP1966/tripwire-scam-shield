"""Masking for anything that echoes personal data back (phones, UPI IDs, emails)."""

from __future__ import annotations

DOT = "•"


def mask_phone(value: str, public: frozenset[str] = frozenset()) -> str:
    """Mask a phone number unless it is a known public helpline."""
    digits = "".join(ch for ch in value if ch.isdigit())
    if digits in public:
        return digits
    if len(digits) <= 5:
        return digits[:1] + DOT * (len(digits) - 1)
    return digits[:2] + DOT * (len(digits) - 4) + digits[-2:]


def mask_handle(value: str) -> str:
    """Mask a UPI id or email handle, keeping the provider."""
    if "@" not in value:
        return value[:2] + DOT * 3
    user, domain = value.split("@", 1)
    shown = user[:2] if len(user) > 3 else user[:1]
    return f"{shown}{DOT * 3}@{domain}"


def mask_any(kind: str, value: str, public: frozenset[str] = frozenset()) -> str:
    """Mask an entity value according to its kind."""
    if kind == "phone":
        return mask_phone(value, public)
    if kind in ("upi", "email"):
        return mask_handle(value)
    return value
