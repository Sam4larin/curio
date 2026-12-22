from datetime import timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from .database import get_db
from .models import Category, Discovery, UserPreferences
from .ratelimit import enforce
from .visitors import COOKIE_NAME, client_address, current_visitor
from .discovery.assistant import answer_question, explain_discovery
from .discovery.daily import (
    ensure_daily_discovery,
    get_daily_discovery,
    is_valid_timezone,
    local_now,
)
from .discovery.engine import (
    CategoryNotFound,
    DiscoveryUnavailable,
    generate_random_discovery,
)
from .integrations.ai import (
    AIAPIError,
    AIClient,
    AIUnavailable,
    ai_is_configured,
)
from .integrations.wikipedia import (
    WikipediaAPIError,
    WikipediaClient,
)

from .integrations.wikidata import (
    WikidataAPIError,
    WikidataClient,
)

from .integrations.youtube import (
    YouTubeAPIError,
    YouTubeClient,
)

from .integrations.openlibrary import (
    OpenLibraryAPIError,
    OpenLibraryClient,
)

router = APIRouter(
    prefix="/api",
    tags=["Curio"],
)

SOURCE_ERRORS = (
    WikipediaAPIError,
    WikidataAPIError,
    YouTubeAPIError,
    OpenLibraryAPIError,
)

SOURCES_UNAVAILABLE_MESSAGE = (
    "Discovery sources are currently unavailable. Please try again."
)

AI_NOT_CONFIGURED_MESSAGE = (
    "The AI assistant isn't set up. Add ANTHROPIC_API_KEY to your "
    ".env file and restart Curio."
)


# ---------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------


class DiscoveryUpdate(BaseModel):
    is_saved: bool | None = None
    status: Literal["new", "completed", "skipped"] | None = None


class PreferencesUpdate(BaseModel):
    timezone: str | None = Field(default=None, max_length=64)
    daily_discovery_enabled: bool | None = None
    daily_discovery_time: str | None = Field(
        default=None,
        pattern=r"^([01]\d|2[0-3]):[0-5]\d$",
    )
    randomness_level: (
        Literal["focused", "balanced", "adventurous"] | None
    ) = None
    category_slugs: list[str] | None = Field(default=None, max_length=50)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


# ---------------------------------------------------------------------
# Serialisation
# ---------------------------------------------------------------------


def _iso(value):
    """ISO-8601 in UTC; SQLite hands back naive UTC datetimes."""

    if value is None:
        return None

    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)

    return value.isoformat().replace("+00:00", "Z")


def serialize_discovery(discovery: Discovery) -> dict:
    return {
        "id": discovery.id,
        "title": discovery.title,
        "category": {
            "id": discovery.category.id,
            "name": discovery.category.name,
            "slug": discovery.category.slug,
        },
        "content_type": discovery.content_type,
        "introduction": discovery.introduction,
        "why_interesting": discovery.why_interesting,
        "estimated_minutes": discovery.estimated_minutes,
        "image_url": discovery.image_url,
        "status": discovery.status,
        "is_saved": discovery.is_saved,
        "is_daily": discovery.is_daily,
        "scheduled_date": (
            discovery.scheduled_date.isoformat()
            if discovery.scheduled_date
            else None
        ),
        "created_at": _iso(discovery.created_at),
        "resources": [
            {
                "id": resource.id,
                "resource_type": resource.resource_type,
                "title": resource.title,
                "url": resource.url,
                "description": resource.description,
                "source_name": resource.source_name,
            }
            for resource in discovery.resources
        ],
    }


def serialize_preferences(
    preferences: UserPreferences,
) -> dict:
    return {
        "timezone": preferences.timezone,
        "daily_discovery_enabled": preferences.daily_discovery_enabled,
        "daily_discovery_time": preferences.daily_discovery_time,
        "randomness_level": preferences.randomness_level,
        "category_slugs": sorted(
            category.slug
            for category in preferences.selected_categories
        ),
        "ai_available": ai_is_configured(),
    }


# ---------------------------------------------------------------------
# Discovery generation
# ---------------------------------------------------------------------


def run_discovery(
    db: Session,
    category_slug: str | None = None,
    **options,
) -> Discovery:
    """Generate and store one discovery from every available source."""

    with (
        WikipediaClient() as wikipedia,
        WikidataClient() as wikidata,
        YouTubeClient() as youtube,
        OpenLibraryClient() as open_library,
    ):
        return generate_random_discovery(
            db=db,
            wikipedia=wikipedia,
            category_slug=category_slug,
            wikidata=wikidata,
            youtube=youtube,
            open_library=open_library,
            include_activities=True,
            **options,
        )


def _discovery_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, CategoryNotFound):
        return HTTPException(status_code=404, detail=str(exc))

    if isinstance(exc, DiscoveryUnavailable):
        return HTTPException(status_code=503, detail=str(exc))

    return HTTPException(
        status_code=502,
        detail=SOURCES_UNAVAILABLE_MESSAGE,
    )


