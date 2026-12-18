
import re
from collections.abc import Sequence


# Exclude records that are generally catalogue entries
# rather than independent discovery subjects.
EXCLUDED_INSTANCE_OF_IDS = {
    "Q3331189",   # Version, edition or translation
    "Q60534442",  # Journal special issue
    "Q21191270",  # Television series episode
    "Q4167410",   # Wikimedia disambiguation page
}


def is_usable_entity(entity: dict) -> bool:
    """Check whether a Wikidata entity is suitable for Curio."""

    entity_id = str(entity.get("entity_id", "")).strip()
    title = str(entity.get("title", "")).strip()
    description = str(entity.get("description", "")).strip()

    if not re.fullmatch(r"Q\d+", entity_id):
        return False

    if not title or not description:
        return False

    instance_of = entity.get("instance_of") or []

    if not isinstance(instance_of, list):
        return False

    # Exclude catalogue-level and disambiguation records.
    if any(
        type_id in EXCLUDED_INSTANCE_OF_IDS
        for type_id in instance_of
    ):
        return False

    # If no entity type is available, require a Wikipedia article.
    if not instance_of and not entity.get("wikipedia_url"):
        return False

    return True


def filter_entity_candidates(
    entities: Sequence[dict],
    existing_topic_keys: set[str] | None = None,
) -> list[dict]:
    """Remove unsuitable and previously discovered entities."""

    existing_topic_keys = existing_topic_keys or set()

    eligible = []
    seen_keys = set()

    for entity in entities:
        if not is_usable_entity(entity):
            continue

        topic_key = f"wikidata:{entity['entity_id']}"

        if topic_key in existing_topic_keys:
            continue

        if topic_key in seen_keys:
            continue

        seen_keys.add(topic_key)
        eligible.append(entity)

    return eligible
