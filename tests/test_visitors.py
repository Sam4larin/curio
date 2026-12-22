from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from backend.app.main import app
from backend.app.models import Discovery, UserPreferences
from backend.app.visitors import (
    COOKIE_NAME,
    hash_token,
    purge_inactive_visitors,
)
from tests.conftest import add_discovery


def visitor_ids(factory):
    with factory() as db:
        return [
            row.id
            for row in db.query(UserPreferences)
            .filter(UserPreferences.visitor_hash.is_not(None))
            .order_by(UserPreferences.id)
        ]


# -- cookie and identity -------------------------------------------------


def test_first_visit_sets_a_private_cookie_and_stores_only_its_hash(
    curio_session_factory, curio_client
):
    cookie = curio_client.cookies.get(COOKIE_NAME)

    assert cookie and len(cookie) >= 40

    with curio_session_factory() as db:
        stored = db.query(UserPreferences.visitor_hash).filter(
            UserPreferences.visitor_hash.is_not(None)
        ).scalar()

    assert stored == hash_token(cookie)
    assert cookie not in stored


def test_cookie_attributes_are_safe(curio_session_factory):
    from backend.app.database import get_db

    def override():
        with curio_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override

    try:
        client = TestClient(app)
        response = client.get("/api/preferences")
    finally:
        app.dependency_overrides.pop(get_db, None)

    header = response.headers["set-cookie"].lower()

    assert "httponly" in header
    assert "samesite=lax" in header
    assert "secure" not in header
    assert "max-age=" in header


