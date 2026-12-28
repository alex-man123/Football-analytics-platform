"""One shape for all errors, and no internal details in any of them."""

import logging
import traceback
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import InterfaceError, OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from starlette.exceptions import HTTPException

from app.db.errors import describe_database_error
from app.schemas.common import ErrorDetail, ErrorInfo, ErrorResponse
from app.services.errors import ConflictError, NotFoundError, ServiceError, StartError

logger = logging.getLogger(__name__)

# For the documentation of the endpoints.
INVALID = {422: {"model": ErrorResponse, "description": "Invalid parameter"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Not found"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Not possible in the present state"}}
NOT_STARTED = {500: {"model": ErrorResponse, "description": "The process could not start"}}
UNAVAILABLE = {503: {"model": ErrorResponse, "description": "Database unavailable"}}


def error_response(
    status: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(error=ErrorInfo(code=code, message=message, details=details or []))
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


SERVICE_ERRORS: dict[type[ServiceError], int] = {
    NotFoundError: 404,
    ConflictError: 409,
    StartError: 500,
}


def handle_service_error(request: Request, error: ServiceError) -> JSONResponse:
    return error_response(SERVICE_ERRORS[type(error)], error.code, error.message)


def handle_invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    details = [
        # The first part of the location is only "query", "path" or "body".
        ErrorDetail(field=".".join(map(str, item["loc"][1:])), message=item["msg"])
        for item in error.errors()
    ]
    return error_response(422, "invalid_request", "The request is not valid.", details)


def handle_http_error(request: Request, error: HTTPException) -> JSONResponse:
    """Errors of the framework, such as an unknown address or a wrong method."""
    status = HTTPStatus(error.status_code)
    return error_response(status, status.name.lower(), f"{status.phrase}.", headers=error.headers)


def handle_database_error(request: Request, error: SQLAlchemyError) -> JSONResponse:
    problem = describe_database_error(error)
    if isinstance(error, (OperationalError, InterfaceError, PoolTimeoutError)):
        logger.error("Database error at %s: %s", request.url.path, problem)
        return error_response(503, "database_unavailable", "The database is not available.")
    # Probably a mistake in the code, so the place matters too. format_tb gives the files and
    # lines of code, without the message and without values.
    place = "".join(traceback.format_tb(error.__traceback__))
    logger.error("Database error at %s: %s\n%s", request.url.path, problem, place)
    return internal_error()


def handle_unexpected_error(request: Request, error: Exception) -> JSONResponse:
    # The server logs the traceback itself, after this answer.
    return internal_error()


def internal_error() -> JSONResponse:
    return error_response(500, "internal_error", "Something went wrong on the server.")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ServiceError, handle_service_error)
    app.add_exception_handler(RequestValidationError, handle_invalid_request)
    app.add_exception_handler(HTTPException, handle_http_error)
    app.add_exception_handler(SQLAlchemyError, handle_database_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
