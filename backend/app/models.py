from datetime import date, datetime
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


# Connects selected categories to preferences.
preference_categories = Table(
    "preference_categories",
    Base.metadata,
    Column(
        "preference_id",
        ForeignKey("user_preferences.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "category_id",
        ForeignKey("categories.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    preferences: Mapped[list["UserPreferences"]] = relationship(
        secondary=preference_categories,
        back_populates="selected_categories",
    )

    discoveries: Mapped[list["Discovery"]] = relationship(
        back_populates="category",
    )


class UserPreferences(Base):
    """One anonymous visitor: their settings and (via discoveries) data.

    A visitor is identified only by a random token kept in a cookie in
    their own browser; just its SHA-256 hash is stored here. No name,
    email or account exists anywhere.
    """

    __tablename__ = "user_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    visitor_hash: Mapped[str | None] = mapped_column(
        String(64),
        unique=True,
        nullable=True,
    )

    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=True,
    )

    timezone: Mapped[str] = mapped_column(
        String(64),
        default="Africa/Lagos",
        nullable=False,
    )

    daily_discovery_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    daily_discovery_time: Mapped[str] = mapped_column(
        String(5),
        default="07:00",
        nullable=False,
    )

    randomness_level: Mapped[str] = mapped_column(
        String(20),
        default="balanced",
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    selected_categories: Mapped[list["Category"]] = relationship(
        secondary=preference_categories,
        back_populates="preferences",
    )

    discoveries: Mapped[list["Discovery"]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
    )


class Discovery(Base):
    __tablename__ = "discoveries"

    __table_args__ = (
        # A topic can only be discovered once per visitor, and a visitor
        # has at most one daily discovery per date.
        UniqueConstraint("user_id", "topic_key", name="uq_discovery_user_topic"),
        UniqueConstraint("user_id", "scheduled_date", name="uq_discovery_user_day"),
        # Rows without an owner (tests, scripts) keep the original
        # global rules; NULLs are otherwise never equal in a unique index.
        Index(
            "uq_discovery_unowned_topic",
            "topic_key",
            unique=True,
            sqlite_where=text("user_id IS NULL"),
            postgresql_where=text("user_id IS NULL"),
        ),
        Index(
            "uq_discovery_unowned_day",
            "scheduled_date",
            unique=True,
            sqlite_where=text("user_id IS NULL"),
            postgresql_where=text("user_id IS NULL"),
        ),
        CheckConstraint(
            "content_type IN ('read', 'watch', 'listen', 'do', 'mixed')",
            name="valid_discovery_content_type",
        ),
        CheckConstraint(
            "status IN ('new', 'completed', 'skipped')",
            name="valid_discovery_status",
        ),
        CheckConstraint(
            "estimated_minutes IS NULL OR estimated_minutes > 0",
            name="positive_estimated_minutes",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("user_preferences.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id"),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)

    # A stable identifier used to prevent duplicate discoveries.
    topic_key: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    content_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    introduction: Mapped[str] = mapped_column(Text, nullable=False)

    why_interesting: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    estimated_minutes: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    # A representative image (article thumbnail, video still or book
    # cover). Optional: activities and some entities have none.
    image_url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="new",
        nullable=False,
    )

    is_saved: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    is_daily: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False,
    )

    # Only daily discoveries receive a scheduled date.
    # The unique constraint prevents two daily discoveries
    # from being assigned to the same date.
    scheduled_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    category: Mapped["Category"] = relationship(
        back_populates="discoveries",
    )

    owner: Mapped["UserPreferences | None"] = relationship(
        back_populates="discoveries",
    )

    resources: Mapped[list["DiscoveryResource"]] = relationship(
        back_populates="discovery",
        cascade="all, delete-orphan",
        order_by="DiscoveryResource.position",
    )


class DiscoveryResource(Base):
    __tablename__ = "discovery_resources"

    __table_args__ = (
        CheckConstraint(
            "resource_type IN ('read', 'watch', 'listen', 'activity')",
            name="valid_resource_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)

    discovery_id: Mapped[int] = mapped_column(
        ForeignKey("discoveries.id", ondelete="CASCADE"),
        nullable=False,
    )

    resource_type: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    title: Mapped[str] = mapped_column(String(200), nullable=False)

    url: Mapped[str | None] = mapped_column(
        String(1000),
        nullable=True,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    source_name: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    position: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    discovery: Mapped["Discovery"] = relationship(
        back_populates="resources",
    )