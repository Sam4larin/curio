from collections.abc import Sequence


MINIMUM_EXTRACT_LENGTH = 350
MINIMUM_WORD_COUNT = 55

REJECTED_TITLE_PREFIXES = (
    "list of ",
    "outline of ",
    "index of ",
    "timeline of ",
    "glossary of ",
)


def is_quality_candidate(page: dict) -> bool:
    """Check whether a Wikipedia article is suitable for Curio."""

    title = str(page.get("title", "")).strip()
    extract = str(page.get("extract", "")).strip()
    url = str(page.get("url", "")).strip()

    if not title or not extract or not url:
        return False

    if page.get("page_id") is None:
        return False

    if page.get("namespace", 0) != 0:
        return False

    if page.get("is_disambiguation", False):
        return False

    title_lower = title.lower()

    if title_lower.endswith("(disambiguation)"):
        return False

    if title_lower.startswith(REJECTED_TITLE_PREFIXES):
        return False

    if len(extract) < MINIMUM_EXTRACT_LENGTH:
        return False

    word_count = len(extract.split())

    if word_count < MINIMUM_WORD_COUNT:
        return False

    extract_lower = extract.lower()

    if extract_lower.startswith(
        ("may refer to", "can refer to")
    ):
        return False

    if not url.startswith("https://en.wikipedia.org/wiki/"):
        return False

    return True


def candidate_quality_score(page: dict) -> float:
    """Give preference to articles with useful introductions."""

    word_count = len(
        str(page.get("extract", "")).split()
    )

    score = 1.0

    # Longer introductions provide more useful context.
    score += min(word_count / 120, 2.0)

    # An available article image provides another way to explore.
    if page.get("thumbnail"):
        score += 0.4

    return score


def filter_quality_candidates(
    pages: Sequence[dict],
    existing_topic_keys: set[str] | None = None,
) -> list[dict]:
    """Filter poor-quality and previously discovered articles."""

    existing_topic_keys = existing_topic_keys or set()

    eligible = []

    for page in pages:
        if not is_quality_candidate(page):
            continue

        topic_key = f"wikipedia:en:{page['page_id']}"

        if topic_key in existing_topic_keys:
            continue

        eligible.append(page)

    return eligible