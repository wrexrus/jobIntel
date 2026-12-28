"""Shared public error contract. Never return database or exception text."""

import logging
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

logger = logging.getLogger(__name__)


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class APIError(HTTPException):
    """Only use with explicitly public messages."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(status_code=status, detail=message)
        self.code = code


def error_response(status: int, code: str, message: str) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message))
    return JSONResponse(body.model_dump(), status_code=status, headers={"Cache-Control": "no-store"})


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        if isinstance(exc, APIError):
            response = error_response(exc.status_code, exc.code, exc.detail)
        else:
            status = HTTPStatus(exc.status_code)
            response = error_response(status.value, status.name, status.phrase)
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({str(e["loc"][1]) for e in exc.errors()
                         if len(e["loc"]) > 1 and e["loc"][0] == "query"})
        message = "Invalid query parameters: " + ", ".join(fields) if fields else "Invalid request"
        return error_response(422, "VALIDATION_ERROR", message)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error("Unexpected API failure (%s)", type(exc).__name__)
        # Starlette handles unhandled exceptions outside the CORS middleware.
        response = error_response(500, "INTERNAL_ERROR", "Internal server error")
        origin = request.headers.get("origin")
        if origin in request.app.state.frontend_origins:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers.add_vary_header("Origin")
        return response
