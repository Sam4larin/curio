from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import router
from .database import SessionLocal, create_database
from .seed import seed_initial_data


PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Prepare the database when Curio starts."""

    create_database()

    with SessionLocal() as db:
        seed_initial_data(db)

    yield


app = FastAPI(
    title="Curio",
    description="A personal daily discovery and learning platform.",
    version="0.3.0",
    lifespan=lifespan,
)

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