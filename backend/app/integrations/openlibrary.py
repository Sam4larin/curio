"""Low-volume client for book discovery through the Open Library Search API."""

from __future__ import annotations

from copy import deepcopy
import os
import re
import time
from typing import Any

import httpx


OPEN_LIBRARY_SEARCH_URL = "https://openlibrary.org/search.json"
OPEN_LIBRARY_MAX_RESULTS = 20
OPEN_LIBRARY_CACHE_TTL_SECONDS = 900
OPEN_LIBRARY_FIELDS = ",".join(
    [
        "key",
        "title",
        "author_name",
        "first_publish_year",
        "language",
        "subject",
        "first_sentence",
        "edition_count",
        "ia",
        "public_scan_b",
        "has_fulltext",
        "cover_i",
        "availability",
    ]
)


class OpenLibraryAPIError(Exception):
    """Raised when Open Library cannot return usable book data."""


class OpenLibraryClient:
    """Search Open Library and normalize results into Curio's book format."""

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
        contact_email: str | None = None,
    ) -> None:
        contact = (contact_email or os.getenv("OPEN_LIBRARY_CONTACT_EMAIL", "")).strip()
        user_agent = "Curio/0.5"
        if contact:
            user_agent = f"{user_agent} ({contact})"
        else:
            user_agent = f"{user_agent} (personal discovery project)"

        self.client = httpx.Client(
            timeout=httpx.Timeout(
                connect=10.0,
                read=25.0,
                write=10.0,
                pool=10.0,
            ),
            headers={
                "User-Agent": user_agent,
                "Accept": "application/json",
            },
            transport=transport,
        )
        self._cache: dict[tuple[str, str, int], tuple[float, list[dict[str, Any]]]] = {}

    def __enter__(self) -> "OpenLibraryClient":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def close(self) -> None:
        self.client.close()

    @staticmethod
    def _normalise_book(book: dict[str, Any]) -> dict[str, Any]:
        """Convert one Open Library work search result into Curio's format."""
        raw_key = str(book.get("key", "")).strip()
        work_id = raw_key.rstrip("/").rsplit("/", 1)[-1]
        if not re.fullmatch(r"OL\d+W", work_id):
            work_id = ""

        raw_year = book.get("first_publish_year")
        try:
            publication_year = int(raw_year) if raw_year is not None else None
        except (TypeError, ValueError):
            publication_year = None

        raw_languages = book.get("language") or []
        languages = [
            str(language).strip().lower()
            for language in raw_languages
            if str(language).strip()
        ] if isinstance(raw_languages, list) else []

        raw_authors = book.get("author_name") or []

        authors = []

        if isinstance(raw_authors, list):
            for author in raw_authors:
                if isinstance(author, str) and author.strip():
                    authors.append(author.strip())
                    break

        raw_subjects = book.get("subject") or []
        subjects = [str(subject).strip() for subject in raw_subjects if str(subject).strip()]

        raw_first_sentence = book.get("first_sentence")
        if isinstance(raw_first_sentence, list):
            summary = str(raw_first_sentence[0]).strip() if raw_first_sentence else ""
        elif isinstance(raw_first_sentence, str):
            summary = raw_first_sentence.strip()
        else:
            summary = ""

        availability = book.get("availability")
        if not isinstance(availability, dict):
            availability = {}

        availability_status = str(availability.get("status", "")).lower()
        if availability.get("is_readable") is True or availability_status == "open":
            access_type = "Read online"
        elif availability.get("is_lendable") is True or availability_status == "borrow_available":
            access_type = "Borrow"
        elif availability.get("is_previewable") is True:
            access_type = "Preview"
        else:
            access_type = "Catalogue only"

        cover_id = book.get("cover_i")
        cover_url = (
            f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg?default=false"
            if isinstance(cover_id, int) and cover_id > 0
            else None
        )

        return {
            "book_id": work_id or None,
            "openlibrary_id": work_id or None,
            "topic_key": f"openlibrary:{work_id}" if work_id else None,
            "title": str(book.get("title", "")).strip(),
            "authors": authors,
            "summary": summary,
            "subjects": subjects,
            "languages": languages,
            "publication_year": publication_year,
            "era_label": (
                "Unknown"
                if publication_year is None
                else "Classic" if publication_year < 1950 else "Modern"
            ),
            "access_type": access_type,
            "has_readable_text": access_type == "Read online",
            "has_fulltext": bool(book.get("has_fulltext", False)),
            "public_scan": bool(book.get("public_scan_b", False)),
            "availability": availability,
            "edition_count": book.get("edition_count"),
            "internet_archive_ids": book.get("ia") or [],
            "cover_url": cover_url,
            "landing_url": (
                f"https://openlibrary.org/works/{work_id}" if work_id else None
            ),
            "source": "openlibrary",
        }

    def search_books(
        self,
        topic: str,
        language: str = "en",
        limit: int = OPEN_LIBRARY_MAX_RESULTS,
    ) -> list[dict[str, Any]]:
        """Search English-language book works for a topic.

        Open Library's ``lang`` parameter only influences language preference,
        so the query also includes ``language:eng`` to filter to English editions.
        """
        if not isinstance(topic, str) or not topic.strip():
            raise OpenLibraryAPIError("A book search topic is required.")

        safe_limit = min(max(int(limit), 1), OPEN_LIBRARY_MAX_RESULTS)
        language_code = "eng" if language.strip().lower() in {"en", "eng"} else language.strip().lower()
        subject_key = re.sub(r"[^a-z0-9]+", "_", topic.strip().casefold()).strip("_")
        if not subject_key:
            raise OpenLibraryAPIError("A valid book subject is required.")

        # subject_key searches for an exact, normalized catalogue subject.
        # This avoids broad full-text matches that only mention the topic.
        query = f"subject_key:{subject_key} AND language:{language_code}"
        cache_key = (query, language.strip().lower(), safe_limit)

        cached = self._cache.get(cache_key)
        if cached and time.monotonic() - cached[0] < OPEN_LIBRARY_CACHE_TTL_SECONDS:
            return deepcopy(cached[1])

        params = {
            "q": query,
            "lang": "en" if language_code == "eng" else language_code,
            "fields": OPEN_LIBRARY_FIELDS,
            "limit": safe_limit,
        }

        try:
            response = self.client.get(OPEN_LIBRARY_SEARCH_URL, params=params)
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as exc:
            raise OpenLibraryAPIError(
                "Open Library request timed out. Please try again."
            ) from exc
        except httpx.HTTPError as exc:
            raise OpenLibraryAPIError(
                "Unable to connect to Open Library. Check your internet connection."
            ) from exc
        except ValueError as exc:
            raise OpenLibraryAPIError(
                "Open Library returned an invalid response."
            ) from exc

        if not isinstance(payload, dict):
            raise OpenLibraryAPIError("Open Library returned an invalid response.")

        results = payload.get("docs", [])
        if not isinstance(results, list):
            raise OpenLibraryAPIError("Open Library returned an invalid book catalogue.")

        books = [
            self._normalise_book(book)
            for book in results[:safe_limit]
            if isinstance(book, dict)
        ]
        self._cache[cache_key] = (time.monotonic(), deepcopy(books))
        return books
