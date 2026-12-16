
from backend.app.discovery.quality import (
    filter_quality_candidates,
    is_quality_candidate,
)


def create_valid_page():
    extract = (
        "Kintsugi is the Japanese art of repairing broken pottery "
        "with lacquer mixed with powdered gold, silver or platinum. "
        "The technique forms part of a broader philosophy that "
        "recognises the history of an object rather than hiding it. "
        "It has influenced ceramics, design and contemporary art. "
    ) * 5

    return {
        "page_id": 12345,
        "namespace": 0,
        "title": "Kintsugi",
        "extract": extract,
        "url": "https://en.wikipedia.org/wiki/Kintsugi",
        "thumbnail": None,
        "is_disambiguation": False,
    }


def test_valid_article_passes_quality_filter():
    page = create_valid_page()

    assert is_quality_candidate(page) is True


def test_disambiguation_page_is_rejected():
    page = create_valid_page()
    page["is_disambiguation"] = True

    assert is_quality_candidate(page) is False


def test_short_article_is_rejected():
    page = create_valid_page()
    page["extract"] = "A very short article."

    assert is_quality_candidate(page) is False


def test_list_article_is_rejected():
    page = create_valid_page()
    page["title"] = "List of ancient inventions"

    assert is_quality_candidate(page) is False


def test_previously_discovered_article_is_removed():
    page = create_valid_page()

    result = filter_quality_candidates(
        [page],
        existing_topic_keys={"wikipedia:en:12345"},
    )

    assert result == []


def test_multiple_valid_candidates_are_retained():
    first = create_valid_page()

    second = create_valid_page()
    second["page_id"] = 67890
    second["title"] = "A Different Discovery"

    results = filter_quality_candidates(
        [first, second]
    )

    assert len(results) == 2
