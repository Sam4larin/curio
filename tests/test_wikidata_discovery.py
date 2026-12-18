import pytest

from backend.app.discovery.catalogue import (
    WIKIDATA_SEARCH_QUERIES,
)

from backend.app.discovery.wikidata import (
    WikidataUnavailable,
    find_wikidata_entity,
)


def create_entity(
    entity_id="Q179924",
    title="bioluminescence",
    description="Production of light by living organisms.",
    instance_of=None,
    wikipedia_url="https://en.wikipedia.org/wiki/Bioluminescence",
):
    return {
        "entity_id": entity_id,
        "title": title,
        "description": description,
        "instance_of": instance_of or ["Q2996394"],
        "wikipedia_title": title,
        "wikipedia_url": wikipedia_url,
        "entity_url": (
            f"https://www.wikidata.org/wiki/{entity_id}"
        ),
    }


class FakeWikidataClient:

    def __init__(self, search_results=None, entities=None):
        self.search_results = search_results or {}
        self.entities = entities or {}

        self.search_calls = []
        self.detail_calls = []

    def search_entities(self, query, language="en", limit=5):
        self.search_calls.append(query)

        return self.search_results.get(query, [])

    def get_entity_details(self, entity_ids, language="en"):
        self.detail_calls.append(entity_ids)

        return [
            self.entities[entity_id]
            for entity_id in entity_ids
            if entity_id in self.entities
        ]


def test_selector_returns_valid_entity(monkeypatch):
    topic = WIKIDATA_SEARCH_QUERIES["science"][0]

    entity = create_entity()

    client = FakeWikidataClient(
        search_results={
            topic: [{"entity_id": "Q179924"}]
        },
        entities={
            "Q179924": entity
        },
    )

    monkeypatch.setattr(
        "backend.app.discovery.wikidata.random.sample",
        lambda population, k: list(population),
    )

    monkeypatch.setattr(
        "backend.app.discovery.wikidata.random.choice",
        lambda candidates: candidates[0],
    )

    result = find_wikidata_entity(
        client,
        category="science",
    )

    assert result["entity_id"] == "Q179924"
    assert result["title"] == "bioluminescence"

    assert client.search_calls == [topic]
    assert client.detail_calls == [["Q179924"]]


def test_selector_excludes_invalid_and_previously_seen_entities(
    monkeypatch,
):
    topic = WIKIDATA_SEARCH_QUERIES["history"][0]

    invalid_entity = create_entity(
        entity_id="Q108479005",
        title="Bioluminescence special issue",
        instance_of=["Q60534442"],
    )

    seen_entity = create_entity(
        entity_id="Q309333",
        title="Mansa Musa",
        description="14th-century emperor of the Mali Empire.",
        instance_of=["Q5"],
    )

    new_entity = create_entity(
        entity_id="Q6939927",
        title="Musa III of Mali",
        description="Mansa of Mali.",
        instance_of=["Q5"],
    )

    client = FakeWikidataClient(
        search_results={
            topic: [
                {"entity_id": "Q108479005"},
                {"entity_id": "Q309333"},
                {"entity_id": "Q6939927"},
            ]
        },
        entities={
            "Q108479005": invalid_entity,
            "Q309333": seen_entity,
            "Q6939927": new_entity,
        },
    )

    monkeypatch.setattr(
        "backend.app.discovery.wikidata.random.sample",
        lambda population, k: list(population),
    )

    result = find_wikidata_entity(
        client,
        category="history",
        existing_topic_keys={"wikidata:Q309333"},
    )

    assert result["entity_id"] == "Q6939927"


def test_selector_tries_another_topic_when_no_candidate_exists(
    monkeypatch,
):
    topics = WIKIDATA_SEARCH_QUERIES["science"]

    valid_entity = create_entity(
        entity_id="Q4915066",
        title="bioluminescence imaging",
        description="Imaging technology.",
    )

    client = FakeWikidataClient(
        search_results={
            topics[1]: [{"entity_id": "Q4915066"}]
        },
        entities={
            "Q4915066": valid_entity
        },
    )

    monkeypatch.setattr(
        "backend.app.discovery.wikidata.random.sample",
        lambda population, k: list(population),
    )

    result = find_wikidata_entity(
        client,
        category="science",
    )

    assert result["entity_id"] == "Q4915066"

    assert client.search_calls == [
        topics[0],
        topics[1],
    ]


def test_selector_raises_when_no_suitable_entity_is_found(
    monkeypatch,
):
    client = FakeWikidataClient()

    monkeypatch.setattr(
        "backend.app.discovery.wikidata.random.sample",
        lambda population, k: list(population),
    )

    with pytest.raises(WikidataUnavailable):
        find_wikidata_entity(
            client,
            category="science",
        )

    assert len(client.search_calls) == 5


def test_selector_rejects_unsupported_category():
    client = FakeWikidataClient()

    with pytest.raises(WikidataUnavailable):
        find_wikidata_entity(
            client,
            category="unknown-category",
        )

    assert client.search_calls == []