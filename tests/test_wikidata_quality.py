
from backend.app.discovery.wikidata_quality import (
    filter_entity_candidates,
    is_usable_entity,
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
        "instance_of": instance_of or [],
        "wikipedia_url": wikipedia_url,
        "entity_url": f"https://www.wikidata.org/wiki/{entity_id}",
    }


def test_valid_knowledge_entities_pass_quality_filter():
    examples = [
        create_entity(
            entity_id="Q179924",
            instance_of=["Q2996394"],
        ),
        create_entity(
            entity_id="Q309333",
            title="Mansa Musa",
            description="14th-century emperor of the Mali Empire.",
            instance_of=["Q5"],
        ),
        create_entity(
            entity_id="Q81591",
            title="Great Rift Valley",
            description="Continuous geographic trench.",
            instance_of=["Q192810"],
        ),
    ]

    for entity in examples:
        assert is_usable_entity(entity) is True


def test_standalone_books_films_and_music_are_allowed():
    allowed_types = [
        "Q571",       # Book
        "Q11424",     # Film
        "Q482994",    # Album
        "Q169930",    # Extended play
    ]

    for type_id in allowed_types:
        entity = create_entity(instance_of=[type_id])

        assert is_usable_entity(entity) is True


def test_catalogue_and_episode_records_are_rejected():
    excluded_types = [
        "Q3331189",    # Edition or translation
        "Q60534442",   # Journal special issue
        "Q21191270",   # Television episode
        "Q4167410",    # Disambiguation page
    ]

    for type_id in excluded_types:
        entity = create_entity(instance_of=[type_id])

        assert is_usable_entity(entity) is False


def test_useful_entity_without_wikipedia_article_can_pass():
    entity = create_entity(
        entity_id="Q2384313",
        title="Kenya Lake System",
        description="Protected geographical area in Kenya.",
        instance_of=["Q190429", "Q28777651"],
        wikipedia_url=None,
    )

    assert is_usable_entity(entity) is True


def test_entity_without_type_or_wikipedia_article_is_rejected():
    entity = create_entity(
        instance_of=[],
        wikipedia_url=None,
    )

    assert is_usable_entity(entity) is False


def test_entity_without_description_is_rejected():
    entity = create_entity(description="")

    assert is_usable_entity(entity) is False


def test_entity_without_title_is_rejected():
    entity = create_entity(title="")

    assert is_usable_entity(entity) is False


def test_invalid_entity_id_is_rejected():
    entity = create_entity(entity_id="invalid")

    assert is_usable_entity(entity) is False


def test_invalid_instance_of_structure_is_rejected():
    entity = create_entity(instance_of="Q5")

    assert is_usable_entity(entity) is False


def test_previously_discovered_and_duplicate_entities_are_removed():
    entity = create_entity(entity_id="Q179924")
    duplicate = create_entity(entity_id="Q179924")

    another = create_entity(
        entity_id="Q309333",
        title="Mansa Musa",
        description="14th-century emperor of the Mali Empire.",
        instance_of=["Q5"],
    )

    results = filter_entity_candidates(
        [entity, duplicate, another],
        existing_topic_keys={"wikidata:Q309333"},
    )

    assert len(results) == 1
    assert results[0]["entity_id"] == "Q179924"
