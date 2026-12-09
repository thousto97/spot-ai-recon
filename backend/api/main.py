"""
Spot FastAPI application entry point.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import analytics, audit, data, exceptions, reconciliation, resolutions
from backend.config import settings
from backend.db import create_db_and_tables

# Import all models so SQLModel.metadata is fully populated before create_all
import backend.models  # noqa: F401 — registers InvestigationResult and all Phase 1/2 tables


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Create database tables on startup."""
    create_db_and_tables()
    yield


app = FastAPI(
    title="Spot API",
    description="Spot — The AI-powered accounting companion",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(reconciliation.router, prefix=settings.api_prefix)
app.include_router(exceptions.router, prefix=settings.api_prefix)
app.include_router(resolutions.router, prefix=settings.api_prefix)
app.include_router(analytics.router, prefix=settings.api_prefix)
app.include_router(audit.router, prefix=settings.api_prefix)
app.include_router(data.router, prefix=settings.api_prefix)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "product": "Spot"}
