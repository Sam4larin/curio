import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.models import (
    Category,
    Discovery,
    DiscoveryResource,
    UserPreferences,
)
from backend.app.seed import seed_initial_data


@pytest.fixture
def db_session(tmp_path):
    """Create an isolated temporary database for testing."""

    database_path = tmp_path / "test_curio.db"

    test_engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    Base.metadata.create_all(bind=test_engine)

    TestSession = sessionmaker(
        bind=test_engine,
        autoflush=False,
        autocommit=False,
    )

    db = TestSession()

    try:
        yield db
    finally:
        db.close()
        test_engine.dispose()


def test_initial_categories_are_seeded(db_session):
    seed_initial_data(db_session)

    categories = db_session.query(Category).all()

    assert len(categories) == 12
    assert db_session.query(Category).filter_by(
        slug="history"
    ).first() is not None


def test_seeding_does_not_create_duplicates(db_session):
    seed_initial_data(db_session)
    seed_initial_data(db_session)

    assert db_session.query(Category).count() == 12
    assert db_session.query(UserPreferences).count() == 1


def test_discovery_can_have_multiple_resources(db_session):
    seed_initial_data(db_session)

    category = db_session.query(Category).filter_by(
        slug="history"
    ).one()

    discovery = Discovery(
        category=category,
        title="The History of Ancient Egypt",
        topic_key="example:ancient-egypt",
        content_type="mixed",
        introduction="Explore the history of ancient Egypt.",
        why_interesting="Discover how this civilisation developed.",
        estimated_minutes=10,
    )

    discovery.resources.append(
        DiscoveryResource(
            resource_type="read",
            title="Read the overview",
            url="https://en.wikipedia.org/wiki/Ancient_Egypt",
            source_name="Wikipedia",
        )
    )

    discovery.resources.append(
        DiscoveryResource(
            resource_type="activity",
            title="Find ancient Egypt on a map",
            description="Locate the Nile River and ancient Egyptian sites.",
        )
    )

    db_session.add(discovery)
    db_session.commit()

    saved_discovery = db_session.query(Discovery).filter_by(
        topic_key="example:ancient-egypt"
    ).one()

    assert len(saved_discovery.resources) == 2
    assert saved_discovery.category.slug == "history"


def test_preferences_can_store_selected_categories(db_session):
    seed_initial_data(db_session)

    preferences = db_session.get(UserPreferences, 1)

    category = db_session.query(Category).filter_by(
        slug="science"
    ).one()

    preferences.selected_categories.append(category)
    db_session.commit()
    db_session.expire_all()

    saved_preferences = db_session.get(UserPreferences, 1)

    assert any(
        item.slug == "science"
        for item in saved_preferences.selected_categories
    )