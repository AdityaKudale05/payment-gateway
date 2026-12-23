"""Domain-level exceptions.

Routes translate these into HTTP responses in one place (see
`app/main.py` exception handlers), so services can stay HTTP-agnostic.
"""
from __future__ import annotations


class DomainError(Exception):
    """Base class for expected, handled business errors."""


class NotFoundError(DomainError):
    """A requested entity does not exist."""


class AuthError(DomainError):
    """The caller did not present valid admin credentials."""


class ConflictError(DomainError):
    """The request conflicts with current state (e.g. already refunded)."""


class ValidationError(DomainError):
    """The request is semantically invalid beyond schema validation."""


class PaymentProviderError(DomainError):
    """Stripe (or another provider) rejected or failed an operation."""
