"""
Core Logic for Telegram Channel Scraper.
Handles message fetching, media downloading/forwarding, and cleanup.
"""

import asyncio
import shutil
import zipfile
import os
from datetime import datetime
from pathlib import Path
from typing import List, Tuple, Literal

from pyrogram import Client
from pyrogram.types import Message
from pyrogram.enums import MessageMediaType
from pyrogram.errors import FloodWait

from common import get_settings, get_logger

logger = get_logger(__name__)


class ChannelScraper:
    def __init__(self, client: Client, task_id: str):
        self.client = client
        self.settings = get_settings()
        self.task_id = str(task_id)
        self.base_dir = Path(self.settings.temp_dir) / self.task_id
        self.downloads_dir = self.base_dir / "downloads"

    def _prepare_dirs(self):
        """Create necessary directories."""
        if self.base_dir.exists():
            shutil.rmtree(self.base_dir)
        self.downloads_dir.mkdir(parents=True, exist_ok=True)

    def _cleanup(self):
        """Remove temporary files."""
        if self.base_dir.exists():
            shutil.rmtree(self.base_dir)
            logger.info("scraper_cleanup_done", task_id=self.task_id)

    def _filter_message(
        self, 
        message: Message, 
        media_filter: Literal['photo', 'video', 'all']
    ) -> bool:
        """
        Check if message matches media filter.
        
        Args:
            message: Telegram message
            media_filter: Filter type
            
        Returns:
            True if message matches filter
        """
        if not message.media:
            return False
        
        if media_filter == 'all':
            return True
        elif media_filter == 'photo':
            return message.photo is not None
        elif media_filter == 'video':
            return message.video is not None or message.animation is not None
        
        return False

    async def scrape(
        self,
        target_channel: str,
        limit: int = 10,
        offset_id: int = 0,
        media_filter: Literal['photo', 'video', 'all'] = 'all',
        use_copy: bool = True
    ) -> List[Message]:
        """
        Main entry point: Scrape messages and filter by media type.
        
        Args:
            target_channel: Channel username
            limit: Number of messages to fetch
            offset_id: Start from this message ID
            media_filter: Filter by media type
            use_copy: If True, use copy_message (only if not protected)
            
        Returns:
            List of messages (for copy mode) or empty list (for download mode)
        """
        self._prepare_dirs()
        
        try:
            logger.info(
                "scraper_start",
                channel=target_channel,
                limit=limit,
                media_filter=media_filter,
                use_copy=use_copy
            )
            
            # Fetch messages with filtering
            messages: List[Message] = []
            async for message in self.client.get_chat_history(
                chat_id=target_channel,
                limit=limit * 3,  # Fetch more to account for filtering
                offset_id=offset_id
            ):
                if self._filter_message(message, media_filter):
                    messages.append(message)
                    if len(messages) >= limit:
                        break
                
                # FloodWait protection
                await asyncio.sleep(0.5)
            
            logger.info(
                "scraper_messages_filtered",
                found=len(messages),
                filter=media_filter
            )
            
            if not messages:
                raise ValueError(f"Не найдено медиа с фильтром '{media_filter}'")
            
            return messages
        
        except FloodWait as e:
            logger.warning("scraper_flood_wait", seconds=e.value)
            await asyncio.sleep(e.value)
            # Retry once
            return await self.scrape(
                target_channel, limit, offset_id, media_filter, use_copy
            )
        
        except Exception as e:
            logger.error("scraper_failed", error=str(e))
            self._cleanup()
            raise e

    async def download_message(self, message: Message) -> Path:
        """
        Download media from a single message (fallback for protected content).
        
        Args:
            message: Message with media
            
        Returns:
            Path to downloaded file
        """
        try:
            # Determine filename
            file_name = f"{message.id}"
            if message.video:
                file_name += ".mp4"
            elif message.photo:
                file_name += ".jpg"
            elif message.document:
                file_name += f"_{message.document.file_name}"
            elif message.animation:
                file_name += ".mp4"
            else:
                file_name += ".bin"

            file_path = self.downloads_dir / file_name

            # Download with progress
            await self.client.download_media(
                message,
                file_name=str(file_path)
            )
            
            logger.info("scraper_file_downloaded", file=file_name)
            return file_path

        except FloodWait as e:
            logger.warning("scraper_download_flood_wait", seconds=e.value)
            await asyncio.sleep(e.value)
            return await self.download_message(message)
        
        except Exception as e:
            logger.error("scraper_download_error", msg_id=message.id, error=str(e))
            raise e





