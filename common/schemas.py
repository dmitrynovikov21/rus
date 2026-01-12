"""
Shared Pydantic schemas for all services.
Defines the contracts for tasks exchanged via Broker.
"""

from uuid import UUID
from typing import Optional, Literal
from pydantic import BaseModel, Field, HttpUrl


class DownloadTaskPayload(BaseModel):
    """
    Task for Video Downloader (YouTube, TikTok, Instagram).
    """
    task_id: UUID = Field(..., description="Unique task identifier")
    url: HttpUrl = Field(..., description="URL to download")
    chat_id: int = Field(..., description="Telegram chat ID to send result")
    message_id: int = Field(..., description="Status message ID for editing")
    user_id: int = Field(..., description="Database user ID")
    
    # Batch Processing Fields (Optional)
    batch_mode: bool = Field(False, description="Is part of a batch download")
    batch_total: Optional[int] = Field(None, description="Total files in batch")
    batch_index: Optional[int] = Field(None, description="Current file index in batch")


class ChannelValidationResult(BaseModel):
    """
    Result of channel availability validation.
    """
    accessible: bool = Field(..., description="Whether the channel is accessible")
    error_code: Optional[str] = Field(None, description="Error code if not accessible")
    error_message: Optional[str] = Field(None, description="Human-readable error message")
    channel_info: Optional[dict] = Field(None, description="Channel metadata if accessible")


class ChannelValidationTask(BaseModel):
    """
    Task for validating Telegram channel access.
    """
    task_id: UUID = Field(..., description="Unique task identifier")
    chat_id: int = Field(..., description="User's chat ID to send result")
    user_id: int = Field(..., description="Database user ID")
    message_id: int = Field(..., description="Status message ID for editing")
    target_channel: str = Field(..., description="Channel username to validate")


class TgScraperTask(BaseModel):
    """
    Task for Telegram Channel Scraper (Media).
    """
    task_id: UUID = Field(..., description="Unique task identifier")
    chat_id: int = Field(..., description="User's chat ID to send result")
    user_id: int = Field(..., description="Database user ID")
    message_id: int = Field(..., description="Status message ID for editing")
    
    target_channel: str = Field(..., description="Channel username or link (@channel)")
    limit_messages: int = Field(10, description="Number of messages to scrape", le=100)
    offset_id: int = Field(0, description="Message ID to start scraping from (0 = latest)")
    
    # New filter fields
    media_filter: Literal['photo', 'video', 'all'] = Field('all', description="Media type filter")
    has_protected_content: bool = Field(False, description="Whether channel has protected content")


class ChannelArchiveTask(BaseModel):
    """
    Task for Channel HTML Archive (Text-only).
    """
    task_id: UUID = Field(..., description="Unique task identifier")
    chat_id: int = Field(..., description="User's chat ID")
    user_id: int = Field(..., description="Database user ID")
    message_id: int = Field(..., description="Status message ID")
    target_channel: str = Field(..., description="Channel username")
    
    # Archive parameters
    limit: int = Field(100, description="Number of messages to archive", le=1000)
    text_only: bool = Field(True, description="Skip messages with media (photos/videos)")


class ConversionTask(BaseModel):
    """
    Task for Converter Bot (images, documents, audio/video).
    """
    task_id: UUID = Field(..., description="Unique task identifier")
    chat_id: int = Field(..., description="User's chat ID")
    user_id: int = Field(..., description="Database user ID")
    message_id: int = Field(..., description="Status message ID")
    
    # File info
    file_id: str = Field(..., description="Telegram file_id")
    original_name: str = Field(..., description="Original file name")
    target_format: str = Field(..., description="Target format (to_png, to_pdf, etc.)")


class CompressionTask(BaseModel):
    """
    Task for Compressor Bot (video, photo, PDF).
    """
    task_id: UUID = Field(..., description="Unique task identifier")
    chat_id: int = Field(..., description="User's chat ID")
    user_id: int = Field(..., description="Database user ID")
    message_id: int = Field(..., description="Status message ID")
    
    # File info
    file_id: str = Field(..., description="Telegram file_id")
    original_name: str = Field(..., description="Original file name")
    original_size: int = Field(..., description="Original file size in bytes")
    
    # Compression settings
    compression_level: Literal['light', 'medium', 'hard'] = Field('medium', description="Compression level")
