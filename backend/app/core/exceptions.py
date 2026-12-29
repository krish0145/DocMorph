"""Structured application exceptions for safe user-facing errors."""

from __future__ import annotations


class DocMorphError(Exception):
    """Base error with safe user-facing code, message, and HTTP status."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "DOCMORPH_ERROR",
        status_code: int = 400,
        recovery_hint: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.recovery_hint = recovery_hint


class ValidationError(DocMorphError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "VALIDATION_ERROR",
        recovery_hint: str | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=400, recovery_hint=recovery_hint)


class PayloadTooLargeError(DocMorphError):
    def __init__(self, message: str, *, recovery_hint: str | None = None) -> None:
        super().__init__(
            message,
            code="FILE_TOO_LARGE",
            status_code=413,
            recovery_hint=recovery_hint,
        )


class NotFoundError(DocMorphError):
    def __init__(self, message: str, *, code: str = "NOT_FOUND") -> None:
        super().__init__(message, code=code, status_code=404)


class UnauthorizedAccessError(DocMorphError):
    def __init__(self, message: str = "You do not have access to this resource.") -> None:
        super().__init__(message, code="FORBIDDEN", status_code=403)


class DependencyMissingError(DocMorphError):
    def __init__(self, dependency: str, instructions: str) -> None:
        super().__init__(
            f"Required dependency '{dependency}' is not installed on this system.",
            code="DEPENDENCY_MISSING",
            status_code=503,
            recovery_hint=instructions,
        )


class InsufficientResourcesError(DocMorphError):
    def __init__(self, message: str, *, recovery_hint: str | None = None) -> None:
        super().__init__(
            message,
            code="INSUFFICIENT_RESOURCES",
            status_code=507,
            recovery_hint=recovery_hint,
        )


class RateLimitError(DocMorphError):
    def __init__(
        self,
        message: str = "Too many requests. Please wait a moment and try again.",
        *,
        retry_after_seconds: int = 60,
        recovery_hint: str | None = "Please wait before trying again.",
    ) -> None:
        super().__init__(
            message,
            code="RATE_LIMITED",
            status_code=429,
            recovery_hint=recovery_hint,
        )
        self.retry_after_seconds = max(1, int(retry_after_seconds))


class ServiceBusyError(DocMorphError):
    def __init__(
        self,
        message: str = "The server is currently busy processing other documents.",
        *,
        recovery_hint: str | None = "Please wait a moment and try again.",
    ) -> None:
        super().__init__(
            message,
            code="SERVER_BUSY",
            status_code=503,
            recovery_hint=recovery_hint,
        )
