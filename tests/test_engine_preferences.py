import pytest
from sqlalchemy import create_engine, inspect, text

from backend.app.database import upgrade_schema
from backend.app.discovery.engine import (
    _select_category,
    category_weights,
    generate_random_discovery,
    safe_image_url,
    youtube_thumbnail,
)
from backend.app.models import Category, UserPreferences


class Cat:
    """A minimal stand-in for Category when scoring weights."""

    def __init__(self, id, slug):
        self.id = id
        self.slug = slug


CATEGORIES = [
    Cat(1, "history"),
    Cat(2, "science"),
    Cat(3, "arts"),
    Cat(4, "wildcard"),
]


# -- randomness weights --------------------------------------------------


def test_focused_uses_only_chosen_interests():
    weights = category_weights(CATEGORIES, {"science", "arts"}, "focused")

    assert weights == [0.0, 1.0, 1.0, 0.0]


def test_focused_without_interests_uses_everything():
    assert category_weights(CATEGORIES, set(), "focused") == [1.0] * 4


def test_balanced_favours_chosen_interests_but_keeps_the_rest():
    weights = category_weights(CATEGORIES, {"history"}, "balanced")

    assert weights == [3.0, 1.0, 1.0, 1.0]
    assert min(weights) > 0


def test_adventurous_favours_the_unfamiliar_and_the_wildcard():
    weights = category_weights(CATEGORIES, {"history"}, "adventurous")

    history, science, arts, wildcard = weights

    assert science > history
    assert wildcard > science


def test_adventurous_prefers_categories_seen_less_often():
    counts = {1: 0, 2: 30}
    weights = category_weights(CATEGORIES, set(), "adventurous", counts)

    assert weights[0] > weights[1]


# -- category selection --------------------------------------------------


def test_requested_category_always_wins(curio_session_factory):
    with curio_session_factory() as db:
        preferences = db.get(UserPreferences, 1)
        preferences.randomness_level = "focused"
        preferences.selected_categories = [
            db.query(Category).filter_by(slug="science").one()
        ]
        db.commit()

        category = _select_category(db, "history", preferences)

    assert category.slug == "history"


def test_focused_selection_stays_inside_chosen_interests(
    curio_session_factory,
):
    with curio_session_factory() as db:
        preferences = db.get(UserPreferences, 1)
        preferences.randomness_level = "focused"
        preferences.selected_categories = [
            db.query(Category).filter_by(slug="science").one(),
            db.query(Category).filter_by(slug="arts").one(),
        ]
        db.commit()

        chosen = {
            _select_category(db, None, preferences).slug
            for _ in range(60)
        }

    assert chosen == {"science", "arts"}


def test_unknown_randomness_level_behaves_like_balanced(
    curio_session_factory,
):
    with curio_session_factory() as db:
        preferences = db.get(UserPreferences, 1)
        preferences.randomness_level = "something-else"

        assert _select_category(db, None, preferences).slug


def test_adventurous_selection_runs_against_the_database(
    curio_session_factory,
):
    with curio_session_factory() as db:
        preferences = db.get(UserPreferences, 1)
        preferences.randomness_level = "adventurous"

        assert _select_category(db, None, preferences).slug


# -- images ----------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://upload.wikimedia.org/wikipedia/commons/a/ab/Pyramid.jpg",
        "https://i.ytimg.com/vi/abcDEF12345/hqdefault.jpg",
        "https://covers.openlibrary.org/b/id/123-M.jpg?default=false",
    ],
)
def test_known_image_hosts_are_accepted(url):
    assert safe_image_url(url) == url


@pytest.mark.parametrize(
    "url",
    [
        None,
        "",
        "   ",
        "http://upload.wikimedia.org/a.jpg",
        "https://evil.example.com/a.jpg",
        "https://upload.wikimedia.org.evil.com/a.jpg",
        "javascript:alert(1)",
        "data:image/png;base64,AAAA",
        "//upload.wikimedia.org/a.jpg",
        "https://upload.wikimedia.org/" + "a" * 1100,
        12345,
    ],
)
def test_other_image_urls_are_rejected(url):
    assert safe_image_url(url) is None


def test_youtube_thumbnail_requires_a_valid_id():
    assert youtube_thumbnail("abcDEF12345") == (
        "https://i.ytimg.com/vi/abcDEF12345/hqdefault.jpg"
    )
    assert youtube_thumbnail("../../etc") is None
    assert youtube_thumbnail("") is None
    assert youtube_thumbnail(None) is None


def wikipedia_article(thumbnail):
    extract = (
        "Kintsugi is the Japanese art of repairing broken pottery with "
        "lacquer mixed with powdered gold. "
    ) * 8

    return {
        "page_id": 555,
        "namespace": 0,
        "title": "Kintsugi",
        "extract": extract,
        "url": "https://en.wikipedia.org/wiki/Kintsugi",
        "thumbnail": thumbnail,
        "word_count": len(extract.split()),
        "is_disambiguation": False,
    }


