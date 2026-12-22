import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.ratelimit import RateLimiter


# -- the limiter itself ------------------------------------------------------


def test_limiter_allows_up_to_the_limit_then_reports_the_wait(monkeypatch):
    limiter = RateLimiter()
    clock = [1000.0]
    monkeypatch.setattr("backend.app.ratelimit.time.monotonic", lambda: clock[0])

    assert limiter.check("k", 2, 60) == 0
    assert limiter.check("k", 2, 60) == 0

    clock[0] += 10

    assert limiter.check("k", 2, 60) == 50


def test_limiter_window_slides(monkeypatch):
    limiter = RateLimiter()
    clock = [0.0]
    monkeypatch.setattr("backend.app.ratelimit.time.monotonic", lambda: clock[0])

    limiter.check("k", 1, 60)

    assert limiter.check("k", 1, 60) > 0

    clock[0] += 61

    assert limiter.check("k", 1, 60) == 0


def test_limiter_keeps_subjects_apart():
    limiter = RateLimiter()

    assert limiter.check("a", 1, 60) == 0
    assert limiter.check("b", 1, 60) == 0
    assert limiter.check("a", 1, 60) > 0


# -- through the API -----------------------------------------------------------


def test_finding_discoveries_is_limited_per_visitor(
    curio_client, other_client, fake_generator, monkeypatch
):
    monkeypatch.setenv("CURIO_DISCOVERIES_PER_HOUR", "2")

    assert curio_client.post("/api/discoveries/random").status_code == 201
    assert curio_client.post("/api/discoveries/random").status_code == 201

    blocked = curio_client.post("/api/discoveries/random")

    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    assert "try again" in blocked.json()["detail"].lower()


def test_one_visitor_hitting_the_limit_does_not_block_another(
    curio_client, other_client, fake_generator, monkeypatch
):
    monkeypatch.setenv("CURIO_DISCOVERIES_PER_HOUR", "1")
    monkeypatch.setenv("CURIO_DISCOVERIES_GLOBAL_PER_HOUR", "100")

    curio_client.post("/api/discoveries/random")

    assert curio_client.post("/api/discoveries/random").status_code == 429
    assert other_client.post("/api/discoveries/random").status_code == 201


def test_a_global_ceiling_protects_the_outside_services(
    curio_client, other_client, fake_generator, monkeypatch
):
    monkeypatch.setenv("CURIO_DISCOVERIES_PER_HOUR", "50")
    monkeypatch.setenv("CURIO_DISCOVERIES_GLOBAL_PER_HOUR", "2")

    assert curio_client.post("/api/discoveries/random").status_code == 201
    assert other_client.post("/api/discoveries/random").status_code == 201

    blocked = curio_client.post("/api/discoveries/random")

    assert blocked.status_code == 429
    assert "busy" in blocked.json()["detail"].lower()


def test_failed_limits_do_not_hide_existing_data(
    curio_client, fake_generator, monkeypatch
):
    monkeypatch.setenv("CURIO_DISCOVERIES_PER_HOUR", "1")

    curio_client.post("/api/discoveries/random")
    curio_client.post("/api/discoveries/random")

    assert curio_client.get("/api/stats").json()["discovered"] == 1
    assert curio_client.get("/api/discoveries").status_code == 200


def test_opening_todays_discovery_again_is_not_rate_limited(
    curio_client, fake_generator, monkeypatch
):
    monkeypatch.setenv("CURIO_DISCOVERIES_PER_HOUR", "1")

    first = curio_client.post("/api/daily")
    again = curio_client.post("/api/daily")
    third = curio_client.post("/api/daily")

    assert first.status_code == 201
    assert again.status_code == 201
    assert third.json()["discovery"]["id"] == first.json()["discovery"]["id"]


def test_creating_many_visitors_from_one_address_is_limited(
    curio_session_factory,
):
    from backend.app.database import get_db

    def override():
        with curio_session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override

    try:
        statuses = [
            TestClient(app).get("/api/preferences").status_code
            for _ in range(32)
        ]
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert statuses.count(200) == 30
    assert statuses[-1] == 429


class FakeAI:
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def complete(self, system, prompt, max_tokens=350):
        return "An answer."


@pytest.fixture
def ai_on(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key")
    monkeypatch.setattr("backend.app.api.AIClient", FakeAI)


def _discovery(client, factory):
    from tests.conftest import add_discovery

    with factory() as db:
        return add_discovery(db).id


def test_ai_questions_are_limited_per_visitor(
    curio_client, curio_session_factory, ai_on
):
    discovery_id = _discovery(curio_client, curio_session_factory)
    url = f"/api/discoveries/{discovery_id}/ask"

    codes = [
        curio_client.post(url, json={"question": "Why?"}).status_code
        for _ in range(16)
    ]

    assert codes.count(200) == 15
    assert codes[-1] == 429


def test_ai_has_a_daily_budget_for_the_whole_site(
    curio_client, other_client, curio_session_factory, ai_on, monkeypatch
):
    from backend.app.models import UserPreferences
    from tests.conftest import add_discovery

    monkeypatch.setenv("CURIO_AI_DAILY_LIMIT", "1")

    with curio_session_factory() as db:
        ids = [
            row.id
            for row in db.query(UserPreferences)
            .filter(UserPreferences.visitor_hash.is_not(None))
            .order_by(UserPreferences.id)
        ]
        first = add_discovery(db, user_id=ids[0]).id
        second = add_discovery(db, user_id=ids[1]).id

    ok = curio_client.post(
        f"/api/discoveries/{first}/ask", json={"question": "Why?"}
    )
    blocked = other_client.post(
        f"/api/discoveries/{second}/ask", json={"question": "Why?"}
    )

    assert ok.status_code == 200
    assert blocked.status_code == 429
    assert "limit" in blocked.json()["detail"].lower()


def test_cached_explanations_do_not_use_the_ai_budget(
    curio_client, curio_session_factory, ai_on, monkeypatch
):
    from tests.conftest import add_discovery

    monkeypatch.setenv("CURIO_AI_DAILY_LIMIT", "1")

    with curio_session_factory() as db:
        discovery_id = add_discovery(db, why_interesting="Already known.").id

    for _ in range(3):
        response = curio_client.post(f"/api/discoveries/{discovery_id}/explain")

        assert response.status_code == 200
        assert response.json()["why_interesting"] == "Already known."
