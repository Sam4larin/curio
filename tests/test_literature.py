import pytest

from backend.app.discovery.catalogue import OPEN_LIBRARY_BOOK_QUERIES
from backend.app.discovery.literature import LiteratureUnavailable, find_literature_book


def create_valid_book():
    return {
        "book_id": "OL16249171W",
        "title": "Hans Andersen's Fairy Tales",
        "authors": ["Hans Christian Andersen"],
        "languages": ["eng"],
        "publication_year": 1846,
        "era_label": "Classic",
        "access_type": "Read online",
        "topic_key": "openlibrary:OL16249171W",
        "landing_url": "https://openlibrary.org/works/OL16249171W",
    }


class FakeOpenLibraryClient:
    def __init__(self, books=None):
        self.books = books or []
        self.search_calls = []

    def search_books(self, topic, language="en", limit=20):
        self.search_calls.append((topic, language, limit))
        return self.books


def test_literature_selector_returns_valid_book():
    client = FakeOpenLibraryClient(books=[create_valid_book()])

    result = find_literature_book(client)

    assert result["book_id"] == "OL16249171W"
    assert result["title"] == "Hans Andersen's Fairy Tales"
    assert len(client.search_calls) == 1
    assert client.search_calls[0][0] in OPEN_LIBRARY_BOOK_QUERIES["literature"]
    assert client.search_calls[0][1] == "en"


def test_literature_selector_excludes_seen_books():
    client = FakeOpenLibraryClient(books=[create_valid_book()])

    with pytest.raises(LiteratureUnavailable):
        find_literature_book(
            client,
            existing_topic_keys={"openlibrary:OL16249171W"},
        )

    assert len(client.search_calls) == 1


def test_literature_selector_handles_no_suitable_books():
    client = FakeOpenLibraryClient(books=[])

    with pytest.raises(LiteratureUnavailable):
        find_literature_book(client)

    assert len(client.search_calls) == 1