class FakeWikipedia:
    def __init__(self, thumbnail):
        self.article = wikipedia_article(thumbnail)

    def search_articles(self, query, limit=20):
        return [self.article]

    def random_articles(self, limit=10):
        return [self.article]


def test_wikipedia_thumbnail_is_stored(curio_session_factory):
    thumbnail = "https://upload.wikimedia.org/wikipedia/commons/k.jpg"

    with curio_session_factory() as db:
        discovery = generate_random_discovery(
            db=db,
            wikipedia=FakeWikipedia(thumbnail),
            category_slug="arts",
        )

        assert discovery.image_url == thumbnail


def test_untrusted_thumbnail_host_is_not_stored(curio_session_factory):
    with curio_session_factory() as db:
        discovery = generate_random_discovery(
            db=db,
            wikipedia=FakeWikipedia("https://tracker.example.com/pixel.jpg"),
            category_slug="arts",
        )

        assert discovery.image_url is None


def test_discovery_without_a_thumbnail_has_no_image(curio_session_factory):
    with curio_session_factory() as db:
        discovery = generate_random_discovery(
            db=db,
            wikipedia=FakeWikipedia(None),
            category_slug="arts",
        )

        assert discovery.image_url is None


class FakeYouTube:
    def search_videos(self, query, limit=5):
        return [
            {
                "video_id": "abcDEF12345",
                "title": "How tea is made",
                "description": "A short film.",
                "channel_title": "Tea Films",
                "thumbnail": None,
                "url": "https://www.youtube.com/watch?v=abcDEF12345",
            }
        ]


def test_youtube_discovery_gets_a_derived_thumbnail(
    curio_session_factory, monkeypatch
):
    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        lambda sources: sources.sort(
            key=lambda source: 0 if source == "youtube" else 1
        ),
    )

    with curio_session_factory() as db:
        discovery = generate_random_discovery(
            db=db,
            wikipedia=FakeWikipedia(None),
            youtube=FakeYouTube(),
            category_slug="food",
        )

        assert discovery.content_type == "watch"
        assert discovery.image_url == (
            "https://i.ytimg.com/vi/abcDEF12345/hqdefault.jpg"
        )


def test_book_cover_is_stored(curio_session_factory, monkeypatch):
    book = {
        "title": "Grimm's Fairy Tales",
        "topic_key": "openlibrary:OL1W",
        "landing_url": "https://openlibrary.org/works/OL1W",
        "authors": ["Brothers Grimm"],
        "publication_year": 1812,
        "era_label": "Classic",
        "access_type": "Read online",
        "summary": "Old tales.",
        "cover_url": "https://covers.openlibrary.org/b/id/9-M.jpg?default=false",
    }

    monkeypatch.setattr(
        "backend.app.discovery.engine.random.shuffle",
        lambda sources: sources.sort(
            key=lambda source: 0 if source == "open_library" else 1
        ),
    )
    monkeypatch.setattr(
        "backend.app.discovery.engine.find_literature_book",
        lambda open_library, existing_topic_keys: book,
    )

    with curio_session_factory() as db:
        discovery = generate_random_discovery(
            db=db,
            wikipedia=FakeWikipedia(None),
            open_library=object(),
            category_slug="literature",
        )

        assert discovery.image_url == book["cover_url"]


# -- daily flags -------------------------------------------------------------


def test_engine_marks_daily_discoveries(curio_session_factory):
    from datetime import date

    with curio_session_factory() as db:
        discovery = generate_random_discovery(
            db=db,
            wikipedia=FakeWikipedia(None),
            category_slug="arts",
            is_daily=True,
            scheduled_date=date(2026, 12, 20),
        )

        assert discovery.is_daily is True
        assert discovery.scheduled_date == date(2026, 12, 20)


def test_scheduled_date_is_ignored_for_normal_discoveries(
    curio_session_factory,
):
    from datetime import date

    with curio_session_factory() as db:
        discovery = generate_random_discovery(
            db=db,
            wikipedia=FakeWikipedia(None),
            category_slug="arts",
            scheduled_date=date(2026, 12, 20),
        )

        assert discovery.is_daily is False
        assert discovery.scheduled_date is None


# -- schema upgrade ----------------------------------------------------------


def test_upgrade_adds_the_image_column_and_keeps_data(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")

    with engine.begin() as connection:
        connection.execute(
            text("CREATE TABLE discoveries (id INTEGER PRIMARY KEY, title TEXT)")
        )
        connection.execute(
            text("INSERT INTO discoveries (title) VALUES ('Old discovery')")
        )

    upgrade_schema(engine)
    upgrade_schema(engine)  # running it again must be harmless

    columns = {c["name"] for c in inspect(engine).get_columns("discoveries")}

    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT title, image_url FROM discoveries")
        ).one()

    assert "image_url" in columns
    assert tuple(row) == ("Old discovery", None)

    engine.dispose()


def test_upgrade_does_nothing_for_a_database_without_tables(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")

    upgrade_schema(engine)

    assert inspect(engine).get_table_names() == []

    engine.dispose()
