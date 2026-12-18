import math
import random

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Category, Discovery, DiscoveryResource
from ..integrations.wikipedia import (
    WikipediaAPIError,
    WikipediaClient,
)
from ..integrations.wikidata import (
    WikidataAPIError,
    WikidataClient,
)
from ..integrations.youtube import (
    YouTubeAPIError,
    YouTubeClient,
)
from .catalogue import (
    CATEGORY_SEARCH_QUERIES,
    WIKIDATA_SEARCH_QUERIES,
)
from .quality import (
    candidate_quality_score,
    filter_quality_candidates,
)
from .wikidata import (
    WikidataUnavailable,
    find_wikidata_entity,
)
from .youtube import (
    YouTubeUnavailable,
    find_youtube_video,
)
from ..integrations.openlibrary import (
    OpenLibraryAPIError,
    OpenLibraryClient,
)
from .literature import (
    LiteratureUnavailable,
    find_literature_book,
)
from .activities import (
    ActivityUnavailable,
    find_curated_activity,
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
            "This category has no configured Wikipedia search topics."
        )

    query_order = random.sample(
        queries,
        k=len(queries),
    )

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
        "No new suitable Wikipedia articles were found in this category."
    )


def _find_wildcard_article(
    wikipedia: WikipediaClient,
    existing_topic_keys: set[str],
) -> dict:
    """Find an eligible random article from any subject."""

    for _ in range(5):

        pages = wikipedia.random_articles(limit=10)

        candidates = filter_quality_candidates(
            pages,
            existing_topic_keys,
        )

        if candidates:
            return _select_page(candidates)

    raise DiscoveryUnavailable(
        "No suitable new random Wikipedia articles were found."
    )


def _find_wikidata_discovery(
    wikidata: WikidataClient,
    category_slug: str,
    existing_topic_keys: set[str],
) -> dict:
    """Find a suitable Wikidata entity for a category."""

    search_category = category_slug

    # Wildcard can draw from any configured Wikidata category.
    if category_slug == "wildcard":
        available_categories = list(WIKIDATA_SEARCH_QUERIES)

        if not available_categories:
            raise WikidataUnavailable(
                "No Wikidata search categories are configured."
            )

        search_category = random.choice(available_categories)

    return find_wikidata_entity(
        wikidata=wikidata,
        category=search_category,
        existing_topic_keys=existing_topic_keys,
    )

def _find_youtube_discovery(
    youtube: YouTubeClient,
    category_slug: str,
    existing_topic_keys: set[str],
) -> dict:
    """Find a suitable YouTube video for a Curio category."""

    return find_youtube_video(
        youtube=youtube,
        category=category_slug,
        existing_topic_keys=existing_topic_keys,
    )

def _find_open_library_book(
    open_library: OpenLibraryClient,
    existing_topic_keys: set[str],
) -> dict:
    """Find a suitable book using Open Library."""

    return find_literature_book(
        open_library=open_library,
        existing_topic_keys=existing_topic_keys,
    )

def _find_activity_discovery(
    category_slug: str,
    existing_topic_keys: set[str],
) -> dict:
    """Find a new curated activity for a Curio category."""

    return find_curated_activity(
        category=category_slug,
        existing_topic_keys=existing_topic_keys,
    )

def _save_discovery(
    db: Session,
    category: Category,
    title: str,
    topic_key: str,
    introduction: str,
    estimated_minutes: int | None,
    resource_title: str,
    resource_url: str,
    resource_description: str,
    source_name: str,
    content_type: str = "read",
    resource_type: str = "read",
) -> Discovery:
    """Create and save a reading discovery and its resource."""

    discovery = Discovery(
        category_id=category.id,
        title=title,
        topic_key=topic_key,
        content_type=content_type,
        introduction=introduction[:1800],
        estimated_minutes=estimated_minutes,
        status="new",
        is_saved=False,
        is_daily=False,
        scheduled_date=None,
    )

    resource = DiscoveryResource(
        resource_type=resource_type,
        title=resource_title,
        url=resource_url,
        description=resource_description,
        source_name=source_name,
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
            "This topic has already been discovered."
        ) from exc

    return discovery


