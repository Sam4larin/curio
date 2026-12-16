import os

from dotenv import load_dotenv

load_dotenv()

import httpx

from typing import Any
from urllib.parse import quote


WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"

WIKIPEDIA_CONTACT = os.getenv(
    "CURIO_CONTACT",
    "contact-not-configured",
)

USER_AGENT = (
    f"Curio/0.4 "
    f"(personal discovery project; {WIKIPEDIA_CONTACT})"
)


class WikipediaAPIError(Exception):
    """Raised when Wikipedia cannot return usable data."""


class WikipediaClient:
    """Client for retrieving articles from English Wikipedia."""

    def __init__(
        self,
        transport: httpx.BaseTransport | None = None,
    ):
        self.client = httpx.Client(
            timeout=httpx.Timeout(15.0),
            headers={
                "User-Agent": USER_AGENT,
            },
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        self.client.close()

    def _fetch_pages(
        self,
        params: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Execute a Wikipedia API query and normalise its pages."""

        try:
            response = self.client.get(
                WIKIPEDIA_API_URL,
                params=params,
            )

            response.raise_for_status()
            payload = response.json()

        except (httpx.HTTPError, ValueError) as exc:
            raise WikipediaAPIError(
                "Unable to retrieve data from Wikipedia."
            ) from exc

        if "error" in payload:
            raise WikipediaAPIError(
                "Wikipedia returned an API error."
            )

        raw_pages = payload.get("query", {}).get("pages", [])

        if isinstance(raw_pages, dict):
            raw_pages = list(raw_pages.values())

        return [
            self._normalise_page(page)
            for page in raw_pages
            if isinstance(page, dict)
        ]

    @staticmethod
    def _normalise_page(
        page: dict[str, Any],
    ) -> dict[str, Any]:
        """Convert Wikipedia's response into Curio's page format."""

        title = str(page.get("title", "")).strip()

        extract = str(page.get("extract", "")).strip()

        page_id = page.get("pageid")

        pageprops = page.get("pageprops") or {}

        thumbnail_data = page.get("thumbnail") or {}

        url = page.get("fullurl")

        if not url and title:
            safe_title = quote(
                title.replace(" ", "_"),
                safe="()'",
            )

            url = f"https://en.wikipedia.org/wiki/{safe_title}"

        return {
            "page_id": page_id,
            "namespace": page.get("ns", 0),
            "title": title,
            "extract": extract,
            "url": url,
            "thumbnail": thumbnail_data.get("source"),
            "word_count": len(extract.split()),
            "is_disambiguation": (
                "disambiguation" in pageprops
            ),
        }

    def search_articles(
        self,
        query: str,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Search Wikipedia and retrieve article information."""

        params = {
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 0,
            "gsrlimit": min(max(limit, 1), 20),
            "prop": "extracts|info|pageimages|pageprops",
            "exintro": 1,
            "explaintext": 1,
            "exchars": 2400,
            "inprop": "url",
            "piprop": "thumbnail",
            "pithumbsize": 640,
            "ppprop": "disambiguation",
            "redirects": 1,
            "format": "json",
            "formatversion": 2,
        }

        return self._fetch_pages(params)

    def random_articles(
        self,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Retrieve random Wikipedia articles."""

        params = {
            "action": "query",
            "generator": "random",
            "grnnamespace": 0,
            "grnlimit": min(max(limit, 1), 10),
            "prop": "extracts|info|pageimages|pageprops",
            "exintro": 1,
            "explaintext": 1,
            "exchars": 2400,
            "inprop": "url",
            "piprop": "thumbnail",
            "pithumbsize": 640,
            "ppprop": "disambiguation",
            "format": "json",
            "formatversion": 2,
        }

        return self._fetch_pages(params)