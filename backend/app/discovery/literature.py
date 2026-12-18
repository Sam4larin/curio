"""Select a varied English-language book discovery from Open Library."""

import random

from ..integrations.openlibrary import OpenLibraryClient
from .catalogue import OPEN_LIBRARY_BOOK_QUERIES
from .literature_quality import filter_literature_candidates


class LiteratureUnavailable(Exception):
    """Raised when no suitable new book is available from the catalogue."""


def find_literature_book(
    open_library: OpenLibraryClient,
    existing_topic_keys: set[str] | None = None,
) -> dict:
    """Return one random, usable book from a randomly selected subject.

    A single search request is made per discovery to keep API usage low.
    The Open Library subject filter narrows results to works carrying the
    selected catalogue subject. Results are randomized within that subject,
    then Curio selects one candidate from the returned records.
    """
    existing_topic_keys = existing_topic_keys or set()
    topics = OPEN_LIBRARY_BOOK_QUERIES["literature"]
    topic = random.choice(topics)

    books = open_library.search_books(
        topic=topic,
        language="en",
        limit=20,
    )
    candidates = filter_literature_candidates(books, existing_topic_keys)

    if candidates:
        return random.choice(candidates)

    raise LiteratureUnavailable("No suitable new books were found for this search.")
