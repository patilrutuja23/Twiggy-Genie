import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.mcp_server.server import build_mcp_asgi_app, mcp
from app.models import catalog  # noqa: F401
from app.models.catalog import Restaurant
from app.routers import auth, chat, commerce
from app.scripts.seed import seed_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("twiggy_genie")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    if settings.has_default_jwt_secret:
        if settings.is_production:
            raise RuntimeError(
                "Refusing to start in production with the default JWT_SECRET_KEY. "
                "Set a strong random JWT_SECRET_KEY environment variable."
            )
        logger.warning(
            "Using default development JWT_SECRET_KEY — set a strong secret before deploying."
        )

    if not settings.GROQ_API_KEY:
        logger.warning(
            "GROQ_API_KEY is not configured; Genie AI chat will return GROQ_API_KEY_MISSING."
        )

    # Ensure schema exists and auto-seed idempotently when restaurants table is empty.
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if db.query(Restaurant).count() == 0:
            try:
                stats = seed_database(db)
                logger.info("Auto-seeded database: %s", stats)
            except FileNotFoundError:
                logger.warning("Dataset directory not found at %s; skipping auto-seed.", settings.DATASET_DIR)
    finally:
        db.close()

    # Run the official MCP Streamable HTTP session manager inside FastAPI lifespan.
    async with mcp.session_manager.run():
        logger.info(
            "Twiggy Genie started (env=%s, db=%s, groq_model=%s, groq_key_set=%s)",
            settings.ENV,
            settings.normalized_database_url.split("://")[0],
            settings.GROQ_MODEL,
            bool(settings.GROQ_API_KEY),
        )
        yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description=(
        "Twiggy Genie — AI-Powered Food Ordering over MCP. "
        "Exposes the Twiggy Commerce API, Genie SSE Agent, and authenticated "
        "Streamable HTTP MCP server at /mcp."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Mcp-Session-Id"],
)

app.include_router(auth.router)
app.include_router(commerce.router)
app.include_router(chat.router)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": settings.APP_NAME, "mcp_endpoint": "/mcp"}


@app.get("/", tags=["system"])
def root() -> dict[str, str]:
    return {
        "service": settings.APP_NAME,
        "docs": "/docs",
        "health": "/health",
        "eval_token": "POST /api/eval/token",
        "mcp": "/mcp",
    }


@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "message": "An unexpected server error occurred.",
        },
    )


# Normalize exact /mcp (without trailing slash) to /mcp/ internally so POST/GET
# MCP clients never hit a 307 redirect, and emit safe request timing logs.
@app.middleware("http")
async def _request_logging_and_mcp_path(request: Request, call_next):
    start = time.perf_counter()
    if request.url.path == "/mcp":
        scope = request.scope
        scope["path"] = "/mcp/"
        scope["raw_path"] = b"/mcp/"
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


# Mount authenticated Streamable HTTP MCP server at /mcp (instantiates mcp.session_manager).
app.mount("/mcp", build_mcp_asgi_app())
