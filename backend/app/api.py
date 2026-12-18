from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .database import get_db
from .models import Category
from .discovery.engine import (
    CategoryNotFound,
    DiscoveryUnavailable,
    generate_random_discovery,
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


@router.post("/discoveries/random", status_code=201)
def create_random_discovery(
    category_slug: str | None = Query(
        default=None,
        min_length=1,
        max_length=80,
    ),
    db: Session = Depends(get_db),
):
    """Generate and save a random Curio discovery."""

    try:
        with (
            WikipediaClient() as wikipedia,
            WikidataClient() as wikidata,
            YouTubeClient() as youtube,
            OpenLibraryClient() as open_library,
        ):
            discovery = generate_random_discovery(
                db=db,
                wikipedia=wikipedia,
                category_slug=category_slug,
                wikidata=wikidata,
                youtube=youtube,
                open_library=open_library,
                include_activities=True,    
            )

    except CategoryNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except DiscoveryUnavailable as exc:
        raise HTTPException(
            status_code=503,
            detail=str(exc),
        ) from exc

    except (
        WikipediaAPIError,
        WikidataAPIError,
        YouTubeAPIError,
        OpenLibraryAPIError,
    ) as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Discovery sources are currently unavailable. "
                "Please try again."
            ),
        ) from exc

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
        "estimated_minutes": discovery.estimated_minutes,
        "status": discovery.status,
        "is_saved": discovery.is_saved,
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