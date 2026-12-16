import math
import random

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Category, Discovery, DiscoveryResource
from ..integrations.wikipedia import WikipediaClient
from .catalogue import CATEGORY_SEARCH_QUERIES
from .quality import (
    candidate_quality_score,
    filter_quality_candidates,
)


class CategoryNotFound(Exception):
    """Raised when a requested category does not exist."""


class DiscoveryUnavailable(Exception):
    """Raised when no suitable new discovery is available."""


def _select_category(
    db: Session,
    category_slug: str | None,
) -> Category:
    """Get the requested category or select one randomly."""

    if category_slug:
        category = (
            db.query(Category)
            .filter(
                Category.slug == category_slug,
                Category.is_active.is_(True),
            )
            .first()
        )

        if category is None:
            raise CategoryNotFound(
                f"Category '{category_slug}' was not found."
            )

        return category

    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True))
        .all()
    )

    if not categories:
        raise DiscoveryUnavailable(
            "No active discovery categories are available."
        )

    return random.choice(categories)


def _get_existing_topic_keys(
    db: Session,
) -> set[str]:
    """Retrieve topic identifiers already stored by Curio."""

    existing = db.query(Discovery.topic_key).all()

    return {
        topic_key
        for (topic_key,) in existing
    }


def _select_page(
    candidates: list[dict],
) -> dict:
    """Randomly select an article, weighted by quality."""

    if not candidates:
        raise DiscoveryUnavailable(
            "No suitable articles were found."
        )

    weights = [
        candidate_quality_score(page)
        for page in candidates
    ]

    return random.choices(
        candidates,
        weights=weights,
        k=1,
    )[0]


def _find_category_article(
    wikipedia: WikipediaClient,
    category_slug: str,
    existing_topic_keys: set[str],
) -> dict:
    """Find a suitable article within a selected category."""

    queries = CATEGORY_SEARCH_QUERIES.get(category_slug)

    if not queries:
        raise DiscoveryUnavailable(
            "This category has no configured search topics."
        )

    # Randomise query order so the same search isn't always used.
    query_order = random.sample(
        queries,
        k=len(queries),
    )

    # Try up to four different searches.
    for search_query in query_order[:4]:

        pages = wikipedia.search_articles(
            query=search_query,
            limit=20,
        )

        candidates = filter_quality_candidates(
            pages,
            existing_topic_keys,
        )

        if candidates:
            return _select_page(candidates)

    raise DiscoveryUnavailable(
        "No new suitable articles were found in this category."
    )


def _find_wildcard_article(
    wikipedia: WikipediaClient,
    existing_topic_keys: set[str],
) -> dict:
    """Find an eligible random article from any subject."""

    # Try several random batches to avoid recently seen topics.
    for _ in range(5):

        pages = wikipedia.random_articles(limit=10)

        candidates = filter_quality_candidates(
            pages,
            existing_topic_keys,
        )

        if candidates:
            return _select_page(candidates)

    raise DiscoveryUnavailable(
        "No suitable new random articles were found."
    )


def generate_random_discovery(
    db: Session,
    wikipedia: WikipediaClient,
    category_slug: str | None = None,
) -> Discovery:
    """Generate, save and return a new Curio discovery."""

    category = _select_category(
        db,
        category_slug,
    )

    existing_topic_keys = _get_existing_topic_keys(db)

    if category.slug == "wildcard":
        page = _find_wildcard_article(
            wikipedia,
            existing_topic_keys,
        )
    else:
        page = _find_category_article(
            wikipedia,
            category.slug,
            existing_topic_keys,
        )

    topic_key = f"wikipedia:en:{page['page_id']}"

    extract = page["extract"].strip()

    word_count = len(extract.split())

    reading_time = max(
        1,
        math.ceil(word_count / 200),
    )

    discovery = Discovery(
        category_id=category.id,
        title=page["title"],
        topic_key=topic_key,
        content_type="read",
        introduction=extract[:1800],
        estimated_minutes=reading_time,
        status="new",
        is_saved=False,
        is_daily=False,
        scheduled_date=None,
    )

    resource = DiscoveryResource(
        resource_type="read",
        title=page["title"],
        url=page["url"],
        description="Read the original Wikipedia article.",
        source_name="Wikipedia",
        position=1,
    )

    discovery.resources.append(resource)

    db.add(discovery)

    try:
        db.commit()
        db.refresh(discovery)

    except IntegrityError as exc:
        db.rollback()

        raise DiscoveryUnavailable(
            "This article has already been discovered."
        ) from exc

    return discovery