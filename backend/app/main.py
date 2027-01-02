from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import pymysql

from app.arena.repository import fail_interrupted as fail_interrupted_arena
from app.arena.routes import battles, router as arena_router, seasons
from app.auth import router as auth_router
from app.db import DatabaseError, connect
from app.indicator_routes import router as indicator_router
from app.market_data import MarketDataError
from app.market_routes import router as market_router
from app.security import check_production_settings, is_production
from app.strategies.common.repository import fail_interrupted
from app.strategies.common.validation import InsufficientDataError
from app.strategies.engine import runner
from app.strategies.internal_routes import router as internal_strategies_router
from app.strategies.routes import router as strategies_router
from app.strategy.routes import router as strategy_router

logger = logging.getLogger(__name__)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "QUANTX_ALLOWED_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if origin.strip()
]



@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    check_production_settings()
    try:
        fail_interrupted(all_running=True)
        fail_interrupted_arena()
    except DatabaseError as exc:  # login and market routes report their own database errors
        logger.warning("Strategy storage is not ready: %s", exc)
    yield
    await battles.close()
    await seasons.close()
    await runner.close()


app = FastAPI(
    lifespan=lifespan,
    # The interactive API pages are for development.
    docs_url=None if is_production() else "/docs",
    redoc_url=None if is_production() else "/redoc",
    openapi_url=None if is_production() else "/openapi.json",
    title="QUANTX AI API",
    version="0.4.0",
    description=(
        "Education and research backend with deterministic daily strategies "
        "for current NIFTY 50 and NIFTY 200 constituents."
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    if request.url.path.startswith(("/api/", "/internal/")):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.include_router(auth_router)
app.include_router(market_router)
app.include_router(indicator_router)
app.include_router(strategy_router)
app.include_router(strategies_router)
app.include_router(internal_strategies_router)
app.include_router(arena_router)


def _error(status_code: int):
    async def handler(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler


app.add_exception_handler(DatabaseError, _error(503))
app.add_exception_handler(MarketDataError, _error(502))
app.add_exception_handler(InsufficientDataError, _error(422))


SERVE_FRONTEND = os.getenv("QUANTX_SERVE_FRONTEND", "").strip() == "1"
FRONTEND_BUILD = Path(__file__).resolve().parents[2] / "frontend" / "dist"

if not SERVE_FRONTEND:

    @app.get("/", tags=["info"])
    def root() -> dict[str, str]:
        return {"service": "quantx-ai-api", "docs": "/docs"}


def _database_status() -> str:
    try:
        connect(connect_timeout=2).close()
        return "UP"
    except (pymysql.MySQLError, ValueError):
        return "DOWN"


@app.get("/api/v1/health", tags=["health"])
def health() -> dict[str, str]:
    return {
        "service": "quantx-ai-api",
        "status": "UP",
        "database": _database_status(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/v1/engine/health", tags=["health"])
def engine_health() -> dict[str, str]:
    return {"service": "quantx-ai-engine", "status": "UP"}


if SERVE_FRONTEND:  # last, so it never hides an API route
    if not (FRONTEND_BUILD / "index.html").is_file():
        raise RuntimeError("QUANTX_SERVE_FRONTEND=1 needs a build: run 'npm ci' and 'npm run build' in frontend/.")
    app.mount("/", StaticFiles(directory=FRONTEND_BUILD, html=True), name="frontend")
