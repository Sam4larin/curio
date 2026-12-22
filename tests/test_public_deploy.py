import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.app.database import (
    Base,
    make_engine,
    resolve_database_url,
    sync_postgres_sequences,
    upgrade_schema,
)
from backend.app.main import app
from backend.app.models import Discovery


# -- choosing the database ---------------------------------------------------


@pytest.mark.parametrize(
    "given, expected",
    [
        ("postgres://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("postgresql://u:p@host/db?sslmode=require",
         "postgresql+psycopg://u:p@host/db?sslmode=require"),
        ("postgresql+psycopg://u:p@host/db", "postgresql+psycopg://u:p@host/db"),
        ("sqlite:///x.db", "sqlite:///x.db"),
    ],
)
def test_database_urls_are_normalised(given, expected):
    assert resolve_database_url(given) == expected


def test_default_database_is_the_local_sqlite_file():
    url = resolve_database_url("")

    assert url.startswith("sqlite:///")
    assert url.endswith("data/curio.db")


def test_postgres_engines_are_built_for_serverless_databases():
    engine = make_engine("postgresql+psycopg://u:p@localhost/db")

    assert engine.pool._pre_ping is True
    assert engine.pool._recycle == 240
    assert engine.dialect.name == "postgresql"


def test_sequence_sync_is_a_no_op_on_sqlite(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'a.db').as_posix()}")

    sync_postgres_sequences(engine)


def test_health_check_works_without_a_visitor():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert "set-cookie" not in response.headers


# -- upgrading the original single-user database -------------------------


OLD_SCHEMA = """
CREATE TABLE categories (
    id INTEGER PRIMARY KEY, name VARCHAR(80) NOT NULL UNIQUE,
    slug VARCHAR(80) NOT NULL UNIQUE, description TEXT,
    is_active BOOLEAN, created_at DATETIME
);
CREATE TABLE user_preferences (
    id INTEGER PRIMARY KEY, timezone VARCHAR(64) NOT NULL,
    daily_discovery_enabled BOOLEAN NOT NULL,
    daily_discovery_time VARCHAR(5) NOT NULL,
    randomness_level VARCHAR(20) NOT NULL,
    created_at DATETIME, updated_at DATETIME
);
CREATE TABLE discoveries (
    id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL,
    title VARCHAR(200) NOT NULL, topic_key VARCHAR(255) NOT NULL UNIQUE,
    content_type VARCHAR(20) NOT NULL, introduction TEXT NOT NULL,
    why_interesting TEXT, estimated_minutes INTEGER,
    status VARCHAR(20) NOT NULL, is_saved BOOLEAN NOT NULL,
    is_daily BOOLEAN NOT NULL, scheduled_date DATE UNIQUE,
    created_at DATETIME, updated_at DATETIME,
    FOREIGN KEY(category_id) REFERENCES categories (id)
);
CREATE TABLE discovery_resources (
    id INTEGER PRIMARY KEY, discovery_id INTEGER NOT NULL,
    resource_type VARCHAR(20) NOT NULL, title VARCHAR(200) NOT NULL,
    url VARCHAR(1000), description TEXT, source_name VARCHAR(100),
    position INTEGER NOT NULL, created_at DATETIME,
    FOREIGN KEY(discovery_id) REFERENCES discoveries (id) ON DELETE CASCADE
);
INSERT INTO categories VALUES (1,'History','history','d',1,'2026-12-01 10:00:00');
INSERT INTO user_preferences VALUES (1,'Africa/Lagos',1,'07:00','balanced','2026-12-01 10:00:00','2026-12-01 10:00:00');
INSERT INTO discoveries VALUES (1,1,'Old one','wikipedia:en:1','read','Intro one',NULL,4,'completed',1,0,NULL,'2026-12-02 09:00:00','2026-12-02 09:00:00');
INSERT INTO discoveries VALUES (2,1,'Old two','wikipedia:en:2','read','Intro two',NULL,NULL,'new',0,1,'2026-12-10','2026-12-10 07:00:00','2026-12-10 07:00:00');
INSERT INTO discovery_resources VALUES (1,1,'read','Old one','https://en.wikipedia.org/wiki/One','d','Wikipedia',1,'2026-12-02 09:00:00');
INSERT INTO discovery_resources VALUES (2,2,'read','Old two','https://en.wikipedia.org/wiki/Two','d','Wikipedia',1,'2026-12-10 07:00:00');
"""


