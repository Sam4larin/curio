from sqlalchemy.orm import Session

from .models import Category, UserPreferences


CATEGORY_SEEDS = [
    {
        "name": "History",
        "slug": "history",
        "description": "Historical events, empires and civilisations.",
    },
    {
        "name": "Science",
        "slug": "science",
        "description": "Space, physics, biology and scientific discoveries.",
    },
    {
        "name": "Geography",
        "slug": "geography",
        "description": "Countries, cities, islands and natural wonders.",
    },
    {
        "name": "Culture",
        "slug": "culture",
        "description": "Traditions, languages, etiquette and festivals.",
    },
    {
        "name": "Food",
        "slug": "food",
        "description": "Food origins, traditional dishes and culinary practices.",
    },
    {
        "name": "Literature",
        "slug": "literature",
        "description": "Fairy tales, folklore, mythology and classic stories.",
    },
    {
        "name": "Sports",
        "slug": "sports",
        "description": "Sports, competitions and sporting history.",
    },
    {
        "name": "Technology",
        "slug": "technology",
        "description": "AI, robotics, inventions and engineering.",
    },
    {
        "name": "Psychology",
        "slug": "psychology",
        "description": "Human behaviour, cognition and decision-making.",
    },
    {
        "name": "Arts",
        "slug": "arts",
        "description": "Architecture, painting, photography and music.",
    },
    {
        "name": "Business",
        "slug": "business",
        "description": "Companies, business models and entrepreneurship.",
    },
    {
        "name": "Wildcard",
        "slug": "wildcard",
        "description": "Unexpected discoveries from any subject.",
    },
]


def seed_initial_data(db: Session) -> None:
    """Insert default categories and preferences if missing."""

    existing_slugs = {
        slug
        for (slug,) in db.query(Category.slug).all()
    }

    for category_data in CATEGORY_SEEDS:
        if category_data["slug"] not in existing_slugs:
            db.add(Category(**category_data))

    preferences = db.get(UserPreferences, 1)

    if preferences is None:
        db.add(UserPreferences(id=1))

    db.commit()