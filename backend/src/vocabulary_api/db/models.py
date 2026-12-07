from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from vocabulary_api.db.base import Base


# ============================================================
# USER
# ============================================================


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
        index=True,
    )

    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    categories: Mapped[list["Category"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )

    words: Mapped[list["Word"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class PendingRegistration(Base):
    __tablename__ = "pending_registrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    verification_code_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


# ============================================================
# LANGUAGE
# ============================================================


class Language(Base):
    __tablename__ = "languages"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    code: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        unique=True,
    )

    name: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        unique=True,
    )

    words: Mapped[list["Word"]] = relationship(
        back_populates="language",
    )


# ============================================================
# CATEGORY
# ============================================================


class Category(Base):
    __tablename__ = "categories"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "name",
            name="uq_categories_user_name",
        ),
        CheckConstraint(
            "char_length(trim(name)) >= 1",
            name="ck_categories_name_min_length",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(80),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    user: Mapped["User"] = relationship(
        back_populates="categories",
    )

    words: Mapped[list["Word"]] = relationship(
        back_populates="category",
    )


# ============================================================
# WORD
# ============================================================


class Word(Base):
    __tablename__ = "words"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "language_id",
            "term",
            name="uq_words_user_language_term",
        ),
        CheckConstraint(
            "char_length(trim(term)) >= 1",
            name="ck_words_term_min_length",
        ),
        CheckConstraint(
            "char_length(trim(translation)) >= 1",
            name="ck_words_translation_min_length",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    language_id: Mapped[int] = mapped_column(
        ForeignKey("languages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    term: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    transcription: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    translation: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    example_sentence: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped["User"] = relationship(
        back_populates="words",
    )

    language: Mapped["Language"] = relationship(
        back_populates="words",
    )

    category: Mapped["Category | None"] = relationship(
        back_populates="words",
    )

    review_card: Mapped["ReviewCard | None"] = relationship(
        back_populates="word",
        cascade="all, delete-orphan",
        uselist=False,
    )


# ============================================================
# REVIEW CARD
# ============================================================


class ReviewCard(Base):
    __tablename__ = "review_cards"

    __table_args__ = (
        CheckConstraint(
            "stability IS NULL OR stability >= 0",
            name="ck_review_cards_stability",
        ),
        CheckConstraint(
            "difficulty IS NULL OR (difficulty >= 1 AND difficulty <= 10)",
            name="ck_review_cards_difficulty",
        ),
        CheckConstraint(
            "reps >= 0",
            name="ck_review_cards_reps",
        ),
        CheckConstraint(
            "lapses >= 0",
            name="ck_review_cards_lapses",
        ),
        CheckConstraint(
            "state IN ('new', 'learning', 'review', 'relearning')",
            name="ck_review_cards_state",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    word_id: Mapped[int] = mapped_column(
        ForeignKey("words.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )

    last_reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    stability: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    difficulty: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    state: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="new",
        server_default=text("'new'"),
    )

    reps: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    lapses: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    word: Mapped["Word"] = relationship(
        back_populates="review_card",
    )

    review_logs: Mapped[list["ReviewLog"]] = relationship(
        back_populates="card",
        cascade="all, delete-orphan",
    )


# ============================================================
# REVIEW LOG
# ============================================================


class ReviewLog(Base):
    __tablename__ = "review_logs"

    __table_args__ = (
        CheckConstraint(
            "rating >= 1 AND rating <= 4",
            name="ck_review_logs_rating",
        ),
        CheckConstraint(
            "elapsed_days >= 0",
            name="ck_review_logs_elapsed_days",
        ),
        CheckConstraint(
            "scheduled_days >= 0",
            name="ck_review_logs_scheduled_days",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    card_id: Mapped[int] = mapped_column(
        ForeignKey("review_cards.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # 1 = Again, 2 = Hard, 3 = Good, 4 = Easy
    rating: Mapped[int] = mapped_column(
        SmallInteger,
        nullable=False,
    )

    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    elapsed_days: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0,
    )

    scheduled_days: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0,
    )

    stability: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    difficulty: Mapped[float | None] = mapped_column(
        Float,
        nullable=True,
    )

    card: Mapped["ReviewCard"] = relationship(
        back_populates="review_logs",
    )
