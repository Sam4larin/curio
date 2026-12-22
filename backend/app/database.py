import os
import shutil
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


load_dotenv()

# Locate the root Curio project directory.
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Store the local database inside the data directory.
DATA_DIR = PROJECT_ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = DATA_DIR / "curio.db"


def resolve_database_url(raw_url: str | None = None) -> str:
    """Pick the database: DATABASE_URL (PostgreSQL) or the local SQLite file.

    Hosts hand out URLs that start with postgres:// or postgresql://;
    SQLAlchemy needs the driver named explicitly.
    """

    url = (
        raw_url
        if raw_url is not None
        else os.getenv("DATABASE_URL", "")
    ).strip()

    if not url:
        return f"sqlite:///{DATABASE_PATH.as_posix()}"

    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]

    return url


DATABASE_URL = resolve_database_url()
IS_SQLITE = DATABASE_URL.startswith("sqlite")


def make_engine(url: str = DATABASE_URL):
    if url.startswith("sqlite"):
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
        )

    # Serverless Postgres closes idle connections, so test each
    # connection before use and recycle them regularly.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=240,
        pool_size=5,
        max_overflow=5,
    )


# Create the database engine.
engine = make_engine()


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


# ---------------------------------------------------------------------
# Upgrading databases created by earlier versions
# ---------------------------------------------------------------------

# Plain columns added after the first release: (table, column, type).
# create_all() never alters an existing table, so these are added in place.
COLUMN_UPGRADES = (
    ("discoveries", "image_url", "VARCHAR(1000)"),
    ("user_preferences", "visitor_hash", "VARCHAR(64)"),
    ("user_preferences", "last_seen_at", "{timestamp}"),
)


def _column_names(bind, table: str) -> set[str]:
    inspector = inspect(bind)

    if not inspector.has_table(table):
        return set()

    return {column["name"] for column in inspector.get_columns(table)}


def _rebuild_discoveries_for_visitors(bind) -> None:
    """SQLite only: give discoveries an owner and per-visitor uniqueness.

    Uniqueness rules cannot be altered in place in SQLite, so the two
    tables are recreated from the current models and every row is copied
    across. All existing discoveries are assigned to the first
    preferences row (the original single user), whose data the first
    visitor then inherits. A backup of the database file is made first.
    """

    from . import models

    if bind.dialect.name != "sqlite":
        return

    old_columns = _column_names(bind, "discoveries")

    required = {
        "id", "category_id", "title", "topic_key",
        "content_type", "introduction",
    }

    # Nothing to do for a new database, an already upgraded one, or a
    # table that is not a Curio discoveries table at all.
    if "user_id" in old_columns or not required <= old_columns:
        return

    database_file = bind.url.database

    if database_file and Path(database_file).exists():
        shutil.copy2(database_file, f"{database_file}.bak")

    discoveries = models.Discovery.__table__
    resources = models.DiscoveryResource.__table__

    def copy_rows(connection, table, old_table, extra=None):
        old_cols = _column_names(connection, old_table)
        shared = [
            name for name in table.columns.keys() if name in old_cols
        ]

        rows = [
            dict(row)
            for row in connection.exec_driver_sql(
                f"SELECT {', '.join(shared)} FROM {old_table}"
            ).mappings()
        ]

        return shared, rows

    with bind.begin() as connection:
        owner_id = None

        if _column_names(connection, "user_preferences"):
            owner_id = connection.exec_driver_sql(
                "SELECT id FROM user_preferences ORDER BY id LIMIT 1"
            ).scalar()

        d_cols, d_rows = copy_rows(connection, discoveries, "discoveries")

        if _column_names(connection, "discovery_resources"):
            r_cols, r_rows = copy_rows(
                connection, resources, "discovery_resources"
            )
            connection.exec_driver_sql("DROP TABLE discovery_resources")
        else:
            r_cols, r_rows = [], []

        connection.exec_driver_sql("DROP TABLE discoveries")

        discoveries.create(connection)
        resources.create(connection)

        for row in d_rows:
            row["user_id"] = owner_id

        for table_name, columns, rows in (
            ("discoveries", d_cols + ["user_id"], d_rows),
            ("discovery_resources", r_cols, r_rows),
        ):
            if rows and columns:
                connection.exec_driver_sql(
                    f"INSERT INTO {table_name} ({', '.join(columns)}) "
                    f"VALUES ({', '.join(':' + c for c in columns)})",
                    rows,
                )


def upgrade_schema(bind=None) -> None:
    """Bring an older Curio database up to the current layout."""

    bind = bind or engine

    timestamp = (
        "DATETIME" if bind.dialect.name == "sqlite"
        else "TIMESTAMP WITH TIME ZONE"
    )

    with bind.begin() as connection:
        for table, column, column_type in COLUMN_UPGRADES:
            existing = _column_names(connection, table)

            if existing and column not in existing:
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN {column} "
                    + column_type.format(timestamp=timestamp)
                )

        if _column_names(connection, "user_preferences"):
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "ix_user_preferences_visitor_hash "
                "ON user_preferences (visitor_hash)"
            )

    _rebuild_discoveries_for_visitors(bind)


def sync_postgres_sequences(bind=None) -> None:
    """After rows were inserted with explicit ids, move the id counters on.

    PostgreSQL does not advance a table's id counter when a row is
    inserted with an explicit id (the seed does this), which would make
    the next ordinary insert collide with it.
    """

    bind = bind or engine

    if bind.dialect.name != "postgresql":
        return

    with bind.begin() as connection:
        for table in ("user_preferences", "categories"):
            connection.exec_driver_sql(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"GREATEST((SELECT COALESCE(MAX(id), 1) FROM {table}), 1))"
            )


def create_database() -> None:
    """Create all registered database tables."""
    from . import models  # Register models with SQLAlchemy.

    Base.metadata.create_all(bind=engine)
    upgrade_schema()
