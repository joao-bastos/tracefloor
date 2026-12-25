"""Every error leaves the API as {"error": {"code", "message", "details"}} (AD-003)."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from ai.triage import IncidentNotFound, LLMNotConfigured, TriageFailed
from sim.engine import InvalidSteps
from sim.pcp import (
    InvalidQuantity,
    LineNotFound,
    OrderNotCancellable,
    OrderNotFound,
    SkuNotFound,
)
from sim.recipes import InvalidBom, InvalidSku, RecipeNotFound, SkuAlreadyExists
from sim.store import (
    DatabaseUnavailable,
    GameFinished,
    GameNotFound,
    LevelNotAvailable,
    LevelNotFound,
)

logger = logging.getLogger(__name__)

DOMAIN_ERRORS: dict[type[Exception], tuple[int, str, str]] = {
    LevelNotFound: (422, "level_not_found", "This level does not exist."),
    LevelNotAvailable: (422, "level_not_available", "This level is still locked."),
    GameNotFound: (404, "game_not_found", "This game does not exist."),
    DatabaseUnavailable: (503, "database_unavailable", "The database is not answering."),
    GameFinished: (409, "game_finished", "This game has no shifts left."),
    InvalidSteps: (422, "invalid_steps", "Steps must be a whole number between 1 and 32."),
    InvalidSku: (422, "invalid_sku", "The SKU definition is not valid."),
    InvalidBom: (422, "invalid_bom", "The bill of materials is not valid."),
    SkuAlreadyExists: (409, "sku_already_exists", "This SKU already exists in this game."),
    RecipeNotFound: (404, "sku_not_found", "This SKU does not exist."),
    SkuNotFound: (422, "sku_not_found", "This SKU does not exist."),
    LineNotFound: (422, "line_not_found", "This line does not exist."),
    InvalidQuantity: (422, "invalid_quantity", "The quantity must be a whole number above 0."),
    OrderNotFound: (404, "order_not_found", "This order does not exist."),
    OrderNotCancellable: (
        409,
        "order_not_cancellable",
        "Only a planned order made in the PCP can be cancelled.",
    ),
    IncidentNotFound: (404, "incident_not_found", "This incident does not exist."),
    LLMNotConfigured: (503, "llm_not_configured", "No AI model is configured."),
}
# A triage that ran and gave no dossier, by the code ai/ gives it.
TRIAGE_ERRORS: dict[str, tuple[int, str]] = {
    "dossier_missing": (502, "The model answered without a dossier."),
    "dossier_invalid": (502, "The model's dossier does not follow the contract."),
    "invented_id": (502, "The model cited records that do not exist."),
    "tool_call_limit": (502, "The model used all its tool calls and gave no dossier."),
    "llm_unavailable": (502, "The AI model is not answering."),
    "llm_rate_limited": (503, "The AI model's usage limit was reached."),
    "triage_timeout": (504, "The triage took too long."),
}
HTTP_CODES = {404: "not_found", 405: "method_not_allowed"}


def error_response(
    status: int, code: str, message: str, details: dict[str, Any] | None = None
) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "details": details or {}}}
    return JSONResponse(body, status_code=status)


def add_error_handlers(app: FastAPI) -> None:
    async def domain_error(_: Request, exc: Exception) -> JSONResponse:
        return error_response(*DOMAIN_ERRORS[type(exc)])

    for error in DOMAIN_ERRORS:
        app.add_exception_handler(error, domain_error)

    @app.exception_handler(TriageFailed)
    async def triage_failed(_: Request, exc: TriageFailed) -> JSONResponse:
        status, message = TRIAGE_ERRORS[exc.code]
        return error_response(status, exc.code, message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {"field": ".".join(map(str, error["loc"])), "message": error["msg"]}
            for error in exc.errors()
        ]
        return error_response(
            422, "invalid_request", "The request is not valid.", {"fields": fields}
        )

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        code = HTTP_CODES.get(exc.status_code, "http_error")
        return error_response(exc.status_code, code, str(exc.detail))

    @app.exception_handler(Exception)
    async def internal_error(_: Request, exc: Exception) -> JSONResponse:
        logger.error("unexpected error", exc_info=exc)
        return error_response(500, "internal_error", "Something went wrong on the server.")
