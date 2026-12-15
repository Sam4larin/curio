from contextlib import asynccontextmanager

from fastapi import FastAPI

from .database import SessionLocal, create_database
from .seed import seed_initial_data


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
    version="0.2.0",
    lifespan=lifespan,
)


@app.get("/")
def home():
    return {
        "application": "Curio",
        "message": "Welcome to Curio!",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
    }