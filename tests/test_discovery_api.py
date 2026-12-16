
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from backend.app.database import Base, get_db
from backend.app.main import app
from backend.app.seed import seed_initial_data
from backend.app.models import Discovery


def create_article():
    extract = (
        "Kintsugi is the Japanese art of repairing broken pottery "
        "with lacquer mixed with powdered gold, silver or platinum. "
        "The technique forms part of a broader philosophy that "
        "recognises the history of an object rather than hiding it. "
        "It has influenced ceramics, design and contemporary art. "
    ) * 5

    return {
        "page_id": 987654,
        "namespace": 0,
        "title": "Kintsugi",
        "extract": extract,
        "url": "https://en.wikipedia.org/wiki/Kintsugi",
        "thumbnail": None,
        "word_count": len(extract.split()),
        "is_disambiguation": False,
    }


class FakeWikipediaClient:

    def __init__(self):
        self.article = create_article()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def search_articles(self, query, limit=20):
        return [self.article]

    def random_articles(self, limit=10):
        return [self.article]


@pytest.fixture
def api_context(tmp_path, monkeypatch):
    database_path = tmp_path / "test_api.db"

    engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(bind=engine)

    TestSession = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    with TestSession() as db:
        seed_initial_data(db)

    def override_get_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    monkeypatch.setattr(
        "backend.app.api.WikipediaClient",
        FakeWikipediaClient,
    )

    try:
        with TestClient(app) as client:
            yield client, TestSession
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_random_discovery_endpoint(api_context):
    client, _ = api_context

    response = client.post(
        "/api/discoveries/random?category_slug=history"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Kintsugi"
    assert data["category"]["slug"] == "history"
    assert data["content_type"] == "read"
    assert len(data["resources"]) == 1
    assert data["resources"][0]["source_name"] == "Wikipedia"


def test_discovery_is_persisted_in_database(api_context):
    client, TestSession = api_context

    response = client.post(
        "/api/discoveries/random?category_slug=history"
    )

    assert response.status_code == 201

    with TestSession() as db:
        saved = db.query(Discovery).filter_by(
            topic_key="wikipedia:en:987654"
        ).first()

        assert saved is not None
        assert saved.title == "Kintsugi"


def test_unknown_category_returns_404(api_context):
    client, _ = api_context

    response = client.post(
        "/api/discoveries/random?category_slug=unknown"
    )

    assert response.status_code == 404


def test_wildcard_endpoint_uses_random_articles(api_context):
    client, _ = api_context

    response = client.post(
        "/api/discoveries/random?category_slug=wildcard"
    )

    assert response.status_code == 201
    assert response.json()["category"]["slug"] == "wildcard"
