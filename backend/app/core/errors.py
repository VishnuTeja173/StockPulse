"""Exception handlers: clients get a stable shape and never internal error text."""
import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

log = logging.getLogger("stockpulse.errors")


class AppError(Exception):
    """A domain error that is safe to show to the user."""

    def __init__(self, message: str, status_code: int = 400, code: str = "bad_request"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class UpstreamError(AppError):
    def __init__(self, message: str = "Market data provider is unavailable. Try again shortly."):
        super().__init__(message, status_code=502, code="upstream_unavailable")


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return JSONResponse(status_code=exc.status_code,
                            content={"detail": exc.message, "code": exc.code, "request_id": _request_id(request)})

    @app.exception_handler(HTTPException)
    async def _http_error(request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, headers=getattr(exc, "headers", None),
                            content={"detail": exc.detail, "code": f"http_{exc.status_code}",
                                     "request_id": _request_id(request)})

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        errors = [{"loc": list(e.get("loc", [])), "msg": e.get("msg", "")} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "Invalid request", "errors": errors,
                                                      "code": "validation_error",
                                                      "request_id": _request_id(request)})

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side.",
                                                      "code": "internal_error",
                                                      "request_id": _request_id(request)})
