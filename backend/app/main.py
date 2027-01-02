from datetime import datetime, timezone
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.strategy.routes import router as strategy_router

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
    version="0.2.0",
    description=(
        "Education and research backend with a deterministic RSI/Bollinger daily strategy "
        "for current NIFTY 50 and NIFTY 200 constituents."
    ),
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(strategy_router)


@app.get("/", tags=["info"])
def root() -> dict[str, str]:
    return {"service": "quantx-ai-api", "docs": "/docs"}


@app.get("/api/v1/health", tags=["health"])
def health() -> dict[str, str]:
    return {
        "service": "quantx-ai-api",
        "status": "UP",
        "database": "NOT_CONFIGURED",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/v1/engine/health", tags=["health"])
def engine_health() -> dict[str, str]:
    return {"service": "quantx-ai-engine", "status": "UP"}
