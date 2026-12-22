def test_default_preferences(curio_client):
    data = curio_client.get("/api/preferences").json()

    assert data == {
        "timezone": "Africa/Lagos",
        "daily_discovery_enabled": True,
        "daily_discovery_time": "07:00",
        "randomness_level": "balanced",
        "category_slugs": [],
        "ai_available": False,
    }


def test_preferences_can_be_updated_and_persist(curio_client):
    response = curio_client.put(
        "/api/preferences",
        json={
            "timezone": "Europe/London",
            "daily_discovery_enabled": False,
            "daily_discovery_time": "06:45",
            "randomness_level": "adventurous",
            "category_slugs": ["science", "history"],
        },
    )

    assert response.status_code == 200

    stored = curio_client.get("/api/preferences").json()

    assert stored["timezone"] == "Europe/London"
    assert stored["daily_discovery_enabled"] is False
    assert stored["daily_discovery_time"] == "06:45"
    assert stored["randomness_level"] == "adventurous"
    assert stored["category_slugs"] == ["history", "science"]


def test_partial_update_leaves_other_settings_alone(curio_client):
    curio_client.put(
        "/api/preferences",
        json={"randomness_level": "focused", "category_slugs": ["arts"]},
    )

    curio_client.put(
        "/api/preferences", json={"daily_discovery_time": "08:30"}
    )

    data = curio_client.get("/api/preferences").json()

    assert data["randomness_level"] == "focused"
    assert data["category_slugs"] == ["arts"]
    assert data["daily_discovery_time"] == "08:30"


def test_categories_can_be_cleared_and_deduplicated(curio_client):
    curio_client.put(
        "/api/preferences",
        json={"category_slugs": ["arts", "arts", "food"]},
    )

    assert curio_client.get("/api/preferences").json()["category_slugs"] == [
        "arts",
        "food",
    ]

    curio_client.put("/api/preferences", json={"category_slugs": []})

    assert curio_client.get("/api/preferences").json()["category_slugs"] == []


def test_invalid_preferences_are_rejected(curio_client):
    bad_bodies = [
        {"daily_discovery_time": "7am"},
        {"daily_discovery_time": "24:00"},
        {"daily_discovery_time": "07:60"},
        {"randomness_level": "wild"},
        {"timezone": "Mars/Olympus"},
        {"timezone": ""},
        {"category_slugs": ["history", "not-a-category"]},
    ]

    for body in bad_bodies:
        response = curio_client.put("/api/preferences", json=body)

        assert response.status_code == 422, body

    # Nothing was changed by the rejected requests.
    assert curio_client.get("/api/preferences").json()["timezone"] == (
        "Africa/Lagos"
    )


def test_empty_preferences_update_is_rejected(curio_client):
    assert curio_client.put("/api/preferences", json={}).status_code == 400


def test_ai_availability_follows_the_environment(curio_client, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    assert curio_client.get("/api/preferences").json()["ai_available"] is True
