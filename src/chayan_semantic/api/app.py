"""Assembles the HTTP application around a search service."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse

from chayan_semantic.api.auth import create_authorizer
from chayan_semantic.api.routes import health_router, search_router
from chayan_semantic.config import Settings
from chayan_semantic.services.search_service import DocumentNotFoundError, IndexNotReadyError, SearchService


def create_app(settings: Settings, search_service: SearchService) -> FastAPI:
    authorize = create_authorizer(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        with search_service.kept_fresh(settings.index_refresh_seconds):
            yield

    app = FastAPI(title="ChayanJobs semantic search", lifespan=lifespan)
    app.state.search_service = search_service
    app.include_router(health_router)
    app.include_router(search_router, dependencies=[Depends(authorize)])
    app.add_exception_handler(IndexNotReadyError, _index_not_ready)
    app.add_exception_handler(DocumentNotFoundError, _document_not_found)
    return app


def _index_not_ready(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=503)


def _document_not_found(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=404)
