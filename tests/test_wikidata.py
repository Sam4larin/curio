import httpx
import pytest

from backend.app.integrations.wikidata import (
    WikidataAPIError,
    WikidataClient,
)


CONTACT_URL = "https://example.com/curio"


def sample_wikidata_response():
    return {
        "search": [
            {
                "id": "Q179924",
                "label": "bioluminescence",
                "description": (
                    "production of light by certain "
                    "enzyme-catalyzed reactions in cells"
                ),
            },
            {
                "id": "Q4915066",
                "label": "bioluminescence imaging",
                "description": "imaging technology",
            },
        ]
    }


def test_search_entities_normalises_results():
    def handler(request):
        assert request.url.params["action"] == "wbsearchentities"
        assert request.url.params["search"] == "bioluminescence"
        assert request.url.params["language"] == "en"
        assert request.url.params["type"] == "item"

        assert (
            "https://example.com/curio"
            in request.headers["User-Agent"]
        )

        return httpx.Response(
            200,
            json=sample_wikidata_response(),
        )

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        entities = wikidata.search_entities("bioluminescence")

    assert len(entities) == 2

    assert entities[0] == {
        "entity_id": "Q179924",
        "title": "bioluminescence",
        "description": (
            "production of light by certain "
            "enzyme-catalyzed reactions in cells"
        ),
        "entity_url": "https://www.wikidata.org/wiki/Q179924",
    }


def test_search_entities_respects_result_limit():
    def handler(request):
        assert request.url.params["limit"] == "20"

        return httpx.Response(
            200,
            json=sample_wikidata_response(),
        )

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        entities = wikidata.search_entities(
            "bioluminescence",
            limit=100,
        )

    assert len(entities) == 2


def test_search_entities_rejects_empty_query():
    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={})
        ),
    ) as wikidata:
        with pytest.raises(WikidataAPIError):
            wikidata.search_entities("   ")


def test_search_entities_rejects_empty_language():
    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={})
        ),
    ) as wikidata:
        with pytest.raises(WikidataAPIError):
            wikidata.search_entities(
                "bioluminescence",
                language="",
            )


def test_invalid_entity_records_are_skipped():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "search": [
                    {
                        "id": "not-a-valid-id",
                        "label": "Invalid record",
                        "description": "Invalid entity",
                    },
                    {
                        "id": "Q179924",
                        "label": "",
                        "description": "Missing title",
                    },
                    {
                        "id": "Q4915066",
                        "label": "bioluminescence imaging",
                        "description": "imaging technology",
                    },
                ]
            },
        )

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        entities = wikidata.search_entities("bioluminescence")

    assert len(entities) == 1
    assert entities[0]["entity_id"] == "Q4915066"


def test_invalid_search_response_is_rejected():
    def handler(request):
        return httpx.Response(
            200,
            json={"search": "not-a-list"},
        )

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        with pytest.raises(WikidataAPIError):
            wikidata.search_entities("bioluminescence")


def test_wikidata_api_failure_is_handled():
    def handler(request):
        return httpx.Response(503)

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        with pytest.raises(WikidataAPIError):
            wikidata.search_entities("bioluminescence")


def test_wikidata_timeout_is_handled():
    def handler(request):
        raise httpx.ReadTimeout("Request timed out")

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        with pytest.raises(WikidataAPIError):
            wikidata.search_entities("bioluminescence")

def test_get_entity_details_returns_types_and_wikipedia_link():
    def handler(request):
        assert request.url.params["action"] == "wbgetentities"
        assert request.url.params["ids"] == "Q179924"

        return httpx.Response(
            200,
            json={
                "entities": {
                    "Q179924": {
                        "labels": {
                            "en": {
                                "value": "bioluminescence"
                            }
                        },
                        "descriptions": {
                            "en": {
                                "value": (
                                    "production of light by certain "
                                    "enzyme-catalyzed reactions in cells"
                                )
                            }
                        },
                        "claims": {
                            "P31": [
                                {
                                    "mainsnak": {
                                        "snaktype": "value",
                                        "datavalue": {
                                            "type": "wikibase-entityid",
                                            "value": {
                                                "id": "Q2996394"
                                            },
                                        },
                                    }
                                }
                            ]
                        },
                        "sitelinks": {
                            "enwiki": {
                                "title": "Bioluminescence"
                            }
                        },
                    }
                }
            },
        )

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        entities = wikidata.get_entity_details(["Q179924"])

    assert len(entities) == 1

    entity = entities[0]

    assert entity["entity_id"] == "Q179924"
    assert entity["title"] == "bioluminescence"
    assert entity["instance_of"] == ["Q2996394"]

    assert (
        entity["wikipedia_url"]
        == "https://en.wikipedia.org/wiki/Bioluminescence"
    )


def test_get_entity_details_rejects_invalid_response():
    def handler(request):
        return httpx.Response(
            200,
            json={"entities": "not-a-dictionary"},
        )

    with WikidataClient(
        contact_url=CONTACT_URL,
        transport=httpx.MockTransport(handler),
    ) as wikidata:
        with pytest.raises(WikidataAPIError):
            wikidata.get_entity_details(["Q179924"])