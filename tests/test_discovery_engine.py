
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import (
    Category,
    Discovery,
    DiscoveryResource,
)
from backend.app.discovery.engine import (
    CategoryNotFound,
    DiscoveryUnavailable,
    generate_random_discovery,
)


def create_article(page_id=12345, title="Kintsugi"):
    extract = (
        "Kintsugi is the Japanese art of repairing broken pottery "
        "with lacquer mixed with powdered gold, silver or platinum. "
        "The technique forms part of a broader philosophy that "
        "recognises the history of an object rather than hiding it. "
        "It has influenced ceramics, design and contemporary art. "
    ) * 5

    return {
        "page_id": page_id,
        "namespace": 0,
        "title": title,
        "extract": extract,
        "url": f"https://en.wikipedia.org/wiki/{title}",
        "thumbnail": None,
        "word_count": len(extract.split()),
        "is_disambiguation": False,
    }


class FakeWikipediaClient:

    def __init__(self, pages=None):
        self.pages = pages or []
        self.search_calls = 0
        self.random_calls = 0

    def search_articles(self, query, limit=20):
        self.search_calls += 1
        return self.pages

    def random_articles(self, limit=10):
        self.random_calls += 1
        return self.pages


@pytest.fixture
def db_session(tmp_path):
    database_path = tmp_path / "test_discovery.db"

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

    db = TestSession()

    try:
        history = Category(
            name="History",
            slug="history",
            description="Historical discoveries.",
        )

        wildcard = Category(
            name="Wildcard",
            slug="wildcard",
            description="Completely random discoveries.",
        )

        db.add_all([history, wildcard])
        db.commit()

        yield db

    finally:
        db.close()
        engine.dispose()


def test_discovery_is_created_and_saved(db_session):
    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="history",
    )

    assert discovery.title == "Kintsugi"
    assert discovery.category.slug == "history"
    assert discovery.content_type == "read"
    assert discovery.status == "new"

    saved = db_session.query(Discovery).filter_by(
        topic_key="wikipedia:en:12345"
    ).first()

    assert saved is not None

    resources = db_session.query(DiscoveryResource).filter_by(
        discovery_id=discovery.id
    ).all()

    assert len(resources) == 1
    assert resources[0].source_name == "Wikipedia"


def test_discovery_contains_reading_time(db_session):
    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    discovery = generate_random_discovery(
        db_session,
        wikipedia,
        "history",
    )

    assert discovery.estimated_minutes >= 1


def test_existing_discovery_is_not_repeated(db_session):
    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    generate_random_discovery(
        db_session,
        wikipedia,
        "history",
    )

    with pytest.raises(DiscoveryUnavailable):
        generate_random_discovery(
            db_session,
            wikipedia,
            "history",
        )

    assert db_session.query(Discovery).count() == 1


def test_wildcard_uses_random_articles(db_session):
    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    discovery = generate_random_discovery(
        db_session,
        wikipedia,
        "wildcard",
    )

    assert wikipedia.random_calls == 1
    assert wikipedia.search_calls == 0
    assert discovery.category.slug == "wildcard"


def test_unknown_category_is_rejected(db_session):
    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    with pytest.raises(CategoryNotFound):
        generate_random_discovery(
            db_session,
            wikipedia,
            "unknown-category",
        )

def create_wikidata_entity(
    entity_id="Q179924",
    title="bioluminescence",
    description="Production of light by living organisms.",
    wikipedia_url="https://en.wikipedia.org/wiki/Bioluminescence",
):
    return {
        "entity_id": entity_id,
        "title": title,
        "description": description,
        "instance_of": ["Q2996394"],
        "wikipedia_title": title,
        "wikipedia_url": wikipedia_url,
        "entity_url": (
            f"https://www.wikidata.org/wiki/{entity_id}"
        ),
    }


class FakeWikidataClient:

    def __init__(self, entity=None):
        self.entity = entity
        self.search_calls = []
        self.detail_calls = []

    def search_entities(self, query, language="en", limit=5):
        self.search_calls.append(query)

        if self.entity is None:
            return []

        return [
            {"entity_id": self.entity["entity_id"]}
        ]

    def get_entity_details(self, entity_ids, language="en"):
        self.detail_calls.append(entity_ids)

        if (
            self.entity is not None
            and self.entity["entity_id"] in entity_ids
        ):
            return [self.entity]

        return []


