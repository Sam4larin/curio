from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


# Locate the root Curio project directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Store the database locally inside the data directory.
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = DATA_DIR / "curio.db"
DATABASE_URL = f"sqlite:///{DATABASE_PATH.as_posix()}"


# Create the database engine.
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
)


# Create a reusable database session factory.
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


# Base class for all database models.
class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """Provide a database session and close it after use."""
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


def create_database() -> None:
    """Create all registered database tables."""
    from . import models  # Register models with SQLAlchemy.

    Base.metadata.create_all(bind=engine)