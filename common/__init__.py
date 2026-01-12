"""
Common module for shared code across all bot services.
Includes database models, settings, and logger configuration.
"""

from .settings import Settings, get_settings
from .logger import setup_logger, get_logger
from .database import (
    Base,
    User,
    Task,
    TaskStatus,
    Platform,
    BotType,
    BroadcastStatus,
    UserSegment,
    Broadcast,
    ActivityLog,
    AdConfig,
    init_database,
    close_database,
    get_async_session,
)
from .logger import get_logger
from .settings import get_settings, Settings
from .broker import SimpleBroker
from .rate_limiter import RateLimiter, QueueMonitor

__all__ = [
    # Database
    "Base",
    "User",
    "Task",
    "TaskStatus",
    "Platform",
    "BotType",
    "get_async_session",
    "init_database",
    "close_database",
    # Logger
    "get_logger",
    # Settings
    "get_settings",
    "Settings",
    # Broker
    "SimpleBroker",
    # Rate Limiting
    "RateLimiter",
    "QueueMonitor",
]
