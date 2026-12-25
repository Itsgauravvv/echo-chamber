"""Every error leaves as ``{"error": ...}``, never repeating a request body or a key."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from sylab.embeddings.clusters import GroupingError
from sylab.embeddings.embedder import EmbedError
from sylab.experiments.spec import SpecError
from sylab.redact import redact
from sylab.scenarios.custom import InvalidScenarioError


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def answer(status: int, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse({"error": redact(message)}, status, headers)


def add_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(_: Request, exc: ApiError) -> JSONResponse:
        return answer(exc.status, str(exc))

    @app.exception_handler(SpecError)
    async def spec_error(_: Request, exc: SpecError) -> JSONResponse:
        return answer(422, str(exc))

    @app.exception_handler(InvalidScenarioError)
    async def scenario_error(_: Request, exc: InvalidScenarioError) -> JSONResponse:
        return answer(422, str(exc))

    @app.exception_handler(GroupingError)
    async def grouping_error(_: Request, exc: GroupingError) -> JSONResponse:
        return answer(409, str(exc))

    @app.exception_handler(EmbedError)
    async def embed_error(_: Request, exc: EmbedError) -> JSONResponse:
        return answer(503, str(exc))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return answer(exc.status_code, str(exc.detail), dict(exc.headers or {}))

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        # The default answer repeats the input.
        found = [f"{'.'.join(map(str, e['loc'][1:])) or 'body'}: {e['msg']}" for e in exc.errors()]
        return answer(422, "; ".join(found))

    @app.exception_handler(Exception)
    async def unexpected(_: Request, __: Exception) -> JSONResponse:
        return answer(500, "something went wrong; the server's log has the details")
