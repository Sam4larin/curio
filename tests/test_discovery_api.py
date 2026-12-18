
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

class FakeWikidataClient:

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def search_entities(self, query, language="en", limit=5):
        return []

    def get_entity_details(self, entity_ids, language="en"):
        return []

class FakeYouTubeClient:

    def __init__(self, videos=None):
        self.videos = videos or []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def search_videos(self, query, limit=5):
        return self.videos

class FakeOpenLibraryClient:

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        pass

    def search_books(self, topic, language="en", limit=20):
        return []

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

    monkeypatch.setattr(
        "backend.app.api.WikidataClient",
        FakeWikidataClient,
    )

    monkeypatch.setattr(
        "backend.app.api.YouTubeClient",
        FakeYouTubeClient,
    )

    monkeypatch.setattr(
        "backend.app.api.OpenLibraryClient",
        FakeOpenLibraryClient,
    )

# Keep existing API tests deterministic by selecting Wikipedia first.
    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        lambda sources: sources.sort(
            key=lambda source: (
                0 if source == "wikipedia" else 1
            )
        ),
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

def test_wikidata_discovery_endpoint(api_context, monkeypatch):
    client, TestSession = api_context

    entity = {
        "entity_id": "Q309333",
        "title": "Mansa Musa",
        "description": (
            "14th-century emperor (mansa) of the Mali Empire."
        ),
        "instance_of": ["Q5"],
        "wikipedia_title": "Mansa Musa",
        "wikipedia_url": (
            "https://en.wikipedia.org/wiki/Mansa_Musa"
        ),
        "entity_url": (
            "https://www.wikidata.org/wiki/Q309333"
        ),
    }

    class FakeWikidataWithEntity:

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback):
            pass

        def search_entities(self, query, language="en", limit=5):
            return [{"entity_id": "Q309333"}]

        def get_entity_details(
            self,
            entity_ids,
            language="en",
        ):
            return [
                entity
            ] if "Q309333" in entity_ids else []

    monkeypatch.setattr(
        "backend.app.api.WikidataClient",
        FakeWikidataWithEntity,
    )

    # Force Wikidata to be tested before Wikipedia.
    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        lambda sources: sources.sort(
            key=lambda source: (
                0 if source == "wikidata" else 1
            )
        ),
    )

    response = client.post(
        "/api/discoveries/random?category_slug=history"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Mansa Musa"
    assert data["category"]["slug"] == "history"
    assert data["content_type"] == "read"

    assert data["resources"][0]["source_name"] == "Wikipedia"

    with TestSession() as db:
        saved = db.query(Discovery).filter_by(
            topic_key="wikidata:Q309333"
        ).first()

        assert saved is not None
        assert saved.title == "Mansa Musa"

def test_youtube_discovery_endpoint(api_context, monkeypatch):
    client, TestSession = api_context

    video = {
        "video_id": "abc123XYZ_1",
        "title": "Amazing Science Documentary",
        "description": (
            "Explore an unusual scientific phenomenon "
            "and discover how it happens."
        ),
        "channel_title": "Science Channel",
        "published_at": "2025-01-01T00:00:00Z",
        "thumbnail": "https://example.com/thumbnail.jpg",
        "url": (
            "https://www.youtube.com/watch?v=abc123XYZ_1"
        ),
    }

    class FakeYouTubeWithVideo(FakeYouTubeClient):

        def __init__(self):
            super().__init__(videos=[video])

    monkeypatch.setattr(
        "backend.app.api.YouTubeClient",
        FakeYouTubeWithVideo,
    )

    # Force YouTube to be selected first for this test.
    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        lambda sources: sources.sort(
            key=lambda source: (
                0 if source == "youtube" else 1
            )
        ),
    )

    response = client.post(
        "/api/discoveries/random?category_slug=science"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Amazing Science Documentary"
    assert data["category"]["slug"] == "science"
    assert data["content_type"] == "watch"

    assert len(data["resources"]) == 1

    resource = data["resources"][0]

    assert resource["resource_type"] == "watch"
    assert resource["source_name"] == "YouTube"
    assert (
        resource["url"]
        == "https://www.youtube.com/watch?v=abc123XYZ_1"
    )

    with TestSession() as db:
        saved = db.query(Discovery).filter_by(
            topic_key="youtube:abc123XYZ_1"
        ).first()

        assert saved is not None
        assert saved.title == "Amazing Science Documentary"
        assert saved.content_type == "watch"

def test_open_library_discovery_endpoint(api_context, monkeypatch):
    client, TestSession = api_context

    book = {
        "book_id": "OL123W",
        "openlibrary_id": "OL123W",
        "topic_key": "openlibrary:OL123W",
        "title": "Alice's Adventures in Wonderland",
        "authors": ["Lewis Carroll"],
        "summary": "The adventures of a young girl named Alice.",
        "publication_year": 1865,
        "era_label": "Classic",
        "access_type": "Read online",
        "landing_url": "https://openlibrary.org/works/OL123W",
        "source": "openlibrary",
    }

    monkeypatch.setattr(
        "backend.app.discovery.engine.find_literature_book",
        lambda open_library, existing_topic_keys: book,
    )

    # Force Open Library to be selected first.
    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        lambda sources: sources.sort(
            key=lambda source: (
                0 if source == "open_library" else 1
            )
        ),
    )

    response = client.post(
        "/api/discoveries/random?category_slug=literature"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Alice's Adventures in Wonderland"
    assert data["category"]["slug"] == "literature"
    assert data["content_type"] == "read"

    assert "Classic" in data["introduction"]
    assert "1865" in data["introduction"]
    assert "Read online" in data["introduction"]

    resource = data["resources"][0]

    assert resource["resource_type"] == "read"
    assert resource["source_name"] == "Open Library"
    assert (
        resource["url"]
        == "https://openlibrary.org/works/OL123W"
    )

    with TestSession() as db:
        saved = db.query(Discovery).filter_by(
            topic_key="openlibrary:OL123W"
        ).first()

        assert saved is not None
        assert saved.title == "Alice's Adventures in Wonderland"

def test_activity_discovery_endpoint(api_context, monkeypatch):
    client, TestSession = api_context

    activity = {
        "id": "science-paper-helicopter",
        "category": "science",
        "title": "Build and test a paper helicopter",
        "introduction": (
            "Make a paper helicopter and investigate "
            "how its design affects its movement."
        ),
        "materials": [
            "Paper",
            "Scissors",
            "Paper clips",
        ],
        "steps": [
            "Cut a strip of paper.",
            "Form two rotor blades.",
            "Fold the blades in opposite directions.",
        ],
        "estimated_minutes": 15,
        "topic_key": "activity:science-paper-helicopter",
    }

    monkeypatch.setattr(
        "backend.app.discovery.engine.find_curated_activity",
        lambda category, existing_topic_keys: activity,
    )

    # Ensure the activity source is selected first.
    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        lambda sources: sources.sort(
            key=lambda source: (
                0 if source == "activity" else 1
            )
        ),
    )

    response = client.post(
        "/api/discoveries/random?category_slug=science"
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == "Build and test a paper helicopter"
    assert data["category"]["slug"] == "science"
    assert data["content_type"] == "do"
    assert data["estimated_minutes"] == 15

    assert len(data["resources"]) == 1

    resource = data["resources"][0]

    assert resource["resource_type"] == "activity"
    assert resource["source_name"] == "Curio"
    assert resource["url"] is None

    assert "Materials:" in resource["description"]
    assert "Paper" in resource["description"]
    assert "Instructions:" in resource["description"]

    with TestSession() as db:
        saved = db.query(Discovery).filter_by(
            topic_key="activity:science-paper-helicopter"
        ).first()

        assert saved is not None
        assert saved.content_type == "do"
        assert saved.title == "Build and test a paper helicopter"