from tests.conftest import add_discovery


def test_discoveries_list_is_newest_first_and_paginated(
    curio_client, curio_session_factory
):
    with curio_session_factory() as db:
        for number in range(5):
            add_discovery(db, title=f"Item {number}")

    response = curio_client.get("/api/discoveries?limit=2&offset=1")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert [item["title"] for item in data["items"]] == [
        "Item 3",
        "Item 2",
    ]


def test_discoveries_can_be_filtered(curio_client, curio_session_factory):
    with curio_session_factory() as db:
        add_discovery(db, title="Pyramids", category_slug="history")
        add_discovery(
            db,
            title="Saturn",
            category_slug="science",
            content_type="watch",
            is_saved=True,
        )
        add_discovery(
            db,
            title="Origami",
            category_slug="arts",
            content_type="do",
            status="completed",
        )

    def titles(query):
        items = curio_client.get(f"/api/discoveries?{query}").json()["items"]
        return {item["title"] for item in items}

    assert titles("saved=true") == {"Saturn"}
    assert titles("saved=false") == {"Pyramids", "Origami"}
    assert titles("status=completed") == {"Origami"}
    assert titles("content_type=watch") == {"Saturn"}
    assert titles("category_slug=history") == {"Pyramids"}
    assert titles("q=pyra") == {"Pyramids"}


def test_search_treats_wildcards_as_plain_text(
    curio_client, curio_session_factory
):
    with curio_session_factory() as db:
        add_discovery(db, title="100% Wool")
        add_discovery(db, title="Plain cotton")

    items = curio_client.get("/api/discoveries?q=%25").json()["items"]

    assert [item["title"] for item in items] == ["100% Wool"]


def test_invalid_list_parameters_are_rejected(curio_client):
    assert curio_client.get("/api/discoveries?limit=0").status_code == 422
    assert curio_client.get("/api/discoveries?limit=500").status_code == 422
    assert curio_client.get("/api/discoveries?status=nope").status_code == 422


def test_discovery_can_be_saved_and_unsaved(
    curio_client, curio_session_factory
):
    with curio_session_factory() as db:
        discovery_id = add_discovery(db).id

    saved = curio_client.patch(
        f"/api/discoveries/{discovery_id}", json={"is_saved": True}
    )

    assert saved.status_code == 200
    assert saved.json()["is_saved"] is True

    listed = curio_client.get("/api/discoveries?saved=true").json()

    assert [item["id"] for item in listed["items"]] == [discovery_id]

    unsaved = curio_client.patch(
        f"/api/discoveries/{discovery_id}", json={"is_saved": False}
    )

    assert unsaved.json()["is_saved"] is False
    assert curio_client.get("/api/discoveries?saved=true").json()["total"] == 0


def test_discovery_status_can_be_changed(
    curio_client, curio_session_factory
):
    with curio_session_factory() as db:
        discovery_id = add_discovery(db).id

    for status in ("completed", "skipped", "new"):
        response = curio_client.patch(
            f"/api/discoveries/{discovery_id}", json={"status": status}
        )

        assert response.status_code == 200
        assert response.json()["status"] == status


def test_update_rejects_bad_input(curio_client, curio_session_factory):
    with curio_session_factory() as db:
        discovery_id = add_discovery(db).id

    url = f"/api/discoveries/{discovery_id}"

    assert curio_client.patch(url, json={"status": "done"}).status_code == 422
    assert curio_client.patch(url, json={}).status_code == 400
    assert (
        curio_client.patch("/api/discoveries/9999", json={"is_saved": True})
        .status_code
        == 404
    )


def test_get_single_discovery(curio_client, curio_session_factory):
    with curio_session_factory() as db:
        discovery_id = add_discovery(
            db, image_url="https://upload.wikimedia.org/a.jpg"
        ).id

    data = curio_client.get(f"/api/discoveries/{discovery_id}").json()

    assert data["image_url"] == "https://upload.wikimedia.org/a.jpg"
    assert data["resources"][0]["source_name"] == "Wikipedia"
    assert curio_client.get("/api/discoveries/9999").status_code == 404


def test_resources_are_returned_in_position_order(
    curio_client, curio_session_factory
):
    from backend.app.models import DiscoveryResource

    with curio_session_factory() as db:
        discovery = add_discovery(db)
        discovery.resources.append(
            DiscoveryResource(
                resource_type="read",
                title="Second",
                url="https://en.wikipedia.org/wiki/Second",
                source_name="Wikipedia",
                position=0,
            )
        )
        db.commit()
        discovery_id = discovery.id

    resources = curio_client.get(f"/api/discoveries/{discovery_id}").json()[
        "resources"
    ]

    assert [item["title"] for item in resources][0] == "Second"


def test_stats_summarise_the_journey(curio_client, curio_session_factory):
    with curio_session_factory() as db:
        add_discovery(db, is_saved=True)
        add_discovery(db, status="completed", is_saved=True)
        add_discovery(db, status="completed")
        add_discovery(db, status="skipped")
        add_discovery(db)

    assert curio_client.get("/api/stats").json() == {
        "discovered": 5,
        "completed": 2,
        "skipped": 1,
        "saved": 2,
    }


def test_stats_are_zero_for_a_new_database(curio_client):
    assert curio_client.get("/api/stats").json() == {
        "discovered": 0,
        "completed": 0,
        "skipped": 0,
        "saved": 0,
    }


def test_random_discovery_response_includes_new_fields(
    curio_client, fake_generator
):
    data = curio_client.post("/api/discoveries/random").json()

    for field in ("image_url", "why_interesting", "is_daily", "created_at"):
        assert field in data