def force_wikidata_first(monkeypatch):
    """Make engine integration tests deterministic."""

    def reorder_sources(sources):
        sources.sort(
            key=lambda source: (
                0 if source == "wikidata" else 1
            )
        )

    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        reorder_sources,
    )


def test_wikidata_discovery_is_created_and_saved(
    db_session,
    monkeypatch,
):
    force_wikidata_first(monkeypatch)

    entity = create_wikidata_entity()
    wikidata = FakeWikidataClient(entity=entity)

    wikipedia = FakeWikipediaClient(pages=[])

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="history",
        wikidata=wikidata,
    )

    assert discovery.title == "bioluminescence"
    assert discovery.category.slug == "history"
    assert discovery.content_type == "read"

    saved = db_session.query(Discovery).filter_by(
        topic_key="wikidata:Q179924"
    ).first()

    assert saved is not None

    resources = db_session.query(DiscoveryResource).filter_by(
        discovery_id=discovery.id
    ).all()

    assert len(resources) == 1
    assert resources[0].source_name == "Wikipedia"
    assert (
        resources[0].url
        == "https://en.wikipedia.org/wiki/Bioluminescence"
    )

    assert len(wikidata.search_calls) == 1
    assert len(wikidata.detail_calls) == 1

    assert wikipedia.search_calls == 0


def test_wikidata_can_generate_a_wildcard_discovery(
    db_session,
    monkeypatch,
):
    force_wikidata_first(monkeypatch)

    entity = create_wikidata_entity()
    wikidata = FakeWikidataClient(entity=entity)

    wikipedia = FakeWikipediaClient(pages=[])

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="wildcard",
        wikidata=wikidata,
    )

    assert discovery.title == "bioluminescence"
    assert discovery.category.slug == "wildcard"
    assert discovery.topic_key == "wikidata:Q179924"


def test_engine_falls_back_to_wikipedia_when_wikidata_finds_nothing(
    db_session,
    monkeypatch,
):
    force_wikidata_first(monkeypatch)

    wikidata = FakeWikidataClient(entity=None)

    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="history",
        wikidata=wikidata,
    )

    assert discovery.title == "Kintsugi"
    assert discovery.topic_key == "wikipedia:en:12345"
    assert discovery.category.slug == "history"

    assert len(wikidata.search_calls) == 5
    assert wikipedia.search_calls == 1

def create_youtube_video():
    return {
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
        "topic_key": "youtube:abc123XYZ_1",
        "source": "youtube",
    }


class FakeYouTubeClient:

    def __init__(self, videos=None):
        self.videos = videos or []
        self.search_calls = []

    def search_videos(self, query, limit=5):
        self.search_calls.append(query)
        return self.videos


def force_youtube_first(monkeypatch):
    def reorder_sources(sources):
        sources.sort(
            key=lambda source: (
                0 if source == "youtube" else 1
            )
        )

    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        reorder_sources,
    )


def test_youtube_discovery_is_created_and_saved(
    db_session,
    monkeypatch,
):
    force_youtube_first(monkeypatch)

    youtube = FakeYouTubeClient(
        videos=[create_youtube_video()]
    )

    wikipedia = FakeWikipediaClient(pages=[])

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="history",
        youtube=youtube,
    )

    assert discovery.title == "Amazing Science Documentary"
    assert discovery.category.slug == "history"
    assert discovery.content_type == "watch"
    assert discovery.status == "new"
    assert discovery.estimated_minutes is None

    saved = db_session.query(Discovery).filter_by(
        topic_key="youtube:abc123XYZ_1"
    ).first()

    assert saved is not None

    resources = db_session.query(DiscoveryResource).filter_by(
        discovery_id=discovery.id
    ).all()

    assert len(resources) == 1
    assert resources[0].resource_type == "watch"
    assert resources[0].source_name == "YouTube"

    assert (
        resources[0].url
        == "https://www.youtube.com/watch?v=abc123XYZ_1"
    )


def test_engine_falls_back_to_wikipedia_when_youtube_finds_nothing(
    db_session,
    monkeypatch,
):
    force_youtube_first(monkeypatch)

    youtube = FakeYouTubeClient(videos=[])

    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="history",
        youtube=youtube,
    )

    assert discovery.title == "Kintsugi"
    assert discovery.content_type == "read"
    assert discovery.topic_key == "wikipedia:en:12345"

    assert len(youtube.search_calls) == 4
    assert wikipedia.search_calls == 1

