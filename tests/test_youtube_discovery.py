import pytest

from backend.app.discovery.catalogue import (
    YOUTUBE_SEARCH_QUERIES,
)

from backend.app.discovery.youtube import (
    YouTubeUnavailable,
    find_youtube_video,
)


def create_video(
    video_id="abc123XYZ_1",
    title="An interesting science documentary",
    description="An explanation of an interesting scientific subject.",
):
    return {
        "video_id": video_id,
        "title": title,
        "description": description,
        "channel_title": "Discovery Channel",
        "published_at": "2025-01-01T00:00:00Z",
        "thumbnail": "https://example.com/thumbnail.jpg",
        "url": (
            f"https://www.youtube.com/watch?v={video_id}"
        ),
    }


class FakeYouTubeClient:

    def __init__(self, search_results=None):
        self.search_results = search_results or {}
        self.search_calls = []

    def search_videos(self, query, limit=5):
        self.search_calls.append(query)

        return self.search_results.get(query, [])


def test_selector_returns_valid_video(monkeypatch):
    topic = YOUTUBE_SEARCH_QUERIES["science"][0]

    video = create_video()

    client = FakeYouTubeClient(
        search_results={
            topic: [video]
        }
    )

    monkeypatch.setattr(
        "backend.app.discovery.youtube.random.sample",
        lambda population, k: list(population),
    )

    result = find_youtube_video(
        client,
        category="science",
    )

    assert result["video_id"] == "abc123XYZ_1"
    assert result["title"] == "An interesting science documentary"
    assert result["topic_key"] == "youtube:abc123XYZ_1"
    assert result["source"] == "youtube"

    assert client.search_calls == [topic]


def test_selector_excludes_previously_discovered_video(
    monkeypatch,
):
    topics = YOUTUBE_SEARCH_QUERIES["science"]

    repeated_video = create_video(
        video_id="abc123XYZ_1",
    )

    new_video = create_video(
        video_id="def456XYZ_2",
        title="Another interesting science documentary",
    )

    client = FakeYouTubeClient(
        search_results={
            topics[0]: [repeated_video],
            topics[1]: [new_video],
        }
    )

    monkeypatch.setattr(
        "backend.app.discovery.youtube.random.sample",
        lambda population, k: list(population),
    )

    result = find_youtube_video(
        client,
        category="science",
        existing_topic_keys={"youtube:abc123XYZ_1"},
    )

    assert result["video_id"] == "def456XYZ_2"

    assert client.search_calls == [
        topics[0],
        topics[1],
    ]


def test_selector_supports_wildcard(monkeypatch):
    topic = YOUTUBE_SEARCH_QUERIES["history"][0]

    video = create_video(
        video_id="xyz789ABC_3",
        title="An interesting history documentary",
    )

    client = FakeYouTubeClient(
        search_results={
            topic: [video]
        }
    )

    monkeypatch.setattr(
        "backend.app.discovery.youtube.random.choice",
        lambda candidates: candidates[0],
    )

    monkeypatch.setattr(
        "backend.app.discovery.youtube.random.sample",
        lambda population, k: list(population),
    )

    result = find_youtube_video(
        client,
        category="wildcard",
    )

    assert result["video_id"] == "xyz789ABC_3"


def test_selector_skips_invalid_videos(monkeypatch):
    topic = YOUTUBE_SEARCH_QUERIES["science"][0]

    invalid_videos = [
        {
            "video_id": "",
            "title": "Missing ID",
            "url": "",
        },
        {
            "video_id": "valid12345",
            "title": "",
            "url": "https://www.youtube.com/watch?v=valid12345",
        },
        {
            "video_id": "valid67890",
            "title": "Invalid external URL",
            "url": "https://example.com/video",
        },
    ]

    client = FakeYouTubeClient(
        search_results={
            topic: invalid_videos
        }
    )

    monkeypatch.setattr(
        "backend.app.discovery.youtube.random.sample",
        lambda population, k: list(population),
    )

    with pytest.raises(YouTubeUnavailable):
        find_youtube_video(
            client,
            category="science",
        )

    assert len(client.search_calls) == min(
    5,
    len(YOUTUBE_SEARCH_QUERIES["science"]),
    )


def test_selector_raises_when_no_new_videos_exist(
    monkeypatch,
):
    client = FakeYouTubeClient()

    monkeypatch.setattr(
        "backend.app.discovery.youtube.random.sample",
        lambda population, k: list(population),
    )

    with pytest.raises(YouTubeUnavailable):
        find_youtube_video(
            client,
            category="science",
        )

    assert len(client.search_calls) == min(
    5,
    len(YOUTUBE_SEARCH_QUERIES["science"]),
    )


def test_selector_rejects_unsupported_category():
    client = FakeYouTubeClient()

    with pytest.raises(YouTubeUnavailable):
        find_youtube_video(
            client,
            category="unknown-category",
        )

    assert client.search_calls == []