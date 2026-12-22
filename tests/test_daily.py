from datetime import date, datetime, timezone

import pytest

from backend.app.discovery.daily import (
    daily_is_due,
    ensure_daily_discovery,
    get_daily_discovery,
    is_valid_timezone,
    local_now,
    parse_daily_time,
    resolve_timezone,
)
from backend.app.discovery.engine import DiscoveryUnavailable
from backend.app.integrations.wikipedia import WikipediaAPIError
from backend.app.models import Discovery, UserPreferences
from backend.app.scheduler import run_daily_check
from tests.conftest import add_discovery


def utc(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def prefs(**fields):
    values = {
        "timezone": "Africa/Lagos",
        "daily_discovery_enabled": True,
        "daily_discovery_time": "07:00",
    }
    values.update(fields)

    return UserPreferences(**values)


def make_generator():
    calls = []

    def generate(
        db, preferences=None, is_daily=False, scheduled_date=None, **options
    ):
        calls.append(scheduled_date)

        return add_discovery(
            db,
            title=f"Daily {len(calls)}",
            user_id=preferences.id if preferences is not None else None,
            is_daily=is_daily,
            scheduled_date=scheduled_date,
        )

    generate.calls = calls

    return generate


# -- timezone and time helpers -----------------------------------------


def test_timezone_validation():
    assert is_valid_timezone("Africa/Lagos")
    assert is_valid_timezone("America/New_York")
    assert not is_valid_timezone("Mars/Olympus")
    assert not is_valid_timezone("")
    assert not is_valid_timezone(None)


def test_unknown_timezone_falls_back_to_utc():
    assert resolve_timezone("Mars/Olympus") is timezone.utc
    assert resolve_timezone(None) is timezone.utc


def test_local_date_follows_the_users_timezone():
    # 23:30 UTC on 20 December is already the 21st in Lagos (UTC+1).
    moment = utc(2026, 12, 20, 23, 30)

    assert local_now(prefs(), moment).date() == date(2026, 12, 21)
    assert local_now(prefs(timezone="UTC"), moment).date() == date(2026, 12, 20)
    assert local_now(
        prefs(timezone="America/Los_Angeles"), moment
    ).date() == date(2026, 12, 20)


def test_parse_daily_time():
    assert parse_daily_time("06:45").hour == 6
    assert parse_daily_time("06:45").minute == 45
    assert parse_daily_time("garbage").hour == 7
    assert parse_daily_time(None).hour == 7


def test_daily_is_due_respects_time_and_enabled_flag():
    before = local_now(prefs(), utc(2026, 12, 20, 5, 59))  # 06:59 Lagos
    after = local_now(prefs(), utc(2026, 12, 20, 6, 0))  # 07:00 Lagos

    assert not daily_is_due(prefs(), before)
    assert daily_is_due(prefs(), after)
    assert not daily_is_due(prefs(daily_discovery_enabled=False), after)


# -- creating the daily discovery --------------------------------------


def test_daily_is_not_created_before_the_scheduled_time(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        result = ensure_daily_discovery(
            db, generate, prefs(), utc(2026, 12, 20, 5, 0)
        )

    assert result is None
    assert generate.calls == []


def test_daily_is_created_once_the_time_has_passed(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        result = ensure_daily_discovery(
            db, generate, prefs(), utc(2026, 12, 20, 8, 0)
        )

        assert result.is_daily is True
        assert result.scheduled_date == date(2026, 12, 20)
        assert get_daily_discovery(db, date(2026, 12, 20)).id == result.id


def test_daily_is_only_created_once_per_day(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        first = ensure_daily_discovery(
            db, generate, prefs(), utc(2026, 12, 20, 8, 0)
        )
        second = ensure_daily_discovery(
            db, generate, prefs(), utc(2026, 12, 20, 15, 0)
        )

    assert first.id == second.id
    assert len(generate.calls) == 1


def test_a_new_local_day_gets_a_new_daily(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        first = ensure_daily_discovery(
            db, generate, prefs(), utc(2026, 12, 20, 8, 0)
        )
        first_id = first.id
        next_day = ensure_daily_discovery(
            db, generate, prefs(), utc(2026, 12, 21, 8, 0)
        )

        assert first_id != next_day.id
        assert next_day.scheduled_date == date(2026, 12, 21)


def test_disabled_daily_is_skipped_unless_forced(curio_session_factory):
    generate = make_generator()
    settings = prefs(daily_discovery_enabled=False)
    moment = utc(2026, 12, 20, 9, 0)

    with curio_session_factory() as db:
        assert ensure_daily_discovery(db, generate, settings, moment) is None

        forced = ensure_daily_discovery(
            db, generate, settings, moment, force=True
        )

    assert forced.is_daily is True


def test_force_creates_before_the_scheduled_time(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        result = ensure_daily_discovery(
            db, generate, prefs(), utc(2026, 12, 20, 3, 0), force=True
        )

    assert result.scheduled_date == date(2026, 12, 20)


def test_losing_a_race_returns_the_winners_discovery(curio_session_factory):
    today = date(2026, 12, 20)

    def losing_generate(db, is_daily=False, scheduled_date=None, **options):
        # Another process stores today's daily just before we do.
        winner = add_discovery(
            db, title="Winner", is_daily=True, scheduled_date=today
        )
        winner_ids.append(winner.id)
        raise DiscoveryUnavailable("This topic has already been discovered.")

    winner_ids = []

    with curio_session_factory() as db:
        result = ensure_daily_discovery(
            db, losing_generate, prefs(), utc(2026, 12, 20, 8, 0)
        )

        assert result.id == winner_ids[0]


def test_unavailable_error_is_raised_when_no_daily_exists(
    curio_session_factory,
):
    def failing_generate(db, **options):
        raise DiscoveryUnavailable("Nothing suitable.")

    with curio_session_factory() as db:
        with pytest.raises(DiscoveryUnavailable):
            ensure_daily_discovery(
                db, failing_generate, prefs(), utc(2026, 12, 20, 8, 0)
            )


def test_database_rejects_two_dailies_for_one_date(curio_session_factory):
    from sqlalchemy.exc import IntegrityError

    with curio_session_factory() as db:
        add_discovery(db, is_daily=True, scheduled_date=date(2026, 12, 20))

        with pytest.raises(IntegrityError):
            add_discovery(db, is_daily=True, scheduled_date=date(2026, 12, 20))


# -- scheduler tick ------------------------------------------------------


def add_visitor(db, token, **fields):
    values = {
        "visitor_hash": token,
        "timezone": "Africa/Lagos",
        "last_seen_at": utc(2026, 12, 20, 6),
    }
    values.update(fields)

    visitor = UserPreferences(**values)
    db.add(visitor)
    db.commit()

    return visitor.id


def test_scheduler_prepares_discoveries_per_visitor(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        add_visitor(db, "a")
        add_visitor(db, "b", daily_discovery_enabled=False)
        add_visitor(db, "c", timezone="Pacific/Auckland")

    # 08:00 UTC = 09:00 Lagos (due), 21:00 Auckland (due, but see below).
    outcome = run_daily_check(
        generate, curio_session_factory, utc(2026, 12, 20, 8)
    )

    assert outcome["created"] == 2
    assert outcome["off"] == 1

    again = run_daily_check(
        generate, curio_session_factory, utc(2026, 12, 20, 9)
    )

    assert again.get("created", 0) == 0
    assert again["done"] == 2
    assert len(generate.calls) == 2


def test_scheduler_waits_until_each_visitors_own_time(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        add_visitor(db, "lagos")
        add_visitor(db, "la", timezone="America/Los_Angeles")

    # 08:00 UTC: 09:00 in Lagos (due), midnight in Los Angeles (not yet).
    outcome = run_daily_check(
        generate, curio_session_factory, utc(2026, 12, 20, 8)
    )

    assert outcome["created"] == 1
    assert outcome["waiting"] == 1


def test_scheduler_ignores_visitors_who_have_not_been_back(
    curio_session_factory,
):
    generate = make_generator()

    with curio_session_factory() as db:
        add_visitor(db, "away", last_seen_at=utc(2026, 12, 1, 0))

    assert run_daily_check(
        generate, curio_session_factory, utc(2026, 12, 20, 8)
    ) == {}
    assert generate.calls == []


def test_scheduler_limits_work_per_tick(curio_session_factory):
    generate = make_generator()

    with curio_session_factory() as db:
        for number in range(8):
            add_visitor(db, f"v{number}")

    outcome = run_daily_check(
        generate, curio_session_factory, utc(2026, 12, 20, 8)
    )

    assert outcome["created"] == 5
    assert outcome["waiting"] == 3


def test_scheduler_survives_a_failing_source(curio_session_factory):
    def failing_generate(db, **options):
        raise WikipediaAPIError("down")

    with curio_session_factory() as db:
        add_visitor(db, "a")

    outcome = run_daily_check(
        failing_generate, curio_session_factory, utc(2026, 12, 20, 8)
    )

    assert outcome == {"failed": 1}

    with curio_session_factory() as db:
        assert db.query(Discovery).count() == 0


# -- endpoints -----------------------------------------------------------


@pytest.fixture
def at_morning(monkeypatch):
    """Freeze 'now' at 09:00 Lagos on 20 December 2026."""

    def freeze(hour_utc):
        moment = utc(2026, 12, 20, hour_utc)

        def fake(preferences, now=None):
            return moment.astimezone(resolve_timezone(preferences.timezone))

        monkeypatch.setattr("backend.app.discovery.daily.local_now", fake)
        monkeypatch.setattr("backend.app.api.local_now", fake)

    return freeze


def test_daily_endpoint_creates_todays_discovery(
    curio_client, fake_generator, at_morning
):
    at_morning(8)  # 09:00 in Lagos, after the 07:00 default

    first = curio_client.get("/api/daily").json()
    second = curio_client.get("/api/daily").json()

    assert first["status"] == "ready"
    assert first["date"] == "2026-12-20"
    assert first["discovery"]["is_daily"] is True
    assert first["discovery"]["scheduled_date"] == "2026-12-20"
    assert second["discovery"]["id"] == first["discovery"]["id"]
    assert len(fake_generator.calls) == 1


def test_daily_endpoint_reports_scheduled_before_the_time(
    curio_client, fake_generator, at_morning
):
    at_morning(4)  # 05:00 in Lagos

    data = curio_client.get("/api/daily").json()

    assert data["status"] == "scheduled"
    assert data["time"] == "07:00"
    assert data["discovery"] is None
    assert fake_generator.calls == []


def test_daily_endpoint_reports_disabled(
    curio_client, fake_generator, at_morning
):
    at_morning(8)
    curio_client.put("/api/preferences", json={"daily_discovery_enabled": False})

    data = curio_client.get("/api/daily").json()

    assert data["status"] == "disabled"
    assert fake_generator.calls == []


def test_daily_endpoint_degrades_when_sources_fail(
    curio_client, monkeypatch, at_morning
):
    at_morning(8)

    def failing(db, **options):
        raise WikipediaAPIError("down")

    monkeypatch.setattr("backend.app.api.run_discovery", failing)

    response = curio_client.get("/api/daily")

    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"
    assert response.json()["discovery"] is None


def test_open_today_now_works_before_the_scheduled_time(
    curio_client, fake_generator, at_morning
):
    at_morning(4)

    created = curio_client.post("/api/daily")
    again = curio_client.post("/api/daily")

    assert created.status_code == 201
    assert created.json()["status"] == "ready"
    assert again.json()["discovery"]["id"] == created.json()["discovery"]["id"]
    assert len(fake_generator.calls) == 1


def test_open_today_now_reports_source_failure(
    curio_client, monkeypatch, at_morning
):
    at_morning(4)

    def failing(db, **options):
        raise WikipediaAPIError("down")

    monkeypatch.setattr("backend.app.api.run_discovery", failing)

    assert curio_client.post("/api/daily").status_code == 502
