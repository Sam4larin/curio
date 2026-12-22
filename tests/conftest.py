import itertools
import os
import tempfile

# The suite must never touch a real database, and the background
# scheduler must never run while it is running.
os.environ["CURIO_DISABLE_SCHEDULER"] = "1"
os.environ["DATABASE_URL"] = (
    os.environ.get("TEST_DATABASE_URL")
    or f"sqlite:///{tempfile.mkdtemp(prefix='curio_suite_')}/app.db"
)

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import (
    Base,
    get_db,
    make_engine,
    resolve_database_url,
    sync_postgres_sequences,
)
from backend.app.main import app
from backend.app.models import (
    Category,
    Discovery,
    DiscoveryResource,
    UserPreferences,
)
from backend.app.ratelimit import limiter
from backend.app.seed import seed_initial_data


@pytest.fixture(autouse=True)
def reset_rate_limits():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def curio_session_factory(tmp_path):
    """A temporary, seeded database shared by a test and its client."""

    url = os.environ.get("TEST_DATABASE_URL")

    if url:
        engine = make_engine(resolve_database_url(url))
        Base.metadata.drop_all(bind=engine)
    else:
        engine = create_engine(
            f"sqlite:///{(tmp_path / 'curio_test.db').as_posix()}",
            connect_args={"check_same_thread": False},
        )

    Base.metadata.create_all(bind=engine)

    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    with factory() as db:
        seed_initial_data(db)

    sync_postgres_sequences(engine)  # as the app does at start-up

    yield factory

    engine.dispose()


def _use_database(curio_session_factory):
    def override_get_db():
        with curio_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db


@pytest.fixture
def curio_client(curio_session_factory, monkeypatch):
    """A visitor's browser: a client with its own cookie jar.

    It has already visited once, so its anonymous profile exists, and
    it reports a Lagos timezone like the owner's browser would.
    """

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    _use_database(curio_session_factory)

    try:
        with TestClient(app, headers={"X-Timezone": "Africa/Lagos"}) as client:
            client.get("/api/preferences")
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def other_client(curio_client, curio_session_factory):
    """A second, separate visitor (another browser) on the same server."""

    client = TestClient(app, headers={"X-Timezone": "Africa/Lagos"})
    client.get("/api/preferences")

    return client


_topic_counter = itertools.count(1)
_UNSET = object()


def add_discovery(
    db,
    title="A discovery",
    category_slug="history",
    content_type="read",
    user_id=_UNSET,
    **fields,
):
    """Insert a discovery with one resource and return it.

    Unless told otherwise it belongs to the first anonymous visitor in
    the database (the test's client), or to nobody if there is none.
    """

    if user_id is _UNSET:
        user_id = (
            db.query(UserPreferences.id)
            .filter(UserPreferences.visitor_hash.is_not(None))
            .order_by(UserPreferences.id)
            .limit(1)
            .scalar()
        )

    number = next(_topic_counter)
    category = db.query(Category).filter_by(slug=category_slug).one()

    resource_type = {"read": "read", "watch": "watch", "do": "activity"}[
        content_type
    ]

    discovery = Discovery(
        user_id=user_id,
        category_id=category.id,
        title=title,
        topic_key=fields.pop("topic_key", f"test:{number}"),
        content_type=content_type,
        introduction=fields.pop("introduction", f"About {title}."),
        **fields,
    )

    discovery.resources.append(
        DiscoveryResource(
            resource_type=resource_type,
            title=title,
            url="https://en.wikipedia.org/wiki/Test",
            description="Resource description",
            source_name="Wikipedia",
            position=1,
        )
    )

    db.add(discovery)
    db.commit()
    db.refresh(discovery)

    return discovery


@pytest.fixture
def fake_generator(monkeypatch):
    """Replace network discovery with a deterministic local generator."""

    calls = []

    def generate(
        db,
        category_slug=None,
        preferences=None,
        is_daily=False,
        scheduled_date=None,
        **options,
    ):
        calls.append({"is_daily": is_daily, "date": scheduled_date})

        return add_discovery(
            db,
            title=f"Generated {len(calls)}",
            user_id=preferences.id if preferences else _UNSET,
            is_daily=is_daily,
            scheduled_date=scheduled_date if is_daily else None,
        )

    monkeypatch.setattr("backend.app.api.run_discovery", generate)

    generate.calls = calls

    return generate
