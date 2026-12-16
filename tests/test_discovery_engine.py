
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