def test_cookie_is_secure_behind_an_https_proxy(curio_session_factory):
    from backend.app.database import get_db

    def override():
        with curio_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override

    try:
        response = TestClient(app).get(
            "/api/preferences", headers={"X-Forwarded-Proto": "https"}
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert "secure" in response.headers["set-cookie"].lower()


def test_returning_visitor_keeps_the_same_profile(
    curio_client, curio_session_factory
):
    curio_client.put("/api/preferences", json={"randomness_level": "focused"})
    first_cookie = curio_client.cookies.get(COOKIE_NAME)

    again = curio_client.get("/api/preferences")

    assert again.json()["randomness_level"] == "focused"
    assert "set-cookie" not in again.headers
    assert curio_client.cookies.get(COOKIE_NAME) == first_cookie
    assert len(visitor_ids(curio_session_factory)) == 1


def test_unknown_or_tampered_cookie_starts_a_new_profile(
    curio_client, curio_session_factory
):
    curio_client.cookies.set(COOKIE_NAME, "not-a-real-token")

    response = curio_client.get("/api/preferences")

    assert response.status_code == 200
    assert COOKIE_NAME in response.headers["set-cookie"]
    assert len(visitor_ids(curio_session_factory)) == 2


def test_absurdly_long_cookie_is_ignored(curio_client):
    curio_client.cookies.set(COOKIE_NAME, "x" * 5000)

    assert curio_client.get("/api/preferences").status_code == 200


# -- timezone detection --------------------------------------------------


def make_raw_client(curio_session_factory, **headers):
    from backend.app.database import get_db

    def override():
        with curio_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override

    return TestClient(app, headers=headers)


@pytest.mark.parametrize(
    "header, expected",
    [
        ("Europe/London", "Europe/London"),
        ("America/New_York", "America/New_York"),
        ("Mars/Olympus", "UTC"),
        ("", "UTC"),
        ("<script>", "UTC"),
    ],
)
def test_new_visitors_get_their_browsers_timezone(
    curio_session_factory, header, expected
):
    client = make_raw_client(curio_session_factory, **{"X-Timezone": header})

    try:
        assert client.get("/api/preferences").json()["timezone"] == expected
    finally:
        from backend.app.database import get_db
        app.dependency_overrides.pop(get_db, None)


def test_timezone_defaults_to_utc_without_a_header(curio_session_factory):
    client = make_raw_client(curio_session_factory)

    try:
        assert client.get("/api/preferences").json()["timezone"] == "UTC"
    finally:
        from backend.app.database import get_db
        app.dependency_overrides.pop(get_db, None)


# -- isolation between visitors -----------------------------------------


def test_visitors_cannot_see_each_others_data(
    curio_client, other_client, curio_session_factory
):
    mine, theirs = visitor_ids(curio_session_factory)

    with curio_session_factory() as db:
        mine_id = add_discovery(db, title="Mine", user_id=mine, is_saved=True).id
        theirs_id = add_discovery(
            db, title="Theirs", user_id=theirs, status="completed"
        ).id

    assert [
        d["title"] for d in curio_client.get("/api/discoveries").json()["items"]
    ] == ["Mine"]
    assert [
        d["title"] for d in other_client.get("/api/discoveries").json()["items"]
    ] == ["Theirs"]

    assert curio_client.get("/api/stats").json()["saved"] == 1
    assert other_client.get("/api/stats").json()["saved"] == 0
    assert other_client.get("/api/stats").json()["completed"] == 1

    assert curio_client.get(f"/api/discoveries/{theirs_id}").status_code == 404
    assert other_client.get(f"/api/discoveries/{mine_id}").status_code == 404


def test_visitors_cannot_change_each_others_discoveries(
    curio_client, other_client, curio_session_factory
):
    mine, theirs = visitor_ids(curio_session_factory)

    with curio_session_factory() as db:
        theirs_id = add_discovery(db, user_id=theirs).id

    response = curio_client.patch(
        f"/api/discoveries/{theirs_id}", json={"is_saved": True}
    )

    assert response.status_code == 404

    with curio_session_factory() as db:
        assert db.get(Discovery, theirs_id).is_saved is False


def test_ai_endpoints_do_not_reach_other_visitors_discoveries(
    curio_client, other_client, curio_session_factory, monkeypatch
):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    _, theirs = visitor_ids(curio_session_factory)

    with curio_session_factory() as db:
        theirs_id = add_discovery(db, user_id=theirs).id

    assert (
        curio_client.post(f"/api/discoveries/{theirs_id}/explain").status_code
        == 404
    )
    assert (
        curio_client.post(
            f"/api/discoveries/{theirs_id}/ask", json={"question": "Why?"}
        ).status_code
        == 404
    )


def test_preferences_are_private_to_each_visitor(curio_client, other_client):
    curio_client.put(
        "/api/preferences",
        json={"randomness_level": "adventurous", "category_slugs": ["arts"]},
    )

    theirs = other_client.get("/api/preferences").json()

    assert theirs["randomness_level"] == "balanced"
    assert theirs["category_slugs"] == []


def test_each_visitor_gets_their_own_daily_discovery(
    curio_client, other_client, fake_generator
):
    mine = curio_client.post("/api/daily").json()["discovery"]
    theirs = other_client.post("/api/daily").json()["discovery"]

    assert mine["id"] != theirs["id"]
    assert curio_client.get("/api/daily").json()["discovery"]["id"] == mine["id"]
    assert len(fake_generator.calls) == 2


def test_new_discoveries_belong_to_the_requesting_visitor(
    curio_client, other_client, fake_generator, curio_session_factory
):
    curio_client.post("/api/discoveries/random")
    other_client.post("/api/discoveries/random")
    other_client.post("/api/discoveries/random")

    assert curio_client.get("/api/stats").json()["discovered"] == 1
    assert other_client.get("/api/stats").json()["discovered"] == 2


# -- uniqueness is per visitor ---------------------------------------------


def test_two_visitors_can_discover_the_same_topic(
    curio_client, other_client, curio_session_factory
):
    mine, theirs = visitor_ids(curio_session_factory)

    with curio_session_factory() as db:
        add_discovery(db, user_id=mine, topic_key="wikipedia:en:1")
        add_discovery(db, user_id=theirs, topic_key="wikipedia:en:1")

        assert db.query(Discovery).count() == 2


def test_one_visitor_cannot_discover_a_topic_twice(
    curio_client, curio_session_factory
):
    (mine,) = visitor_ids(curio_session_factory)

    with curio_session_factory() as db:
        add_discovery(db, user_id=mine, topic_key="wikipedia:en:1")

        with pytest.raises(IntegrityError):
            add_discovery(db, user_id=mine, topic_key="wikipedia:en:1")


def test_visitors_can_share_a_date_but_not_have_two_dailies(
    curio_client, other_client, curio_session_factory
):
    mine, theirs = visitor_ids(curio_session_factory)
    day = date(2026, 12, 20)

    with curio_session_factory() as db:
        add_discovery(db, user_id=mine, is_daily=True, scheduled_date=day)
        add_discovery(db, user_id=theirs, is_daily=True, scheduled_date=day)

        with pytest.raises(IntegrityError):
            add_discovery(db, user_id=mine, is_daily=True, scheduled_date=day)


# -- deleting your data --------------------------------------------------


def test_delete_my_data_erases_everything_for_that_visitor_only(
    curio_client, other_client, curio_session_factory
):
    mine, theirs = visitor_ids(curio_session_factory)

    with curio_session_factory() as db:
        add_discovery(db, user_id=mine)
        add_discovery(db, user_id=mine)
        add_discovery(db, user_id=theirs)

    response = curio_client.delete("/api/me")

    assert response.status_code == 200
    assert response.json() == {"deleted": True}
    assert COOKIE_NAME in response.headers["set-cookie"]

    with curio_session_factory() as db:
        assert db.get(UserPreferences, mine) is None
        assert db.query(Discovery).filter_by(user_id=mine).count() == 0
        assert db.query(Discovery).filter_by(user_id=theirs).count() == 1

    assert other_client.get("/api/stats").json()["discovered"] == 1


def test_after_deleting_you_start_fresh(curio_client, curio_session_factory):
    (mine,) = visitor_ids(curio_session_factory)

    with curio_session_factory() as db:
        add_discovery(db, user_id=mine)

    curio_client.delete("/api/me")

    assert curio_client.get("/api/stats").json()["discovered"] == 0


# -- the owner's existing data -------------------------------------------


def legacy_database(factory, with_data=True):
    """A profile without an owner, as the single-user version left it."""

    with factory() as db:
        legacy = db.get(UserPreferences, 1)

        if legacy is None:
            legacy = UserPreferences(id=1)
            db.add(legacy)
            db.commit()

        if with_data:
            add_discovery(db, title="Old one", user_id=1)
            add_discovery(db, title="Old two", user_id=1)


def fresh_client(factory):
    from backend.app.database import get_db

    def override():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override

    return TestClient(app, headers={"X-Timezone": "Africa/Lagos"})


def test_first_visitor_inherits_the_original_owners_data(
    curio_session_factory,
):
    legacy_database(curio_session_factory)

    try:
        first = fresh_client(curio_session_factory)
        second = fresh_client(curio_session_factory)

        assert first.get("/api/stats").json()["discovered"] == 2
        assert second.get("/api/stats").json()["discovered"] == 0
    finally:
        from backend.app.database import get_db
        app.dependency_overrides.pop(get_db, None)


def test_inheriting_can_be_switched_off(curio_session_factory, monkeypatch):
    monkeypatch.setenv("CURIO_ADOPT_LEGACY", "0")
    legacy_database(curio_session_factory)

    try:
        first = fresh_client(curio_session_factory)

        assert first.get("/api/stats").json()["discovered"] == 0
    finally:
        from backend.app.database import get_db
        app.dependency_overrides.pop(get_db, None)


def test_an_empty_default_profile_is_not_inherited(curio_session_factory):
    legacy_database(curio_session_factory, with_data=False)

    try:
        client = fresh_client(curio_session_factory)

        assert client.get("/api/preferences").json()["timezone"] == "Africa/Lagos"

        with curio_session_factory() as db:
            claimed = db.get(UserPreferences, 1).visitor_hash
            visitors = db.query(UserPreferences).filter(
                UserPreferences.visitor_hash.is_not(None)
            ).count()

        assert claimed is None
        assert visitors == 1
    finally:
        from backend.app.database import get_db
        app.dependency_overrides.pop(get_db, None)


# -- housekeeping ----------------------------------------------------------


def test_inactive_visitors_are_purged_with_their_data(curio_session_factory):
    now = datetime.now(timezone.utc)

    with curio_session_factory() as db:
        old = UserPreferences(
            visitor_hash="old", last_seen_at=now - timedelta(days=400)
        )
        recent = UserPreferences(
            visitor_hash="recent", last_seen_at=now - timedelta(days=2)
        )
        db.add_all([old, recent])
        db.commit()

        add_discovery(db, user_id=old.id)
        add_discovery(db, user_id=recent.id)

        removed = purge_inactive_visitors(db, days=180)

        assert removed == 1
        assert db.query(UserPreferences).filter_by(visitor_hash="old").count() == 0
        assert db.query(Discovery).count() == 1
        assert db.get(UserPreferences, 1) is not None  # the unowned default


def test_last_seen_is_refreshed_for_returning_visitors(
    curio_client, curio_session_factory
):
    (mine,) = visitor_ids(curio_session_factory)
    long_ago = datetime.now(timezone.utc) - timedelta(days=30)

    with curio_session_factory() as db:
        db.get(UserPreferences, mine).last_seen_at = long_ago
        db.commit()

    curio_client.get("/api/preferences")

    with curio_session_factory() as db:
        seen = db.get(UserPreferences, mine).last_seen_at

    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)

    assert datetime.now(timezone.utc) - seen < timedelta(minutes=5)
