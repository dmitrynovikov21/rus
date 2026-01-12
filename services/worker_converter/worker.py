"""
Conversion Worker - processes files from queues.
"""

import asyncio
import os
import shutil
import tempfile
from pathlib import Path
from uuid import UUID

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.types import FSInputFile

from common import (
    get_logger,
    get_settings,
    SimpleBroker,
)
from common.schemas import ConversionTask
from .handlers import ImageHandler, DocumentHandler, MediaHandler

logger = get_logger(__name__)


class ConversionWorker:
    """Worker for processing conversion tasks."""

    def __init__(self) -> None:
        self.settings = get_settings()
        
        # Bot for sending results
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
        
        # Queues to listen
        self.queues = ["images_queue", "docs_queue", "media_queue"]

    async def process_task(self, task: ConversionTask) -> None:
        """Process a single conversion task."""
        task_id = str(task.task_id)
        temp_dir = tempfile.mkdtemp(prefix=f"conv_{task_id[:8]}_")
        
        logger.info(
            "task_started",
            task_id=task_id,
            format=task.target_format,
            file_id=task.file_id[:20],
        )
        
        try:
            # Download file from Telegram
            await self._update_status(task, "⏳ Скачиваю файл...")
            
            input_path = await self._download_file(task.file_id, temp_dir, task.original_name)
            
            # Process conversion
            await self._update_status(task, "⚙️ Конвертирую...")
            
            output_path = await self._convert(input_path, task.target_format, temp_dir)
            
            # Send result
            await self._update_status(task, "📤 Отправляю результат...")
            
            await self._send_result(task, output_path)
            
            logger.info("task_completed", task_id=task_id)
            
        except asyncio.TimeoutError:
            logger.error("task_timeout", task_id=task_id)
            await self._send_error(task, "⏱ Превышено время ожидания")
            
        except Exception as e:
            logger.error("task_failed", task_id=task_id, error=str(e))
            await self._send_error(task, f"❌ Ошибка: {str(e)[:100]}")
            
        finally:
            # Cleanup temp directory
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
                logger.debug("temp_dir_cleaned", path=temp_dir)

    async def _download_file(
        self,
        file_id: str,
        temp_dir: str,
        original_name: str,
    ) -> str:
        """Download file from Telegram."""
        # Get file info
        file = await self.bot.get_file(file_id)
        
        if not file.file_path:
            raise ValueError("Failed to get file path")
        
        # Preserve original extension
        ext = Path(original_name).suffix or Path(file.file_path).suffix or ""
        output_path = os.path.join(temp_dir, f"input{ext}")
        
        # Download
        await self.bot.download_file(file.file_path, output_path)
        
        logger.info("file_downloaded", path=output_path, size=os.path.getsize(output_path))
        
        return output_path

    async def _convert(
        self,
        input_path: str,
        target_format: str,
        output_dir: str,
    ) -> str:
        """Route to appropriate converter."""
        
        # Image conversions
        if target_format in ImageHandler.SUPPORTED_FORMATS:
            return await ImageHandler.convert(input_path, target_format, output_dir)
        
        # Document to PDF
        if target_format == "to_pdf":
            # Check if it's a document or image
            ext = Path(input_path).suffix.lower()
            if ext in [".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".rtf"]:
                return await DocumentHandler.convert_to_pdf(input_path, output_dir)
            else:
                # Assume image
                return await ImageHandler.convert(input_path, target_format, output_dir)
        
        # Audio conversions
        if target_format in ["to_mp3", "to_wav", "to_ogg"]:
            return await MediaHandler.convert_audio(input_path, target_format, output_dir)
        
        # Video operations
        if target_format == "extract_audio":
            return await MediaHandler.extract_audio(input_path, output_dir)
        
        if target_format == "to_gif":
            return await MediaHandler.convert_to_gif(input_path, output_dir)
        
        if target_format == "to_mp4":
            return await MediaHandler.convert_to_mp4(input_path, output_dir)
        
        raise ValueError(f"Unknown format: {target_format}")

    async def _send_result(self, task: ConversionTask, output_path: str) -> None:
        """Send converted file to user."""
        file_size = os.path.getsize(output_path)
        file_name = Path(output_path).name
        
        # Get footer ad
        footer_ad = await self._get_footer_ad()
        caption = f"✅ <b>Готово!</b>\n\n📄 {file_name}\n📊 Размер: {file_size / 1024:.1f} KB"
        
        if footer_ad:
            caption += f"\n\n{footer_ad}"
        
        # Determine send method based on file type
        ext = Path(output_path).suffix.lower()
        
        document = FSInputFile(output_path)
        
        if ext in [".jpg", ".jpeg", ".png", ".webp"]:
            await self.bot.send_photo(
                chat_id=task.chat_id,
                photo=document,
                caption=caption,
            )
        elif ext == ".gif":
            await self.bot.send_animation(
                chat_id=task.chat_id,
                animation=document,
                caption=caption,
            )
        elif ext in [".mp3", ".wav", ".ogg"]:
            await self.bot.send_audio(
                chat_id=task.chat_id,
                audio=document,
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
        
        # Delete status message
        try:
            await self.bot.delete_message(task.chat_id, task.message_id)
        except Exception:
            pass

    async def _update_status(self, task: ConversionTask, text: str) -> None:
        """Update status message."""
        try:
            await self.bot.edit_message_text(
                chat_id=task.chat_id,
                message_id=task.message_id,
                text=text,
            )
        except Exception:
            pass

    async def _send_error(self, task: ConversionTask, error_text: str) -> None:
        """Send error message."""
        try:
            await self.bot.edit_message_text(
                chat_id=task.chat_id,
                message_id=task.message_id,
                text=f"❌ <b>Ошибка конвертации</b>\n\n{error_text}",
            )
        except Exception:
            pass

    async def _get_footer_ad(self) -> str:
        """Get footer ad from Backend Core."""
        try:
            import aiohttp
            backend_url = self.settings.backend_core_url
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.get(f"{backend_url}/internal/ads/footer", params={"bot_type": "converter"}) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("is_active") and data.get("text"):
                            return data["text"]
        except Exception as e:
            logger.warning("footer_ad_failed", error=str(e))
        
        return ""

    async def run(self) -> None:
        """Main worker loop."""
        logger.info("converter_worker_starting", queues=self.queues)
        
        async with SimpleBroker(str(self.settings.redis_url)) as broker:
            while True:
                for queue_name in self.queues:
                    try:
                        # Try to dequeue a task
                        task_data = await broker.dequeue(queue_name, timeout=1)
                        
                        if task_data:
                            task = ConversionTask.model_validate_json(task_data)
                            await self.process_task(task)
                            
                    except Exception as e:
                        logger.error("worker_error", queue=queue_name, error=str(e))
                        await asyncio.sleep(1)
                
                # Small delay between queue checks
                await asyncio.sleep(0.1)

