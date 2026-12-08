"""Błędy domenowe i ich obsługa HTTP.

Format odpowiedzi błędu: {"error": {"code", "message", "issues"?}}.
"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Błąd domenowy: kod w formie <moduł>.<przyczyna>, ludzki komunikat i status HTTP."""

    def __init__(
        self, code: str, message: str, status: int = 400, issues: list[str] | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.issues = issues or []

    def to_body(self) -> dict[str, Any]:
        body: dict[str, Any] = {"error": {"code": self.code, "message": self.message}}
        if self.issues:
            body["error"]["issues"] = self.issues
        return body


class ValidationFailed(DomainError):
    def __init__(self, issues: list[str], message: str = "Dane nie przeszły walidacji.") -> None:
        super().__init__("app.validation", message, status=400, issues=issues)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain_error(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=exc.to_body())

    @app.exception_handler(RequestValidationError)
    async def _request_validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        issues = [f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors()]
        body = ValidationFailed(issues).to_body()
        return JSONResponse(status_code=400, content=body)
