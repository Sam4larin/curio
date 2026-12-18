import pytest

from backend.app.discovery.activities import (
    ActivityUnavailable,
    CURATED_ACTIVITIES,
    find_curated_activity,
)


def test_activity_selector_returns_activity_for_category():
    activity = find_curated_activity("science")

    assert activity["category"] == "science"
    assert activity["title"]
    assert activity["introduction"]
    assert activity["steps"]
    assert activity["estimated_minutes"] > 0
    assert activity["topic_key"].startswith("activity:")


def test_activity_selector_supports_wildcard():
    activity = find_curated_activity("wildcard")

    assert activity["category"] in {
        item["category"] for item in CURATED_ACTIVITIES
    }

    assert activity["title"]


def test_activity_selector_excludes_previously_discovered_activity():
    existing_activity = next(
        item
        for item in CURATED_ACTIVITIES
        if item["category"] == "science"
    )

    existing_key = f"activity:{existing_activity['id']}"

    remaining = [
        item
        for item in CURATED_ACTIVITIES
        if item["category"] == "science"
        and item["id"] != existing_activity["id"]
    ]

    activity = find_curated_activity(
        "science",
        existing_topic_keys={existing_key},
    )

    assert activity["topic_key"] != existing_key

    assert activity["id"] in {
        item["id"] for item in remaining
    }


def test_activity_selector_rejects_unsupported_category():
    with pytest.raises(ActivityUnavailable):
        find_curated_activity("unknown-category")


def test_activity_selector_rejects_exhausted_category():
    science_keys = {
        f"activity:{item['id']}"
        for item in CURATED_ACTIVITIES
        if item["category"] == "science"
    }

    with pytest.raises(ActivityUnavailable):
        find_curated_activity(
            "science",
            existing_topic_keys=science_keys,
        )


def test_all_curated_activities_have_required_information():
    for activity in CURATED_ACTIVITIES:
        assert activity["id"]
        assert activity["category"]
        assert activity["title"]
        assert activity["introduction"]
        assert isinstance(activity["materials"], list)
        assert isinstance(activity["steps"], list)
        assert len(activity["steps"]) >= 2
        assert activity["estimated_minutes"] > 0