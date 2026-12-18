from collections.abc import Sequence


CLASSIC_CUTOFF_YEAR = 1950


def classify_book_era(publication_year: int | None) -> str:
    if not isinstance(publication_year, int):
        return "Unknown"
    return "Classic" if publication_year < CLASSIC_CUTOFF_YEAR else "Modern"


def is_usable_book(book: dict) -> bool:
    """Validate a catalogue entry without excluding books for access restrictions."""
    book_id = str(book.get("book_id", "")).strip()
    title = str(book.get("title", "")).strip()
    landing_url = str(book.get("landing_url", "")).strip()
    languages = book.get("languages") or []

    if not book_id.startswith("OL") or not book_id.endswith("W"):
        return False
    if not title:
        return False
    if not landing_url.startswith("https://openlibrary.org/works/"):
        return False
    if not isinstance(languages, list) or "eng" not in languages:
        return False

    return True


def filter_literature_candidates(
    books: Sequence[dict],
    existing_topic_keys: set[str] | None = None,
) -> list[dict]:
    """Remove invalid and previously discovered Open Library works."""
    existing_topic_keys = existing_topic_keys or set()
    eligible: list[dict] = []

    for book in books:
        if not isinstance(book, dict) or not is_usable_book(book):
            continue

        topic_key = book.get("topic_key") or f"openlibrary:{book['book_id']}"
        if topic_key in existing_topic_keys:
            continue

        normalized = dict(book)
        normalized["topic_key"] = topic_key
        normalized["era_label"] = classify_book_era(normalized.get("publication_year"))
        eligible.append(normalized)

    return eligible
