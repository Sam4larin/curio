import random
import re

from ..integrations.youtube import YouTubeClient
from .catalogue import YOUTUBE_SEARCH_QUERIES


class YouTubeUnavailable(Exception):
    """Raised when no suitable new YouTube discovery is available."""


def _filter_video_candidates(
    videos: list[dict],
    existing_topic_keys: set[str],
) -> list[dict]:
    """Remove invalid and previously discovered videos."""

    eligible = []
    seen_keys = set()

    for video in videos:
        if not isinstance(video, dict):
            continue

        video_id = str(video.get("video_id", "")).strip()
        title = str(video.get("title", "")).strip()
        url = str(video.get("url", "")).strip()

        if not re.fullmatch(r"[A-Za-z0-9_-]{6,20}", video_id):
            continue

        if not title:
            continue

        expected_url = (
            f"https://www.youtube.com/watch?v={video_id}"
        )

        if url != expected_url:
            continue

        topic_key = f"youtube:{video_id}"

        if topic_key in existing_topic_keys:
            continue

        if topic_key in seen_keys:
            continue

        seen_keys.add(topic_key)

        candidate = dict(video)
        candidate["topic_key"] = topic_key
        candidate["source"] = "youtube"

        eligible.append(candidate)

    return eligible


def find_youtube_video(
    youtube: YouTubeClient,
    category: str,
    existing_topic_keys: set[str] | None = None,
) -> dict:
    """Find one suitable, previously undiscovered YouTube video."""

    existing_topic_keys = existing_topic_keys or set()
    category = str(category).strip().lower()

    # Wildcard can search across all configured categories.
    if category == "wildcard":
        available_categories = list(YOUTUBE_SEARCH_QUERIES)

        if not available_categories:
            raise YouTubeUnavailable(
                "No YouTube search categories are configured."
            )

        category = random.choice(available_categories)

    topics = YOUTUBE_SEARCH_QUERIES.get(category)

    if not topics:
        raise YouTubeUnavailable(
            f"No YouTube search topics are configured for '{category}'."
        )

    # Randomise search topics to introduce variety.
    topic_order = random.sample(
        topics,
        k=len(topics),
    )

    # Try up to five different searches.
    for topic in topic_order[:5]:

        videos = youtube.search_videos(
            query=topic,
            limit=10,
        )

        candidates = _filter_video_candidates(
            videos,
            existing_topic_keys,
        )

        if candidates:
            return random.choice(candidates)

    raise YouTubeUnavailable(
        "No suitable new YouTube videos were found."
    )