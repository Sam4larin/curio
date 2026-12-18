
import os
import re

from typing import Any

import httpx
from dotenv import load_dotenv


load_dotenv()

YOUTUBE_API_URL = (
    "https://youtube.googleapis.com/youtube/v3/search"
)

USER_AGENT = "Curio/0.5 (personal discovery project)"


class YouTubeAPIError(Exception):
    """Raised when YouTube cannot return usable video data."""


class YouTubeClient:
    """Client for searching YouTube videos through its official API."""

    def __init__(
        self,
        api_key: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ):
        self.api_key = (
            api_key
            if api_key is not None
            else os.getenv("YOUTUBE_API_KEY")
        )

        self.client = httpx.Client(
            timeout=httpx.Timeout(15.0),
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
            },
            transport=transport,
        )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        self.client.close()

    def search_videos(
        self,
        query: str,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Search for relevant, embeddable YouTube videos."""

        if not self.api_key:
            raise YouTubeAPIError(
                "YouTube API key is not configured."
            )

        if not query.strip():
            raise YouTubeAPIError(
                "A video search query is required."
            )

        params = {
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": min(max(limit, 1), 10),
            "order": "relevance",
            "safeSearch": "strict",
            "videoEmbeddable": "true",
            "key": self.api_key,
        }

        try:
            response = self.client.get(
                YOUTUBE_API_URL,
                params=params,
            )

            response.raise_for_status()
            payload = response.json()

        except (httpx.HTTPError, ValueError) as exc:
            raise YouTubeAPIError(
                "Unable to retrieve videos from YouTube."
            ) from exc

        if "error" in payload:
            raise YouTubeAPIError(
                "YouTube returned an API error. Check your API key and quota."
            )

        videos = []

        for item in payload.get("items", []):
            video_id = item.get("id", {}).get("videoId")

            snippet = item.get("snippet", {})

            if not video_id or not re.fullmatch(
                r"[A-Za-z0-9_-]{6,20}",
                video_id,
            ):
                continue

            title = str(snippet.get("title", "")).strip()

            if not title:
                continue

            thumbnails = snippet.get("thumbnails", {})

            thumbnail = (
                thumbnails.get("high")
                or thumbnails.get("medium")
                or thumbnails.get("default")
                or {}
            )

            videos.append({
                "video_id": video_id,
                "title": title,
                "description": str(
                    snippet.get("description", "")
                ).strip(),
                "channel_title": str(
                    snippet.get("channelTitle", "")
                ).strip(),
                "published_at": snippet.get("publishedAt"),
                "thumbnail": thumbnail.get("url"),
                "url": (
                    f"https://www.youtube.com/watch?v={video_id}"
                ),
            })

        return videos
