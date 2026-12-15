from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .database import get_db
from .models import Category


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