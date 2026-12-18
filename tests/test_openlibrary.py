import httpx
import pytest

from backend.app.integrations.openlibrary import (
    OPEN_LIBRARY_FIELDS,
    OpenLibraryAPIError,
    OpenLibraryClient,
)


def sample_search_response():
    return {
        "num_found": 1,
        "docs": [
            {
                "key": "/works/OL16249171W",
                "title": "Hans Andersen's Fairy Tales",
                "author_name": ["Hans Christian Andersen"],
                "first_publish_year": 1846,
                "language": ["eng", "tgl", "fre"],
                "subject": ["Fairy tales", "Folklore"],
                "first_sentence": ["There was once a king..."],
                "edition_count": 12,
                "ia": ["fairytalesbyhans00andeiala"],
                "public_scan_b": True,
                "has_fulltext": True,
                "cover_i": 12345,
                "availability": {
                    "status": "open",
                    "is_readable": True,
                    "is_lendable": False,
                    "is_previewable": True,
                },
            }
        ],
    }


def test_search_books_normalises_results_and_requests_availability():
    def handler(request):
        assert request.url.params["q"] == "subject_key:fairy_tales AND language:eng"
        assert request.url.params["lang"] == "en"
        assert "availability" in request.url.params["fields"]
        assert "key,title,author_name" in request.url.params["fields"]
        assert "sort" not in request.url.params
        assert int(request.url.params["limit"]) == 20
        return httpx.Response(200, json=sample_search_response())

    with OpenLibraryClient(transport=httpx.MockTransport(handler)) as client:
        books = client.search_books("fairy tales")

    assert len(books) == 1
    book = books[0]
    assert book["book_id"] == "OL16249171W"
    assert book["title"] == "Hans Andersen's Fairy Tales"
    assert book["authors"] == ["Hans Christian Andersen"]
    assert book["publication_year"] == 1846
    assert book["era_label"] == "Classic"
    assert book["access_type"] == "Read online"
    assert book["has_readable_text"] is True
    assert book["topic_key"] == "openlibrary:OL16249171W"
    assert book["landing_url"] == "https://openlibrary.org/works/OL16249171W"


def test_search_books_normalises_subject_key():
    def handler(request):
        assert request.url.params["q"] == "subject_key:children_s_literature AND language:eng"
        return httpx.Response(200, json=sample_search_response())

    with OpenLibraryClient(transport=httpx.MockTransport(handler)) as client:
        books = client.search_books("Children's literature")

    assert len(books) == 1


def test_search_books_caps_result_limit():
    captured = {}

    def handler(request):
        captured["limit"] = request.url.params["limit"]
        return httpx.Response(200, json=sample_search_response())

    with OpenLibraryClient(transport=httpx.MockTransport(handler)) as client:
        client.search_books("folklore", limit=100)

    assert captured["limit"] == "20"


def test_search_books_uses_in_memory_cache():
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        return httpx.Response(200, json=sample_search_response())

    with OpenLibraryClient(transport=httpx.MockTransport(handler)) as client:
        first = client.search_books("fairy tales")
        second = client.search_books("fairy tales")

    assert calls["count"] == 1
    assert first == second
    assert first is not second


def test_empty_topic_is_rejected():
    with OpenLibraryClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={}))
    ) as client:
        with pytest.raises(OpenLibraryAPIError):
            client.search_books("   ")


def test_invalid_search_response_is_rejected():
    def handler(request):
        return httpx.Response(200, json={"docs": "not-a-list"})

    with OpenLibraryClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(OpenLibraryAPIError):
            client.search_books("folklore")


def test_api_failure_is_handled():
    def handler(request):
        return httpx.Response(503)

    with OpenLibraryClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(OpenLibraryAPIError):
            client.search_books("mythology")


def test_invalid_json_is_handled():
    def handler(request):
        return httpx.Response(200, content=b"not-json")

    with OpenLibraryClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(OpenLibraryAPIError):
            client.search_books("history")

def test_normalise_book_keeps_primary_author_only():
    book_data = {
        "key": "/works/OL1527356W",
        "title": "Le avventure di Pinocchio",
        "author_name": [
            "Carlo Collodi",
            "Enrico Mazzanti",
            "Gioia Fiammenghi",
            "Charles Copeland",
            "Patti Mortensen",
        ],
        "first_publish_year": 1883,
    }

    book = OpenLibraryClient._normalise_book(book_data)

    assert book["authors"] == ["Carlo Collodi"]