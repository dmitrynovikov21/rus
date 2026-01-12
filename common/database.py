"""
Database configuration and models using SQLAlchemy 2.0 with async support.
All database operations must be asynchronous.
"""

import enum
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncGenerator, Optional
from uuid import uuid4

from sqlalchemy import (
    BIGINT,
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base, relationship

from .settings import get_settings

# Base class for all models
Base = declarative_base()


# Enums
class TaskStatus(str, enum.Enum):
    """Task execution status."""

    QUEUED = "queued"
    PROCESSING = "processing"
    UPLOADING = "uploading"
    COMPLETED = "completed"
    FAILED = "failed"


class Platform(str, enum.Enum):
    """Supported video platforms."""

    YOUTUBE = "youtube"
    TIKTOK = "tiktok"
    INSTAGRAM = "instagram"
    TELEGRAM = "telegram"
    OTHER = "other"


class BotType(str, enum.Enum):
    """Bot type identifier."""

    DOWNLOADER = "downloader"
    CONVERTER = "converter"
    COMPRESSOR = "compressor"


class BroadcastStatus(str, enum.Enum):
    """Broadcast campaign status."""

    DRAFT = "draft"
    QUEUED = "queued"
    SENDING = "sending"
    COMPLETED = "completed"
    FAILED = "failed"


class UserSegment(str, enum.Enum):
    """User segmentation for targeted broadcasts."""

    ALL = "all"
    ACTIVE_7D = "active_7d"
    INACTIVE_30D = "inactive_30d"
    BLOCKED = "blocked"
    NEWBIES = "newbies"
    POWER_USERS = "power_users"


# Models
class User(Base):
    """
    User model representing Telegram users across all bots.
    Shared table for the entire bot ecosystem.
    """

    __tablename__ = "users"

    id = Column(BIGINT, primary_key=True, autoincrement=True)
    telegram_id = Column(BIGINT, unique=True, nullable=False, index=True)
    username = Column(String(32), nullable=True)
    full_name = Column(String(255), nullable=False)
    language_code = Column(String(10), nullable=True, default="en")
    
    # Bot tracking
    first_bot_seen = Column(Enum(BotType), nullable=False, default=BotType.DOWNLOADER)
    source_bot = Column(Enum(BotType), nullable=False, default=BotType.DOWNLOADER)
    
    # Status
    is_active = Column(Boolean, default=True, nullable=False)
    is_blocked = Column(Boolean, default=False, nullable=False)  # User blocked the bot
    
    # Activity tracking
    last_active = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    tasks = relationship("Task", back_populates="user", cascade="all, delete-orphan")
    activity_logs = relationship("ActivityLog", back_populates="user", cascade="all, delete-orphan")

    # Indexes
    __table_args__ = (
        Index("ix_users_is_blocked", "is_blocked"),
        Index("ix_users_last_active", "last_active"),
        Index("ix_users_first_bot_seen", "first_bot_seen"),
    )

    def __repr__(self) -> str:
        return f"<User(id={self.id}, telegram_id={self.telegram_id}, username={self.username})>"


class Task(Base):
    """
    Task model for tracking all bot operations (downloads, conversions, compressions).
    Used for analytics and debugging.
    """

    __tablename__ = "tasks"

    # Primary fields
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id = Column(BIGINT, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    bot_type = Column(Enum(BotType), nullable=False, index=True)

    # Download-specific fields
    source_url = Column(Text, nullable=True)
    platform = Column(Enum(Platform), nullable=True)

    # Status tracking
    status = Column(Enum(TaskStatus), default=TaskStatus.QUEUED, nullable=False, index=True)
    error_message = Column(Text, nullable=True)

    # File information
    file_size_bytes = Column(BIGINT, nullable=True)
    file_path = Column(Text, nullable=True)

    # Timing
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    processing_time = Column(Float, nullable=True)  # Seconds

    # Relationships
    user = relationship("User", back_populates="tasks")

    # Indexes for analytics queries
    __table_args__ = (
        Index("ix_tasks_user_status", "user_id", "status"),
        Index("ix_tasks_bot_type_status", "bot_type", "status"),
        Index("ix_tasks_created_at_desc", created_at.desc()),
    )

    def __repr__(self) -> str:
        return f"<Task(id={self.id}, user_id={self.user_id}, status={self.status}, bot_type={self.bot_type})>"

    def mark_processing(self) -> None:
        """Mark task as processing."""
        self.status = TaskStatus.PROCESSING

    def mark_uploading(self) -> None:
        """Mark task as uploading."""
        self.status = TaskStatus.UPLOADING

    def mark_completed(self, file_size_bytes: Optional[int] = None) -> None:
        """
        Mark task as completed.
        
        Args:
            file_size_bytes: Size of the processed file in bytes
        """
        from datetime import timezone
        self.status = TaskStatus.COMPLETED
        self.completed_at = datetime.now(timezone.utc)
        if self.created_at and self.completed_at:
            self.processing_time = (self.completed_at - self.created_at).total_seconds()
        if file_size_bytes:
            self.file_size_bytes = file_size_bytes

    def mark_failed(self, error_message: str) -> None:
        """
        Mark task as failed with error message.
        
        Args:
            error_message: Error description
        """
        from datetime import timezone
        self.status = TaskStatus.FAILED
        self.error_message = error_message
        self.completed_at = datetime.now(timezone.utc)
        if self.created_at and self.completed_at:
            self.processing_time = (self.completed_at - self.created_at).total_seconds()


class Broadcast(Base):
    """
    Broadcast model for managing message campaigns to user segments.
    Used by admin panel for targeted messaging.
    """

    __tablename__ = "broadcasts"

    # Primary fields
    id = Column(BIGINT, primary_key=True, autoincrement=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Targeting
    segment = Column(Enum(UserSegment), default=UserSegment.ALL, nullable=False)
    target_bot = Column(Enum(BotType), nullable=True)  # None = all bots
    
    # Content
    message_text = Column(Text, nullable=False)
    button_text = Column(String(255), nullable=True)
    button_url = Column(String(500), nullable=True)
    image_file_id = Column(String(255), nullable=True)

    # Stats
    target_count = Column(BIGINT, default=0, nullable=False)
    sent_count = Column(BIGINT, default=0, nullable=False)
    blocked_count = Column(BIGINT, default=0, nullable=False)
    failed_count = Column(BIGINT, default=0, nullable=False)

    # Status
    status = Column(Enum(BroadcastStatus), default=BroadcastStatus.DRAFT, nullable=False)

    # Timing
    scheduled_at = Column(DateTime(timezone=True), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Indexes
    __table_args__ = (
        Index("ix_broadcasts_status", "status"),
        Index("ix_broadcasts_created_at_desc", created_at.desc()),
    )

    def __repr__(self) -> str:
        return f"<Broadcast(id={self.id}, segment={self.segment}, status={self.status}, sent={self.sent_count}/{self.target_count})>"


class ActivityLog(Base):
    """
    Activity log for tracking user actions across all bots.
    Used for analytics and user behavior analysis.
    """

    __tablename__ = "activity_logs"

    id = Column(BIGINT, primary_key=True, autoincrement=True)
    user_id = Column(BIGINT, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Action details
    bot_name = Column(Enum(BotType), nullable=False)
    action_type = Column(String(50), nullable=False)  # download, convert, compress, start, etc.
    action_data = Column(Text, nullable=True)  # JSON with extra data (url, format, etc.)
    
    # Timing
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Relationships
    user = relationship("User", back_populates="activity_logs")

    # Indexes
    __table_args__ = (
        Index("ix_activity_logs_bot_action", "bot_name", "action_type"),
        Index("ix_activity_logs_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<ActivityLog(id={self.id}, user_id={self.user_id}, action={self.action_type})>"


class AdConfig(Base):
    """
    Ad configuration for footer ads in all bots.
    Cached in Redis for fast access.
    """

    __tablename__ = "ad_configs"

    id = Column(BIGINT, primary_key=True, autoincrement=True)
    
    # Targeting
    bot_type = Column(String(20), nullable=False, default="all")  # all, downloader, converter, compressor
    
    # Content
    footer_text = Column(Text, nullable=False)
    
    # Status
    is_active = Column(Boolean, default=True, nullable=False)
    priority = Column(BIGINT, default=0, nullable=False)  # Higher = shown first
    
    # Timing
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    # Indexes
    __table_args__ = (
        Index("ix_ad_configs_bot_type_active", "bot_type", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<AdConfig(id={self.id}, bot_type={self.bot_type}, is_active={self.is_active})>"


# Database engine management
_engine: Optional[AsyncEngine] = None
_session_maker: Optional[async_sessionmaker[AsyncSession]] = None


def get_async_engine() -> AsyncEngine:
    """
    Get or create async database engine.
    Uses connection pooling for optimal performance.
    
    Returns:
        Configured async SQLAlchemy engine
    """
    global _engine

    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            str(settings.database_url),
            echo=settings.db_echo,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_pre_ping=True,  # Validate connections before using
            pool_recycle=3600,  # Recycle connections after 1 hour
        )

    return _engine


def get_session_maker() -> async_sessionmaker[AsyncSession]:
    """
    Get or create async session maker.
    
    Returns:
        Configured async session maker
    """
    global _session_maker

    if _session_maker is None:
        engine = get_async_engine()
        _session_maker = async_sessionmaker(
            engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autocommit=False,
            autoflush=False,
        )

    return _session_maker


@asynccontextmanager
async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Get async database session as context manager.
    
    Yields:
        AsyncSession: Database session
        
    Example:
        >>> async with get_async_session() as session:
        ...     user = await session.get(User, user_id)
        ...     await session.commit()
    """
    session_maker = get_session_maker()
    async with session_maker() as session:
        try:
            yield session
        finally:
            await session.close()


async def init_database() -> None:
    """
    Initialize database tables.
    Should be called once at application startup.
    
    Note:
        In production, use Alembic migrations instead.
    """
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def close_database() -> None:
    """
    Close database connections.
    Should be called at application shutdown.
    """
    global _engine, _session_maker

    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_maker = None
