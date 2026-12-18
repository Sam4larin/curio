import random

from ..integrations.wikidata import WikidataClient
from .catalogue import WIKIDATA_SEARCH_QUERIES
from .wikidata_quality import filter_entity_candidates


class WikidataUnavailable(Exception):
    """Raised when no suitable new Wikidata discovery is available."""


def find_wikidata_entity(
    wikidata: WikidataClient,
    category: str,
    existing_topic_keys: set[str] | None = None,
) -> dict:
    """Find a suitable new Wikidata entity for a Curio category."""

    existing_topic_keys = existing_topic_keys or set()

    category = str(category).strip().lower()

    topics = WIKIDATA_SEARCH_QUERIES.get(category)

    if not topics:
        raise WikidataUnavailable(
            f"No Wikidata search topics are configured for '{category}'."
        )

    # Randomise search topics to keep discoveries varied.
    topic_order = random.sample(topics, k=len(topics))

    # Try up to five different search topics.
    for topic in topic_order[:5]:

        search_results = wikidata.search_entities(
            query=topic,
            language="en",
            limit=10,
        )

        if not search_results:
            continue

        entity_ids = [
            result["entity_id"]
            for result in search_results
            if result.get("entity_id")
        ]

        if not entity_ids:
            continue

        # Retrieve entity types and Wikipedia links in one batch.
        detailed_entities = wikidata.get_entity_details(
            entity_ids=entity_ids,
            language="en",
        )

        candidates = filter_entity_candidates(
            detailed_entities,
            existing_topic_keys,
        )

        if candidates:
            return random.choice(candidates)

    raise WikidataUnavailable(
        "No suitable new Wikidata discoveries were found."
    )