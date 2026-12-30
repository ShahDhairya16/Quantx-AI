from datetime import datetime, timezone
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "QUANTX_ALLOWED_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173",
    ).split(",")
    if origin.strip()
]

app = FastAPI(
    title="QUANTX AI API",
    version="0.1.0",
    description=(
        "Python API starter for the QUANTX AI educational trading research demo. "
        "Market screens currently use illustrative sample data."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["info"])
def root() -> dict[str, str]:
    return {"service": "quantx-ai-api", "docs": "/docs"}


@app.get("/api/v1/health", tags=["health"])
def health() -> dict[str, str]:
    """Report API availability; database is not wired up in this starter yet."""
    return {
        "service": "quantx-ai-api",
        "status": "UP",
        "database": "NOT_CONFIGURED",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/v1/engine/health", tags=["health"])
def engine_health() -> dict[str, str]:
    """Separate UI status route for the Python analysis service."""
    return {
        "service": "quantx-ai-engine",
        "status": "UP",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
