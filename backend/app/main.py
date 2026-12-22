import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import router, run_discovery
from .database import SessionLocal, create_database, sync_postgres_sequences
from .scheduler import scheduler_enabled, scheduler_loop
from .seed import seed_initial_data


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Prepare the database when Curio starts."""

    create_database()

    with SessionLocal() as db:
        seed_initial_data(db)

    sync_postgres_sequences()

    if not os.getenv("CURIO_CONTACT_URL", "").strip().startswith("http"):
        logging.getLogger("curio").warning(
            "CURIO_CONTACT_URL is not set to a web address. Finding "
            "discoveries will fail until it is (see .env.example)."
        )

    scheduler_task = None

    if scheduler_enabled():
        scheduler_task = asyncio.create_task(
            scheduler_loop(run_discovery)
        )

    try:
        yield
    finally:
        if scheduler_task is not None:
            scheduler_task.cancel()

            with suppress(asyncio.CancelledError):
                await scheduler_task


IS_PRODUCTION = os.getenv("CURIO_ENV", "").strip().lower() == "production"

app = FastAPI(
    title="Curio",
    description="A personal daily discovery and learning platform.",
    version="1.1.0",
    lifespan=lifespan,
    # The interactive API pages are for development only.
    docs_url=None if IS_PRODUCTION else "/docs",
    redoc_url=None if IS_PRODUCTION else "/redoc",
    openapi_url=None if IS_PRODUCTION else "/openapi.json",
)

CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src https://fonts.gstatic.com",
    (
        "img-src 'self' data: https://upload.wikimedia.org "
        "https://i.ytimg.com https://covers.openlibrary.org "
        "https://archive.org https://*.archive.org"
    ),
    "frame-src https://www.youtube-nocookie.com",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "frame-ancestors 'self'",
])


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)

    response.headers.setdefault(
        "Content-Security-Policy", CONTENT_SECURITY_POLICY
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault(
        "Referrer-Policy", "strict-origin-when-cross-origin"
    )

    return response


# Register the backend API.
app.include_router(router)

# Serve CSS and JavaScript files.
app.mount(
    "/static",
    StaticFiles(directory=FRONTEND_DIR),
    name="static",
)


@app.get("/", include_in_schema=False)
def serve_homepage():
    """Serve the Curio web interface."""

    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
    }