def generate_random_discovery(
    db: Session,
    wikipedia: WikipediaClient,
    category_slug: str | None = None,
    wikidata: WikidataClient | None = None,
    youtube: YouTubeClient | None = None,
    open_library: OpenLibraryClient | None = None,
    include_activities: bool = False,
) -> Discovery:

    category = _select_category(
        db,
        category_slug,
    )

    existing_topic_keys = _get_existing_topic_keys(db)

    sources = ["wikipedia"]

    if wikidata is not None:
        sources.append("wikidata")

    if youtube is not None:
        sources.append("youtube")

    if (
        open_library is not None
        and category.slug in {"literature", "wildcard"}
    ):
        sources.append("open_library")

    if include_activities:
        sources.append("activity")

    random.shuffle(sources)

    selected_item = None
    selected_source = None
    last_error = None

    for source in sources:

        try:
            if source == "wikipedia":

                if category.slug == "wildcard":
                    selected_item = _find_wildcard_article(
                        wikipedia,
                        existing_topic_keys,
                    )
                else:
                    selected_item = _find_category_article(
                        wikipedia,
                        category.slug,
                        existing_topic_keys,
                    )

            elif source == "wikidata":

                selected_item = _find_wikidata_discovery(
                    wikidata,
                    category.slug,
                    existing_topic_keys,
                )

            elif source == "youtube":

                selected_item = _find_youtube_discovery(
                    youtube,
                    category.slug,
                    existing_topic_keys,
            )

            elif source == "open_library":

                selected_item = _find_open_library_book(
                    open_library,
                    existing_topic_keys,
                )

            elif source == "activity":
                selected_item = _find_activity_discovery(
                    category_slug=category.slug,
                    existing_topic_keys=existing_topic_keys,
                )

            selected_source = source
            break

        except (
            DiscoveryUnavailable,
            WikidataUnavailable,
            YouTubeUnavailable,
            LiteratureUnavailable,
            WikipediaAPIError,
            WikidataAPIError,
            YouTubeAPIError,
            OpenLibraryAPIError,
            ActivityUnavailable,
        ) as exc:
            last_error = exc

    if selected_item is None or selected_source is None:

        if isinstance(
            last_error,
            (
                WikipediaAPIError,
                WikidataAPIError,
                YouTubeAPIError,
                OpenLibraryAPIError,
            ),
        ):
            raise last_error

        raise DiscoveryUnavailable(
            "No suitable new discoveries are currently available."
        ) from last_error

    if selected_source == "wikipedia":

        extract = selected_item["extract"].strip()
        word_count = len(extract.split())

        reading_time = max(
            1,
            math.ceil(word_count / 200),
        )

        return _save_discovery(
            db=db,
            category=category,
            title=selected_item["title"],
            topic_key=f"wikipedia:en:{selected_item['page_id']}",
            introduction=extract,
            estimated_minutes=reading_time,
            resource_title=selected_item["title"],
            resource_url=selected_item["url"],
            resource_description=(
                "Read the original Wikipedia article."
            ),
            source_name="Wikipedia",
        )

    if selected_source == "wikidata":

        description = selected_item["description"].strip()

        reading_time = max(
            1,
            math.ceil(len(description.split()) / 200),
        )

        wikipedia_url = selected_item.get("wikipedia_url")

        if wikipedia_url:
            resource_url = wikipedia_url
            resource_title = (
                selected_item.get("wikipedia_title")
                or selected_item["title"]
            )
            resource_description = (
                "Read the Wikipedia article about this discovery."
            )
            source_name = "Wikipedia"

        else:
            resource_url = selected_item["entity_url"]
            resource_title = selected_item["title"]
            resource_description = (
                "Explore this entity on Wikidata."
            )
            source_name = "Wikidata"

        return _save_discovery(
            db=db,
            category=category,
            title=selected_item["title"],
            topic_key=f"wikidata:{selected_item['entity_id']}",
            introduction=description,
            estimated_minutes=reading_time,
            resource_title=resource_title,
            resource_url=resource_url,
            resource_description=resource_description,
            source_name=source_name,
        )
    if selected_source == "open_library":

        authors = selected_item.get("authors") or []
        author_text = ", ".join(authors)

        publication_year = selected_item.get(
            "publication_year"
        )

        era_label = selected_item.get(
            "era_label",
            "Unknown",
        )

        access_type = selected_item.get(
            "access_type",
            "Catalogue only",
        )

        summary = str(
            selected_item.get("summary", "")
        ).strip()

        metadata = []

        if era_label != "Unknown":
            metadata.append(era_label)

        if publication_year is not None:
            metadata.append(
                f"First published {publication_year}"
            )

        if author_text:
            metadata.append(f"By {author_text}")

        metadata.append(
            f"Reading access: {access_type}"
        )

        metadata_text = " · ".join(metadata)

        introduction = (
            f"{summary}\n\n{metadata_text}"
            if summary
            else metadata_text
        )

        return _save_discovery(
            db=db,
            category=category,
            title=selected_item["title"],
            topic_key=selected_item["topic_key"],
            introduction=introduction,
            estimated_minutes=None,
            resource_title=selected_item["title"],
            resource_url=selected_item["landing_url"],
            resource_description=metadata_text,
            source_name="Open Library",
            content_type="read",
            resource_type="read",
        )

    if selected_source == "activity":

        materials = selected_item.get("materials") or []
        steps = selected_item.get("steps") or []

        activity_details = []

        if materials:
            activity_details.append("Materials:")
            activity_details.extend(
                f"- {material}"
                for material in materials
            )

        if steps:
            activity_details.append("")
            activity_details.append("Instructions:")

            activity_details.extend(
                f"{index}. {step}"
                for index, step in enumerate(steps, start=1)
            )

        resource_description = "\n".join(activity_details)

        return _save_discovery(
            db=db,
            category=category,
            title=selected_item["title"],
            topic_key=selected_item["topic_key"],
            introduction=selected_item["introduction"],
            estimated_minutes=selected_item["estimated_minutes"],
            resource_title=selected_item["title"],
            resource_url=None,
            resource_description=resource_description,
            source_name="Curio",
            content_type="do",
            resource_type="activity",
        )

    # Save a YouTube video as a watch discovery.
    title = selected_item["title"]
    description = str(
        selected_item.get("description", "")
    ).strip()

    channel = str(
        selected_item.get("channel_title", "")
    ).strip()

    if not description:
        description = (
            f"Watch this video by {channel}."
            if channel
            else f"Watch this video about {title}."
        )

    return _save_discovery(
        db=db,
        category=category,
        title=title,
        topic_key=selected_item["topic_key"],
        introduction=description,
        estimated_minutes=None,
        resource_title=title,
        resource_url=selected_item["url"],
        resource_description=(
            f"Video from {channel} on YouTube."
            if channel
            else "Watch this video on YouTube."
        ),
        source_name="YouTube",
        content_type="watch",
        resource_type="watch",
    )