def _limit_discoveries(request: Request, visitor: UserPreferences) -> None:
    """Finding a discovery calls several outside services: ration it."""

    message = "You've found a lot of discoveries."

    enforce("discover_visitor", str(visitor.id), message)
    enforce("discover_address", client_address(request), message)
    enforce("discover_global", "all", "Curio is very busy right now.")


def _get_discovery_or_404(
    db: Session,
    discovery_id: int,
    visitor: UserPreferences,
) -> Discovery:
    """Only ever returns a discovery that belongs to this visitor."""

    discovery = (
        db.query(Discovery)
        .filter(
            Discovery.id == discovery_id,
            Discovery.user_id == visitor.id,
        )
        .first()
    )

    if discovery is None:
        raise HTTPException(
            status_code=404,
            detail="Discovery not found.",
        )

    return discovery


# ---------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------


@router.get("/categories")
def get_categories(db: Session = Depends(get_db)):
    """Return all active discovery categories."""

    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True))
        .order_by(Category.name)
        .all()
    )

    return [
        {
            "id": category.id,
            "name": category.name,
            "slug": category.slug,
            "description": category.description,
        }
        for category in categories
    ]


# ---------------------------------------------------------------------
# Discoveries
# ---------------------------------------------------------------------


@router.post("/discoveries/random", status_code=201)
def create_random_discovery(
    request: Request,
    category_slug: str | None = Query(
        default=None,
        min_length=1,
        max_length=80,
    ),
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Generate and save a random Curio discovery."""

    _limit_discoveries(request, visitor)

    try:
        discovery = run_discovery(db, category_slug, preferences=visitor)

    except (CategoryNotFound, DiscoveryUnavailable, *SOURCE_ERRORS) as exc:
        raise _discovery_http_error(exc) from exc

    return serialize_discovery(discovery)


@router.get("/discoveries")
def list_discoveries(
    saved: bool | None = None,
    status: Literal["new", "completed", "skipped"] | None = None,
    content_type: Literal["read", "watch", "do"] | None = None,
    category_slug: str | None = Query(default=None, max_length=80),
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """List this visitor's discoveries, newest first (history and saved)."""

    query = db.query(Discovery).filter(Discovery.user_id == visitor.id)

    if saved is not None:
        query = query.filter(Discovery.is_saved.is_(saved))

    if status:
        query = query.filter(Discovery.status == status)

    if content_type:
        query = query.filter(Discovery.content_type == content_type)

    if category_slug:
        query = query.join(Category).filter(
            Category.slug == category_slug
        )

    if q and q.strip():
        query = query.filter(
            func.lower(Discovery.title).contains(
                q.strip().lower(),
                autoescape=True,
            )
        )

    total = query.count()

    items = (
        query.order_by(Discovery.created_at.desc(), Discovery.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [serialize_discovery(item) for item in items],
    }


@router.get("/discoveries/{discovery_id}")
def get_discovery(
    discovery_id: int,
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    return serialize_discovery(
        _get_discovery_or_404(db, discovery_id, visitor)
    )


@router.patch("/discoveries/{discovery_id}")
def update_discovery(
    discovery_id: int,
    update: DiscoveryUpdate,
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Save, unsave, complete or skip a discovery."""

    discovery = _get_discovery_or_404(db, discovery_id, visitor)

    changes = update.model_dump(exclude_unset=True, exclude_none=True)

    if not changes:
        raise HTTPException(
            status_code=400,
            detail="Nothing to update.",
        )

    for field, value in changes.items():
        setattr(discovery, field, value)

    db.commit()
    db.refresh(discovery)

    return serialize_discovery(discovery)


@router.get("/stats")
def get_stats(
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Counts shown in the 'Your journey' summary."""

    def count(*conditions) -> int:
        return (
            db.query(func.count(Discovery.id))
            .filter(Discovery.user_id == visitor.id, *conditions)
            .scalar()
            or 0
        )

    return {
        "discovered": count(),
        "completed": count(Discovery.status == "completed"),
        "skipped": count(Discovery.status == "skipped"),
        "saved": count(Discovery.is_saved.is_(True)),
    }


# ---------------------------------------------------------------------
# Daily discovery
# ---------------------------------------------------------------------


def _daily_payload(
    preferences: UserPreferences,
    discovery: Discovery | None,
    status: str,
    message: str | None = None,
) -> dict:
    return {
        "status": status,
        "date": local_now(preferences).date().isoformat(),
        "time": preferences.daily_discovery_time,
        "timezone": preferences.timezone,
        "message": message,
        "discovery": (
            serialize_discovery(discovery) if discovery else None
        ),
    }


@router.get("/daily")
def get_daily(
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Today's daily discovery, created on demand once it is due.

    status is one of: ready, scheduled, disabled, unavailable.
    """

    preferences = visitor

    existing = get_daily_discovery(
        db,
        local_now(preferences).date(),
        preferences.id,
    )

    if existing is not None:
        return _daily_payload(preferences, existing, "ready")

    if not preferences.daily_discovery_enabled:
        return _daily_payload(preferences, None, "disabled")

    try:
        discovery = ensure_daily_discovery(db, run_discovery, preferences)

    except (DiscoveryUnavailable, *SOURCE_ERRORS):
        return _daily_payload(
            preferences,
            None,
            "unavailable",
            "Today's discovery couldn't be created yet. Try again shortly.",
        )

    if discovery is None:
        return _daily_payload(preferences, None, "scheduled")

    return _daily_payload(preferences, discovery, "ready")


@router.post("/daily", status_code=201)
def create_daily_now(
    request: Request,
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Open today's discovery now, even before the scheduled time."""

    preferences = visitor

    if get_daily_discovery(
        db, local_now(preferences).date(), preferences.id
    ) is None:
        _limit_discoveries(request, visitor)

    try:
        discovery = ensure_daily_discovery(
            db,
            run_discovery,
            preferences,
            force=True,
        )

    except (DiscoveryUnavailable, *SOURCE_ERRORS) as exc:
        raise _discovery_http_error(exc) from exc

    return _daily_payload(preferences, discovery, "ready")


# ---------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------


@router.get("/preferences")
def get_preferences(
    visitor: UserPreferences = Depends(current_visitor),
):
    return serialize_preferences(visitor)


@router.put("/preferences")
def update_preferences(
    update: PreferencesUpdate,
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Update any of the user's settings; omitted fields are unchanged."""

    preferences = visitor
    changes = update.model_dump(exclude_unset=True)

    if not changes:
        raise HTTPException(status_code=400, detail="Nothing to update.")

    if changes.get("timezone") is not None:
        if not is_valid_timezone(changes["timezone"]):
            raise HTTPException(
                status_code=422,
                detail="That timezone isn't recognised.",
            )

        preferences.timezone = changes["timezone"].strip()

    if changes.get("daily_discovery_enabled") is not None:
        preferences.daily_discovery_enabled = changes[
            "daily_discovery_enabled"
        ]

    if changes.get("daily_discovery_time") is not None:
        preferences.daily_discovery_time = changes["daily_discovery_time"]

    if changes.get("randomness_level") is not None:
        preferences.randomness_level = changes["randomness_level"]

    if changes.get("category_slugs") is not None:
        slugs = list(dict.fromkeys(changes["category_slugs"]))

        categories = (
            db.query(Category)
            .filter(
                Category.slug.in_(slugs),
                Category.is_active.is_(True),
            )
            .all()
        )

        unknown = set(slugs) - {category.slug for category in categories}

        if unknown:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Unknown categories: "
                    + ", ".join(sorted(unknown))
                ),
            )

        preferences.selected_categories = categories

    db.commit()
    db.refresh(preferences)

    return serialize_preferences(preferences)


# ---------------------------------------------------------------------
# AI assistant
# ---------------------------------------------------------------------


def _ask_ai(task, visitor: UserPreferences):
    """Run an AI task and translate failures into HTTP errors."""

    if not ai_is_configured():
        raise HTTPException(
            status_code=503,
            detail=AI_NOT_CONFIGURED_MESSAGE,
        )

    enforce("ai_visitor", str(visitor.id), "You've asked a lot of questions.")
    enforce("ai_global", "all", "The assistant has reached its limit for today.")

    try:
        with AIClient() as client:
            return task(client)

    except AIUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail=AI_NOT_CONFIGURED_MESSAGE,
        ) from exc

    except AIAPIError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI assistant is unavailable right now.",
        ) from exc


@router.post("/discoveries/{discovery_id}/explain")
def explain(
    discovery_id: int,
    refresh: bool = False,
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Why this discovery is interesting (generated once, then kept)."""

    discovery = _get_discovery_or_404(db, discovery_id, visitor)

    if discovery.why_interesting and not refresh:
        return {"why_interesting": discovery.why_interesting}

    text = _ask_ai(
        lambda client: explain_discovery(client, discovery),
        visitor,
    )

    discovery.why_interesting = text
    db.commit()

    return {"why_interesting": text}


@router.post("/discoveries/{discovery_id}/ask")
def ask(
    discovery_id: int,
    request: QuestionRequest,
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Answer a question about a discovery."""

    discovery = _get_discovery_or_404(db, discovery_id, visitor)

    answer = _ask_ai(
        lambda client: answer_question(
            client,
            discovery,
            request.question,
        ),
        visitor,
    )

    return {"answer": answer}


# ---------------------------------------------------------------------
# Privacy
# ---------------------------------------------------------------------


@router.delete("/me")
def delete_my_data(
    response: Response,
    db: Session = Depends(get_db),
    visitor: UserPreferences = Depends(current_visitor),
):
    """Erase this visitor and everything stored for them."""

    db.delete(visitor)
    db.commit()

    response.delete_cookie(COOKIE_NAME, path="/")

    return {"deleted": True}
