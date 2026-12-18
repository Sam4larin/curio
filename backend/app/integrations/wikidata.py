import os
import re
from typing import Any
from urllib.parse import quote

import httpx


WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"


class WikidataAPIError(Exception):
    """Raised when Wikidata cannot return usable entity data."""


class WikidataClient:
    """Client for searching Wikidata entities."""

    def __init__(
        self,
        contact_url: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        contact_url = (
            contact_url or os.getenv("CURIO_CONTACT_URL", "")
        ).strip()

        if not contact_url.startswith(("https://", "http://")):
            raise ValueError(
                "A valid Curio contact URL is required. "
                "Set CURIO_CONTACT_URL in your environment."
            )

        user_agent = (
            f"Curio/0.5 ({contact_url}) "
            f"httpx/{httpx.__version__}"
        )

        self.client = httpx.Client(
            timeout=httpx.Timeout(
                connect=15.0,
                read=30.0,
                write=15.0,
                pool=15.0,
            ),
            headers={
                "User-Agent": user_agent,
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
            },
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        self.client.close()

    @staticmethod
    def _normalise_entity(
        entity: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Convert a Wikidata search result into Curio's format."""

        entity_id = str(entity.get("id", "")).strip()
        title = str(entity.get("label", "")).strip()
        description = str(entity.get("description", "")).strip()

        if not re.fullmatch(r"Q\d+", entity_id):
            return None

        if not title:
            return None

        return {
            "entity_id": entity_id,
            "title": title,
            "description": description,
            "entity_url": (
                f"https://www.wikidata.org/wiki/{entity_id}"
            ),
        }

    def search_entities(
        self,
        query: str,
        language: str = "en",
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Search Wikidata for entities matching a topic."""

        if not query or not query.strip():
            raise WikidataAPIError(
                "A search topic is required."
            )

        if not language or not language.strip():
            raise WikidataAPIError(
                "A search language is required."
            )

        safe_limit = min(max(int(limit), 1), 20)

        params = {
            "action": "wbsearchentities",
            "search": query.strip(),
            "language": language.strip(),
            "uselang": language.strip(),
            "type": "item",
            "limit": safe_limit,
            "format": "json",
        }

        try:
            response = self.client.get(
                WIKIDATA_API_URL,
                params=params,
            )

            response.raise_for_status()
            payload = response.json()

        except httpx.TimeoutException as exc:
            raise WikidataAPIError(
                "Wikidata request timed out. Please try again."
            ) from exc

        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            retry_after = exc.response.headers.get("Retry-After")

            message = f"Wikidata returned HTTP {status}."

            if retry_after:
                message += f" Retry after {retry_after} seconds."

            raise WikidataAPIError(message) from exc

        except httpx.HTTPError as exc:
            raise WikidataAPIError(
                "Unable to connect to Wikidata. "
                "Check your internet connection."
            ) from exc

        except ValueError as exc:
            raise WikidataAPIError(
                "Wikidata returned an invalid JSON response."
            ) from exc

        if not isinstance(payload, dict):
            raise WikidataAPIError(
                "Wikidata returned an invalid response."
            )

        results = payload.get("search")

        if not isinstance(results, list):
            raise WikidataAPIError(
                "Wikidata returned an invalid entity catalogue."
            )

        entities = []

        for result in results:
            if not isinstance(result, dict):
                continue

            entity = self._normalise_entity(result)

            if entity:
                entities.append(entity)

        return entities

    def get_entity_details(
        self,
        entity_ids: list[str],
        language: str = "en",
    ) -> list[dict[str, Any]]:
        """Retrieve entity types and Wikipedia links in one request."""

        if not language or not language.strip():
            raise WikidataAPIError(
                "A language is required."
            )

        valid_ids = list(
            dict.fromkeys(
                entity_id
                for entity_id in entity_ids
                if isinstance(entity_id, str)
                and re.fullmatch(r"Q\d+", entity_id)
            )
        )

        # Wikidata supports batches of up to 50 entities.
        valid_ids = valid_ids[:50]

        if not valid_ids:
            return []

        language = language.strip()

        params = {
            "action": "wbgetentities",
            "ids": "|".join(valid_ids),
            "props": "labels|descriptions|claims|sitelinks",
            "languages": language,
            "sitefilter": f"{language}wiki",
            "format": "json",
        }

        try:
            response = self.client.get(
                WIKIDATA_API_URL,
                params=params,
            )

            response.raise_for_status()
            payload = response.json()

        except httpx.TimeoutException as exc:
            raise WikidataAPIError(
                "Wikidata entity details request timed out."
            ) from exc

        except httpx.HTTPError as exc:
            raise WikidataAPIError(
                "Unable to retrieve Wikidata entity details."
            ) from exc

        except ValueError as exc:
            raise WikidataAPIError(
                "Wikidata returned an invalid JSON response."
            ) from exc

        if not isinstance(payload, dict):
            raise WikidataAPIError(
                "Wikidata returned an invalid entity response."
            )

        if payload.get("error"):
            raise WikidataAPIError(
                "Wikidata could not retrieve the requested entities."
            )

        raw_entities = payload.get("entities")

        if not isinstance(raw_entities, dict):
            raise WikidataAPIError(
                "Wikidata returned invalid entity details."
            )

        entities = []

        for entity_id in valid_ids:
            entity = raw_entities.get(entity_id)

            if not isinstance(entity, dict):
                continue

            labels = entity.get("labels") or {}
            descriptions = entity.get("descriptions") or {}

            if not isinstance(labels, dict):
                labels = {}

            if not isinstance(descriptions, dict):
                descriptions = {}

            title = labels.get(language, {}).get("value", "")
            description = descriptions.get(
                language, {}
            ).get("value", "")

            # Extract the entity's "instance of" (P31) types.
            claims = entity.get("claims") or {}

            if not isinstance(claims, dict):
                claims = {}

            instance_claims = claims.get("P31") or []

            instance_of = []

            for statement in instance_claims:
                mainsnak = statement.get("mainsnak") or {}

                if mainsnak.get("snaktype") != "value":
                    continue

                datavalue = mainsnak.get("datavalue") or {}
                value = datavalue.get("value") or {}

                type_id = value.get("id")

                if (
                    isinstance(type_id, str)
                    and re.fullmatch(r"Q\d+", type_id)
                    and type_id not in instance_of
                ):
                    instance_of.append(type_id)

            # Retrieve the corresponding Wikipedia article.
            sitelinks = entity.get("sitelinks") or {}

            if not isinstance(sitelinks, dict):
                sitelinks = {}

            wikipedia_entry = sitelinks.get(
                f"{language}wiki"
            ) or {}

            wikipedia_title = wikipedia_entry.get("title")

            wikipedia_url = None

            if (
                isinstance(wikipedia_title, str)
                and wikipedia_title.strip()
            ):
                article_path = quote(
                    wikipedia_title.replace(" ", "_"),
                    safe="()_",
                )

                wikipedia_url = (
                    f"https://{language}.wikipedia.org/wiki/"
                    f"{article_path}"
                )

            entities.append(
                {
                    "entity_id": entity_id,
                    "title": title,
                    "description": description,
                    "instance_of": instance_of,
                    "wikipedia_title": wikipedia_title,
                    "wikipedia_url": wikipedia_url,
                    "entity_url": (
                        f"https://www.wikidata.org/wiki/{entity_id}"
                    ),
                }
            )

        return entities