"""
Channel Content Dumper (Text Only).
Fetches messages and saves them as raw data for processing.
"""

import json
import shutil
from pathlib import Path
from typing import List, Dict, Any

from pyrogram.types import Message

from common import get_settings, get_logger
from services.worker_tg_scraper.client import SessionManager

logger = get_logger(__name__)


class ChannelDumper:
    def __init__(self, task_id: str):
        self.settings = get_settings()
        self.task_id = task_id
        self.base_dir = Path(self.settings.temp_dir) / self.task_id
        self.json_path = self.base_dir / "dump.json"

    def _prepare_dirs(self):
        if self.base_dir.exists():
            shutil.rmtree(self.base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def cleanup(self):
        if self.base_dir.exists():
            shutil.rmtree(self.base_dir)
            logger.info("dumper_cleanup_done", task_id=self.task_id)

    async def dump_channel(
        self,
        target_channel: str,
        limit: int = 100,
        text_only: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Fetch messages and save to JSON.
        Returns list of processed message dicts.
        """
        self._prepare_dirs()
        
        manager = await SessionManager.get_instance()
        client = await manager.get_client()
        
        dumped_messages = []
        
        logger.info("dumper_start", channel=target_channel, limit=limit)
        
        try:
            async for message in client.get_chat_history(chat_id=target_channel, limit=limit):
                # Filter logic if needed
                # For archive we want everything that has text or caption
                text = message.text or message.caption
                
                if text_only and not text:
                    continue
                    
                msg_data = {
                    "id": message.id,
                    "date": message.date.isoformat(),
                    "text": text,
                    "views": message.views,
                    "link": message.link,
                    "has_media": bool(message.media),
                    "media_type": str(message.media) if message.media else None
                }
                dumped_messages.append(msg_data)
        
            # Save to JSON
            with open(self.json_path, 'w', encoding='utf-8') as f:
                json.dump(dumped_messages, f, ensure_ascii=False, indent=2)
                
            logger.info("dumper_finished", count=len(dumped_messages))
            return dumped_messages

        except Exception as e:
            logger.error("dumper_failed", error=str(e))
            self.cleanup()
            raise e
