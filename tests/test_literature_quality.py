from backend.app.discovery.literature_quality import (
    classify_book_era,
    filter_literature_candidates,
    is_usable_book,
)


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


def test_valid_classic_book_passes_quality_filter():
    assert is_usable_book(create_valid_book()) is True


def test_modern_book_with_preview_only_access_is_kept():
    book = create_valid_book()
    book.update(
        {
            "book_id": "OL27589863W",
            "title": "Fairy Tale",
            "publication_year": 2022,
            "era_label": "Modern",
            "access_type": "Preview",
            "has_readable_text": False,
            "topic_key": "openlibrary:OL27589863W",
            "landing_url": "https://openlibrary.org/works/OL27589863W",
        }
    )

    assert is_usable_book(book) is True


def test_catalogue_only_book_is_not_rejected_for_access_status():
    book = create_valid_book()
    book["access_type"] = "Catalogue only"
    book["has_readable_text"] = False

    assert is_usable_book(book) is True


def test_invalid_work_id_is_rejected():
    book = create_valid_book()
    book["book_id"] = "11"

    assert is_usable_book(book) is False


def test_invalid_landing_url_is_rejected():
    book = create_valid_book()
    book["landing_url"] = "https://example.com/book"

    assert is_usable_book(book) is False


def test_non_english_book_is_rejected():
    book = create_valid_book()
    book["languages"] = ["fre"]

    assert is_usable_book(book) is False


def test_classic_modern_and_unknown_labels():
    assert classify_book_era(1949) == "Classic"
    assert classify_book_era(1950) == "Modern"
    assert classify_book_era(2022) == "Modern"
    assert classify_book_era(None) == "Unknown"


def test_previously_discovered_book_is_removed():
    results = filter_literature_candidates(
        [create_valid_book()],
        existing_topic_keys={"openlibrary:OL16249171W"},
    )

    assert results == []
