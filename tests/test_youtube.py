
import httpx
import pytest

from backend.app.integrations.youtube import (
    YouTubeAPIError,
    YouTubeClient,
)


def sample_youtube_response():
    return {
        "items": [
            {
                "id": {
                    "videoId": "abcdefghijk"
                },
                "snippet": {
                    "title": "The Fascinating History of Origami",
                    "description": "An introduction to Japanese paper folding.",
                    "channelTitle": "Example Education Channel",
                    "publishedAt": "2025-06-10T10:00:00Z",
                    "thumbnails": {
                        "high": {
                            "url": "https://example.com/thumbnail.jpg"
                        }
                    },
                },
            }
        ]
    }


def test_search_videos_returns_normalised_results():
    def handler(request):
        assert request.url.params["q"] == "origami documentary"
        assert request.url.params["type"] == "video"
        assert request.url.params["safeSearch"] == "strict"
        assert request.url.params["videoEmbeddable"] == "true"

        return httpx.Response(
            200,
            json=sample_youtube_response(),
        )

    transport = httpx.MockTransport(handler)

    with YouTubeClient(
        api_key="test-key",
        transport=transport,
    ) as youtube:
        videos = youtube.search_videos(
            "origami documentary"
        )

    assert len(videos) == 1

    assert videos[0]["video_id"] == "abcdefghijk"

    assert (
        videos[0]["title"]
        == "The Fascinating History of Origami"
    )

    assert (
        videos[0]["channel_title"]
        == "Example Education Channel"
    )

    assert (
        videos[0]["url"]
        == "https://www.youtube.com/watch?v=abcdefghijk"
    )


def test_video_search_respects_result_limit():
    def handler(request):
        assert request.url.params["maxResults"] == "10"

        return httpx.Response(
            200,
            json={"items": []},
        )

    with YouTubeClient(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    ) as youtube:
        videos = youtube.search_videos(
            "science documentary",
            limit=50,
        )

    assert videos == []


def test_video_without_valid_id_is_ignored():
    response = sample_youtube_response()

    response["items"].append({
        "id": {
            "channelId": "not-a-video"
        },
        "snippet": {
            "title": "Invalid result",
        },
    })

    def handler(request):
        return httpx.Response(200, json=response)

    with YouTubeClient(
        api_key="test-key",
        transport=httpx.MockTransport(handler),
    ) as youtube:
        videos = youtube.search_videos("origami")

    assert len(videos) == 1
    assert videos[0]["title"] == "The Fascinating History of Origami"


def test_missing_api_key_is_handled():
    with YouTubeClient(
        api_key="",
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={})
        ),
    ) as youtube:
        with pytest.raises(YouTubeAPIError):
            youtube.search_videos("science")