@pytest.fixture
def old_database(tmp_path):
    path = tmp_path / "old.db"

    connection = sqlite3.connect(path)
    connection.executescript(OLD_SCHEMA)
    connection.commit()
    connection.close()

    engine = create_engine(
        f"sqlite:///{path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(bind=engine)  # what start-up does first
    upgrade_schema(engine)

    yield engine, path

    engine.dispose()


def test_upgrade_keeps_every_discovery_and_resource(old_database):
    engine, _ = old_database

    with engine.connect() as connection:
        discoveries = connection.exec_driver_sql(
            "SELECT id, title, status, is_saved, is_daily, scheduled_date, "
            "estimated_minutes FROM discoveries ORDER BY id"
        ).all()
        resources = connection.exec_driver_sql(
            "SELECT discovery_id, title FROM discovery_resources ORDER BY id"
        ).all()

    assert [tuple(r) for r in discoveries] == [
        (1, "Old one", "completed", 1, 0, None, 4),
        (2, "Old two", "new", 0, 1, "2026-12-10", None),
    ]
    assert [tuple(r) for r in resources] == [(1, "Old one"), (2, "Old two")]


def test_upgrade_gives_all_old_data_to_the_original_profile(old_database):
    engine, _ = old_database

    with engine.connect() as connection:
        owners = connection.exec_driver_sql(
            "SELECT DISTINCT user_id FROM discoveries"
        ).all()

    assert [tuple(row) for row in owners] == [(1,)]


def test_upgrade_makes_a_backup_first(old_database):
    _, path = old_database

    backup = Path(f"{path}.bak")

    assert backup.exists()

    connection = sqlite3.connect(backup)

    try:
        columns = [r[1] for r in connection.execute("PRAGMA table_info(discoveries)")]
    finally:
        connection.close()

    assert "user_id" not in columns


def test_upgraded_database_enforces_per_visitor_rules(old_database):
    engine, _ = old_database
    inspector = inspect(engine)

    columns = {c["name"] for c in inspector.get_columns("discoveries")}
    visitor_columns = {c["name"] for c in inspector.get_columns("user_preferences")}

    assert {"user_id", "image_url"} <= columns
    assert {"visitor_hash", "last_seen_at"} <= visitor_columns

    factory = sessionmaker(bind=engine)

    with factory() as db:
        db.execute(
            Discovery.__table__.insert(),
            [
                dict(user_id=2, category_id=1, title="x", topic_key="wikipedia:en:1",
                     content_type="read", introduction="i", status="new",
                     is_saved=False, is_daily=False),
            ],
        )
        db.commit()  # the same topic is fine for a different visitor

        with pytest.raises(IntegrityError):
            db.execute(
                Discovery.__table__.insert(),
                [
                    dict(user_id=1, category_id=1, title="dup", topic_key="wikipedia:en:1",
                         content_type="read", introduction="i", status="new",
                         is_saved=False, is_daily=False),
                ],
            )
            db.commit()


def test_upgrade_can_run_twice_safely(old_database):
    engine, path = old_database

    upgrade_schema(engine)
    upgrade_schema(engine)

    with engine.connect() as connection:
        assert connection.exec_driver_sql(
            "SELECT COUNT(*) FROM discoveries"
        ).scalar() == 2


def test_owner_gets_their_old_data_back_through_the_app(old_database):
    from backend.app.database import get_db

    engine, _ = old_database
    factory = sessionmaker(bind=engine, autoflush=False)

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override

    try:
        owner = TestClient(app)
        stranger = TestClient(app)

        stats = owner.get("/api/stats").json()
        items = owner.get("/api/discoveries").json()["items"]

        assert stats == {"discovered": 2, "completed": 1, "skipped": 0, "saved": 1}
        assert {d["title"] for d in items} == {"Old one", "Old two"}
        assert items[0]["resources"][0]["url"].startswith("https://en.wikipedia.org")
        assert stranger.get("/api/stats").json()["discovered"] == 0
    finally:
        app.dependency_overrides.pop(get_db, None)