def create_open_library_book():
    return {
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


def force_open_library_first(monkeypatch):
    def reorder_sources(sources):
        sources.sort(
            key=lambda source: (
                0 if source == "openlibrary" else 1
            )
        )

    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        reorder_sources,
    )


def test_open_library_discovery_is_created_and_saved(
    db_session,
    monkeypatch,
):
    force_open_library_first(monkeypatch)

    book = create_open_library_book()

    monkeypatch.setattr(
        "backend.app.discovery.engine.find_literature_book",
        lambda open_library, existing_topic_keys: book,
    )

    wikipedia = FakeWikipediaClient(pages=[])

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="wildcard",
        open_library=object(),
    )

    assert discovery.title == "Alice's Adventures in Wonderland"
    assert discovery.category.slug == "wildcard"
    assert discovery.content_type == "read"

    assert discovery.topic_key == "openlibrary:OL123W"

    assert "Classic" in discovery.introduction
    assert "1865" in discovery.introduction
    assert "Read online" in discovery.introduction

    resources = db_session.query(DiscoveryResource).filter_by(
        discovery_id=discovery.id
    ).all()

    assert len(resources) == 1
    assert resources[0].resource_type == "read"
    assert resources[0].source_name == "Open Library"

    assert (
        resources[0].url
        == "https://openlibrary.org/works/OL123W"
    )


def test_engine_falls_back_to_wikipedia_when_open_library_finds_nothing(
    db_session,
    monkeypatch,
):
    force_open_library_first(monkeypatch)

    def no_book_found(open_library, existing_topic_keys):
        from backend.app.discovery.literature import LiteratureUnavailable

        raise LiteratureUnavailable(
            "No suitable book was found."
        )

    monkeypatch.setattr(
        "backend.app.discovery.engine.find_literature_book",
        no_book_found,
    )

    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="wildcard",
        open_library=object(),
    )

    assert discovery.title == "Kintsugi"
    assert discovery.content_type == "read"
    assert discovery.topic_key == "wikipedia:en:12345"

def force_activity_first(monkeypatch):
    """Make activity selection deterministic in engine tests."""

    def reorder_sources(sources):
        sources.sort(
            key=lambda source: (
                0 if source == "activity" else 1
            )
        )

    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        reorder_sources,
    )


def test_curated_activity_is_created_and_saved(
    db_session,
    monkeypatch,
):
    force_activity_first(monkeypatch)

    wikipedia = FakeWikipediaClient(pages=[])

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="history",
        include_activities=True,
    )

    assert discovery.category.slug == "history"
    assert discovery.content_type == "do"
    assert discovery.status == "new"
    assert discovery.estimated_minutes > 0

    assert discovery.topic_key.startswith("activity:")

    saved = db_session.query(Discovery).filter_by(
        topic_key=discovery.topic_key
    ).first()

    assert saved is not None

    resources = db_session.query(DiscoveryResource).filter_by(
        discovery_id=discovery.id
    ).all()

    assert len(resources) == 1

    resource = resources[0]

    assert resource.resource_type == "activity"
    assert resource.source_name == "Curio"
    assert resource.url is None
    assert "Materials:" in resource.description
    assert "Instructions:" in resource.description


def test_engine_falls_back_when_category_activities_are_exhausted(
    db_session,
    monkeypatch,
):
    from backend.app.discovery.activities import CURATED_ACTIVITIES

    force_activity_first(monkeypatch)

    history = db_session.query(Category).filter_by(
        slug="history"
    ).first()

    for activity in CURATED_ACTIVITIES:
        if activity["category"] == "history":
            db_session.add(
                Discovery(
                    category_id=history.id,
                    title=activity["title"],
                    topic_key=f"activity:{activity['id']}",
                    content_type="do",
                    introduction=activity["introduction"],
                    estimated_minutes=activity["estimated_minutes"],
                    status="new",
                    is_saved=False,
                    is_daily=False,
                )
            )

    db_session.commit()

    wikipedia = FakeWikipediaClient(
        pages=[create_article()]
    )

    discovery = generate_random_discovery(
        db=db_session,
        wikipedia=wikipedia,
        category_slug="history",
        include_activities=True,
    )

    assert discovery.title == "Kintsugi"
    assert discovery.topic_key == "wikipedia:en:12345"
    assert discovery.content_type == "read"