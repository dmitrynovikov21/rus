"""
Compression Worker - processes files from compress_queue.
Includes smart check: if compressed > original, return original.
"""

import asyncio
import os
import shutil
import tempfile
from pathlib import Path

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.types import FSInputFile

from common import (
    get_logger,
    get_settings,
    SimpleBroker,
)
from common.schemas import CompressionTask
from .compressor import process_compression

logger = get_logger(__name__)


class CompressionWorker:
    """Worker for processing compression tasks."""

    def __init__(self) -> None:
        self.settings = get_settings()
        
        from aiogram.client.session.aiohttp import AiohttpSession
        
        if self.settings.telegram_api_url != "https://api.telegram.org":
            from aiogram.client.telegram import TelegramAPIServer
            api_server = TelegramAPIServer.from_base(self.settings.telegram_api_url)
            session = AiohttpSession(api=api_server, timeout=300)
        else:
            session = AiohttpSession(timeout=300)
        
        self.bot = Bot(
            token=self.settings.bot_token,
            parse_mode=ParseMode.HTML,
            session=session,
        )

    async def process_task(self, task: CompressionTask) -> None:
        """Process a single compression task."""
        task_id = str(task.task_id)
        temp_dir = tempfile.mkdtemp(prefix=f"comp_{task_id[:8]}_")
        
        logger.info(
            "task_started",
            task_id=task_id,
            level=task.compression_level,
            original_size=task.original_size,
        )
        
        try:
            # Download file
            await self._update_status(task, "⏳ Скачиваю файл...")
            input_path = await self._download_file(task.file_id, temp_dir, task.original_name)
            
            original_size = os.path.getsize(input_path)
            
            # Compress
            await self._update_status(task, f"⚙️ Сжимаю ({task.compression_level})...")
            output_path = await process_compression(
                input_path,
                temp_dir,
                task.compression_level,
            )
            
            compressed_size = os.path.getsize(output_path)
            
            # Smart check: if compressed > original, return original
            if compressed_size >= original_size:
                logger.warning(
                    "compression_ineffective",
                    original=original_size,
                    compressed=compressed_size,
                )
                await self._send_original(task, input_path, original_size)
            else:
                # Send compressed file
                savings = ((original_size - compressed_size) / original_size) * 100
                await self._send_result(task, output_path, original_size, compressed_size, savings)
            
            logger.info("task_completed", task_id=task_id)
            
        except asyncio.TimeoutError:
            logger.error("task_timeout", task_id=task_id)
            await self._send_error(task, "⏱ Превышено время обработки")
            
        except Exception as e:
            logger.error("task_failed", task_id=task_id, error=str(e))
            await self._send_error(task, f"❌ Ошибка: {str(e)[:100]}")
            
        finally:
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)

    async def _download_file(
        self,
        file_id: str,
        temp_dir: str,
        original_name: str,
    ) -> str:
        """Download file from Telegram."""
        file = await self.bot.get_file(file_id)
        
        if not file.file_path:
            raise ValueError("Failed to get file path")
        
        ext = Path(original_name).suffix or Path(file.file_path).suffix or ""
        output_path = os.path.join(temp_dir, f"input{ext}")
        
        await self.bot.download_file(file.file_path, output_path)
        
        logger.info("file_downloaded", path=output_path, size=os.path.getsize(output_path))
        
        return output_path

    async def _send_result(
        self,
        task: CompressionTask,
        output_path: str,
        original_size: int,
        compressed_size: int,
        savings: float,
    ) -> None:
        """Send compressed file to user."""
        footer_ad = await self._get_footer_ad()
        
        caption = (
            f"✅ <b>Сжато!</b>\n\n"
            f"📊 Было: {original_size / (1024**2):.1f} МБ\n"
            f"📉 Стало: {compressed_size / (1024**2):.1f} МБ\n"
            f"💾 Экономия: {savings:.0f}%"
        )
        
        if footer_ad:
            caption += f"\n\n{footer_ad}"
        
        document = FSInputFile(output_path)
        
        ext = Path(output_path).suffix.lower()
        
        if ext in [".jpg", ".jpeg", ".png", ".webp"]:
            await self.bot.send_photo(
                chat_id=task.chat_id,
                photo=document,
                caption=caption,
            )
        elif ext == ".mp4":
            await self.bot.send_video(
                chat_id=task.chat_id,
                video=document,
                caption=caption,
                supports_streaming=True,
            )
        else:
            await self.bot.send_document(
                chat_id=task.chat_id,
                document=document,
                caption=caption,
            )
        
        try:
            await self.bot.delete_message(task.chat_id, task.message_id)
        except Exception:
            pass

    async def _send_original(
        self,
        task: CompressionTask,
        input_path: str,
        original_size: int,
    ) -> None:
        """Send original file when compression is ineffective."""
        footer_ad = await self._get_footer_ad()
        
        caption = (
            f"ℹ️ <b>Файл уже оптимизирован!</b>\n\n"
            f"Сжатие не дало результата.\n"
            f"Возвращаю оригинал ({original_size / (1024**2):.1f} МБ)."
        )
        
        if footer_ad:
            caption += f"\n\n{footer_ad}"
        
        document = FSInputFile(input_path)
        
        await self.bot.send_document(
            chat_id=task.chat_id,
            document=document,
            caption=caption,
        )
        
        try:
            await self.bot.delete_message(task.chat_id, task.message_id)
        except Exception:
            pass

    async def _update_status(self, task: CompressionTask, text: str) -> None:
        """Update status message."""
        try:
            await self.bot.edit_message_text(
                chat_id=task.chat_id,
                message_id=task.message_id,
                text=text,
            )
        except Exception:
            pass

    async def _send_error(self, task: CompressionTask, error_text: str) -> None:
        """Send error message."""
        try:
            await self.bot.edit_message_text(
                chat_id=task.chat_id,
                message_id=task.message_id,
                text=f"❌ <b>Ошибка сжатия</b>\n\n{error_text}",
            )
        except Exception:
            pass

    async def _get_footer_ad(self) -> str:
        """Get footer ad from Backend Core."""
        try:
            import aiohttp
            backend_url = self.settings.backend_core_url
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.get(f"{backend_url}/internal/ads/footer", params={"bot_type": "compressor"}) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("is_active") and data.get("text"):
                            return data["text"]
        except Exception as e:
            logger.warning("footer_ad_failed", error=str(e))
        
        return ""

    async def run(self) -> None:
        """Main worker loop."""
        logger.info("compressor_worker_starting")
        
        async with SimpleBroker(str(self.settings.redis_url)) as broker:
            while True:
                try:
                    task_data = await broker.dequeue("compress_queue", timeout=1)
                    
                    if task_data:
                        task = CompressionTask.model_validate_json(task_data)
                        await self.process_task(task)
                        
                except Exception as e:
                    logger.error("worker_error", error=str(e))
                    await asyncio.sleep(1)
                
                await asyncio.sleep(0.1)

