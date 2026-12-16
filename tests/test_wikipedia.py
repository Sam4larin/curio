
import httpx
import pytest

from backend.app.integrations.wikipedia import (
    WikipediaAPIError,
    WikipediaClient,
)


def sample_wikipedia_response():
    return {
        "query": {
            "pages": [
                {
                    "pageid": 12345,
                    "ns": 0,
                    "title": "Kintsugi",
                    "extract": (
                        "Kintsugi is the Japanese art of repairing "
                        "broken pottery with lacquer mixed with "
                        "powdered gold, silver or platinum. "
                    ) * 5,
                    "fullurl": "https://en.wikipedia.org/wiki/Kintsugi",
                    "pageprops": {},
                    "thumbnail": {
                        "source": "https://example.com/kintsugi.jpg"
                    },
                }
            ]
        }
    }


def test_search_articles_normalises_response():
    def handler(request):
        assert request.url.params["generator"] == "search"

        return httpx.Response(
            200,
            json=sample_wikipedia_response(),
        )

    transport = httpx.MockTransport(handler)

    with WikipediaClient(transport=transport) as wikipedia:
        pages = wikipedia.search_articles("Japanese art")

    assert len(pages) == 1
    assert pages[0]["page_id"] == 12345
    assert pages[0]["title"] == "Kintsugi"
    assert pages[0]["namespace"] == 0
    assert pages[0]["is_disambiguation"] is False
    assert pages[0]["word_count"] > 0
    assert pages[0]["url"].startswith("https://en.wikipedia.org/")


def test_random_articles_uses_random_generator():
    def handler(request):
        assert request.url.params["generator"] == "random"
        assert request.url.params["grnlimit"] == "10"

        return httpx.Response(
            200,
            json=sample_wikipedia_response(),
        )

    transport = httpx.MockTransport(handler)

    with WikipediaClient(transport=transport) as wikipedia:
        pages = wikipedia.random_articles(limit=50)

    assert len(pages) == 1
    assert pages[0]["title"] == "Kintsugi"


def test_disambiguation_metadata_is_detected():
    response = sample_wikipedia_response()

    response["query"]["pages"][0]["pageprops"] = {
        "disambiguation": ""
    }

    def handler(request):
        return httpx.Response(200, json=response)

    with WikipediaClient(
        transport=httpx.MockTransport(handler)
    ) as wikipedia:
        pages = wikipedia.search_articles("Kintsugi")

    assert pages[0]["is_disambiguation"] is True


def test_wikipedia_api_error_is_handled():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "error": {
                    "code": "unknown_error",
                    "info": "Simulated API error",
                }
            },
        )

    with WikipediaClient(
        transport=httpx.MockTransport(handler)
    ) as wikipedia:
        with pytest.raises(WikipediaAPIError):
            wikipedia.search_articles("test")
