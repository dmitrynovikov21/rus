"""
Task worker for processing download tasks.
Listens to Redis queue and processes video downloads.
"""

import asyncio
from pathlib import Path
from uuid import UUID

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.types import FSInputFile
from yt_dlp.utils import DownloadError

from common import (
    Task,
    TaskStatus,
    get_async_session,
    get_logger,
    get_settings,
)
from .downloader import MediaDownloader, MediaType, FileSizeError, NoMediaError

logger = get_logger(__name__)

# Footer Ads cache
_footer_ad_cache: str | None = None
_footer_ad_cache_time: float = 0
FOOTER_AD_CACHE_TTL = 300  # 5 minutes


class DownloadWorker:
    """
    Worker for processing download tasks.
    Handles the complete lifecycle of a download task.
    """

    def __init__(self) -> None:
        """Initialize worker."""
        self.settings = get_settings()

        # Initializing session with longer timeout and custom API if configured
        from aiogram.client.session.aiohttp import AiohttpSession
        
        if self.settings.telegram_api_url != "https://api.telegram.org":
            from aiogram.client.telegram import TelegramAPIServer
            
            api_server = TelegramAPIServer.from_base(self.settings.telegram_api_url)
            session = AiohttpSession(api=api_server, timeout=600)
            logger.info("worker_using_local_bot_api", base_url=self.settings.telegram_api_url)
        else:
            session = AiohttpSession(timeout=600)
        
        # Initialize bot
        self.bot = Bot(
            token=self.settings.bot_token,
            parse_mode=ParseMode.HTML,
            session=session,
        )

    async def process_download(
        self,
        task_id: str,
        url: str,
        chat_id: int,
        message_id: int,
        user_id: int,
        # Explicit batch parameters instead of **kwargs
        batch_mode: bool = False,
        batch_total: int | None = None,
        batch_index: int | None = None,
    ) -> None:
        """
        Process download task.
        
        Args:
            task_id: Task UUID
            url: Video URL to download
            chat_id: Telegram chat ID
            message_id: Status message ID for editing
            user_id: Database user ID
            batch_mode: Whether this is part of a batch download
            batch_total: Total files in batch
            batch_index: Current file index in batch
        """
        task_uuid = UUID(task_id)
        temp_dir = Path(self.settings.temp_dir) / str(task_uuid)
        downloader = MediaDownloader(str(temp_dir))

        logger.info(
            "task_processing_started",
            task_id=task_id,
            url=url,
            chat_id=chat_id,
            batch_mode=batch_mode,
        )

        try:
            # Update status to processing
            await self._update_task_status(task_uuid, TaskStatus.PROCESSING)
            
            # Update status message (skip in batch mode)
            if not batch_mode:
                await self._update_status_message(
                    chat_id,
                    message_id,
                    "🚀 <b>Скачиваю видео...</b>\n\n"
                    f"ID задачи: <code>{task_id}</code>",
                )

            # Download media (video/audio/image)
            try:
                result = await downloader.download(url)
                file_path = result.file_path
                file_size = result.file_size
                media_type = result.media_type
            except NoMediaError as e:
                await self._handle_no_media_error(
                    task_uuid, chat_id, message_id, e,
                    batch_mode=batch_mode, batch_total=batch_total
                )
                return
            except DownloadError as e:
                await self._handle_download_error(
                    task_uuid, chat_id, message_id, e,
                    batch_mode=batch_mode, batch_total=batch_total
                )
                return
            except FileSizeError as e:
                await self._handle_file_size_error(
                    task_uuid, chat_id, message_id, e,
                    batch_mode=batch_mode, batch_total=batch_total
                )
                return

            # Update status to uploading
            await self._update_task_status(task_uuid, TaskStatus.UPLOADING)
            
            # Determine status text based on media type
            status_texts = {
                MediaType.VIDEO: "видео",
                MediaType.AUDIO: "аудио",
                MediaType.IMAGE: "изображение",
            }
            status_text = status_texts.get(media_type, "файл")
            
            if not batch_mode:
                await self._update_status_message(
                    chat_id,
                    message_id,
                    f"📤 <b>Отправляю {status_text}...</b>\n\n"
                    f"Размер: {file_size / (1024**2):.1f} MB",
                )
            else:
                await self._update_batch_progress(
                    chat_id, message_id,
                    batch_total=batch_total
                )

            # Upload to Telegram based on media type
            try:
                if media_type == MediaType.AUDIO:
                    await self._upload_audio(chat_id, file_path, file_size)
                elif media_type == MediaType.IMAGE:
                    await self._upload_photo(chat_id, file_path, file_size)
                else:
                    await self._upload_video(chat_id, file_path, file_size)
            except Exception as e:
                logger.error("upload_failed", task_id=task_id, error=str(e))
                await self._mark_task_failed(
                    task_uuid,
                    f"Failed to upload {status_text} to Telegram",
                )
                if not batch_mode:
                    await self._update_status_message(
                        chat_id,
                        message_id,
                        f"❌ <b>Ошибка при отправке {status_text}</b>\n\n"
                        "Попробуйте позже.",
                    )
                return

            # Mark task as completed
            await self._mark_task_completed(task_uuid, file_size)

            # Delete status message (only in single mode)
            if not batch_mode:
                try:
                    await self.bot.delete_message(chat_id, message_id)
                except Exception as e:
                    logger.warning("status_message_delete_failed", error=str(e))

            logger.info(
                "task_completed",
                task_id=task_id,
                file_size_mb=file_size / (1024**2),
            )

        except Exception as e:
            logger.error(
                "task_processing_failed",
                task_id=task_id,
                error=str(e),
                exc_info=True,
            )
            await self._mark_task_failed(task_uuid, f"Unexpected error: {str(e)}")
            await self._update_status_message(
                chat_id,
                message_id,
                "❌ <b>Внутренняя ошибка сервера</b>\n\n"
                "Попробуйте позже.",
            )

        finally:
            # CRITICAL: Clean up temp files to prevent disk overflow
            self._cleanup_temp_dir(temp_dir)

    async def _get_footer_ad(self) -> str:
        """Get footer ad text from Backend Core (cached)."""
        global _footer_ad_cache, _footer_ad_cache_time
        import time
        
        now = time.time()
        
        # Return cached if still valid
        if _footer_ad_cache is not None and (now - _footer_ad_cache_time) < FOOTER_AD_CACHE_TTL:
            return _footer_ad_cache
        
        # Fetch from Backend Core
        try:
            import aiohttp
            backend_url = self.settings.backend_core_url
            
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                async with session.get(f"{backend_url}/internal/ads/footer", params={"bot_type": "downloader"}) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if data.get("is_active") and data.get("text"):
                            _footer_ad_cache = data["text"]
                            _footer_ad_cache_time = now
                            return _footer_ad_cache
        except Exception as e:
            logger.warning("footer_ad_fetch_failed", error=str(e))
        
        # Default empty
        _footer_ad_cache = ""
        _footer_ad_cache_time = now
        return ""

    def _build_caption(self, file_size: int, footer_ad: str) -> str:
        """Build caption with file size and optional footer ad."""
        caption = f"✅ <b>Готово!</b>\n\nРазмер: {file_size / (1024**2):.1f} MB"
        
        if footer_ad:
            caption += f"\n\n{footer_ad}"
        
        return caption

    async def _upload_video(
        self,
        chat_id: int,
        file_path: str,
        file_size: int,
    ) -> None:
        """Upload video to Telegram with footer ad."""
        logger.info("upload_started", chat_id=chat_id, file_path=file_path)

        # Get footer ad
        footer_ad = await self._get_footer_ad()
        caption = self._build_caption(file_size, footer_ad)

        # Get video dimensions using ffprobe
        width, height = await self._get_video_dimensions(file_path)
        
        # Use FSInputFile for direct file access (zero-copy with local API)
        video = FSInputFile(file_path)

        await self.bot.send_video(
            chat_id=chat_id,
            video=video,
            width=width,
            height=height,
            supports_streaming=True,
            caption=caption,
            request_timeout=300,
        )

        logger.info("upload_completed", chat_id=chat_id)

    async def _get_video_dimensions(self, file_path: str) -> tuple[int, int]:
        """Get video width and height using ffprobe."""
        import asyncio
        import json
        
        cmd = [
            "ffprobe",
            "-v", "quiet",
            "-print_format", "json",
            "-show_streams",
            "-select_streams", "v:0",
            file_path
        ]
        
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            stdout, _ = await process.communicate()
            
            data = json.loads(stdout.decode())
            stream = data.get("streams", [{}])[0]
            width = stream.get("width", 1920)
            height = stream.get("height", 1080)
            
            logger.info("video_dimensions", width=width, height=height)
            return width, height
            
        except Exception as e:
            logger.warning("ffprobe_failed", error=str(e))
            return 1920, 1080  # Default fallback



    async def _upload_audio(
        self,
        chat_id: int,
        file_path: str,
        file_size: int,
    ) -> None:
        """Upload audio to Telegram with footer ad."""
        logger.info("upload_audio_started", chat_id=chat_id, file_path=file_path)

        footer_ad = await self._get_footer_ad()
        caption = self._build_caption(file_size, footer_ad)

        audio = FSInputFile(file_path)

        await self.bot.send_audio(
            chat_id=chat_id,
            audio=audio,
            caption=caption,
            request_timeout=300,
        )

        logger.info("upload_audio_completed", chat_id=chat_id)

    async def _upload_photo(
        self,
        chat_id: int,
        file_path: str,
        file_size: int,
    ) -> None:
        """Upload photo to Telegram with footer ad."""
        logger.info("upload_photo_started", chat_id=chat_id, file_path=file_path)

        footer_ad = await self._get_footer_ad()
        caption = self._build_caption(file_size, footer_ad)

        photo = FSInputFile(file_path)

        await self.bot.send_photo(
            chat_id=chat_id,
            photo=photo,
            caption=caption,
            request_timeout=60,
        )

        logger.info("upload_photo_completed", chat_id=chat_id)

    async def _update_status_message(
        self,
        chat_id: int,
        message_id: int,
        text: str,
    ) -> None:
        """
        Update status message.
        
        Args:
            chat_id: Telegram chat ID
            message_id: Message ID to edit
            text: New message text
        """
        try:
            await self.bot.edit_message_text(
                text=text,
                chat_id=chat_id,
                message_id=message_id,
            )
        except Exception as e:
            logger.warning(
                "status_message_update_failed",
                chat_id=chat_id,
                message_id=message_id,
                error=str(e),
            )

    async def _update_task_status(
        self,
        task_id: UUID,
        status: TaskStatus,
    ) -> None:
        """
        Update task status in database.
        
        Args:
            task_id: Task UUID
            status: New status
        """
        async with get_async_session() as session:
            task = await session.get(Task, task_id)
            if task:
                task.status = status
                await session.commit()

    async def _mark_task_completed(
        self,
        task_id: UUID,
        file_size: int,
    ) -> None:
        """
        Mark task as completed in database.
        
        Args:
            task_id: Task UUID
            file_size: File size in bytes
        """
        async with get_async_session() as session:
            task = await session.get(Task, task_id)
            if task:
                task.mark_completed(file_size)
                await session.commit()

    def _cleanup_temp_dir(self, temp_dir: Path) -> None:
        """
        Remove temporary directory and all its contents.
        
        Args:
            temp_dir: Path to temp directory to remove
        """
        import shutil
        try:
            if temp_dir.exists():
                shutil.rmtree(temp_dir)
                logger.debug("temp_dir_cleaned", path=str(temp_dir))
        except Exception as e:
            logger.warning("temp_cleanup_failed", path=str(temp_dir), error=str(e))

    async def _update_batch_progress(
        self,
        chat_id: int,
        message_id: int,
        batch_total: int | None = None,
    ) -> None:
        """
        Update shared batch status message using Redis counter.
        Uses SETNX + INCR pattern to avoid race conditions.
        
        Args:
            chat_id: Telegram chat ID
            message_id: Status message ID
            batch_total: Total number of files in batch
        """
        if not batch_total:
            return
        
        redis_key = f"batch_progress:{chat_id}:{message_id}"
        
        try:
            from redis.asyncio import Redis
            redis = Redis.from_url(str(self.settings.redis_url))
            
            # Atomic increment (creates key with value 1 if doesn't exist)
            current_progress = await redis.incr(redis_key)
            
            # Set TTL only on first increment to prevent garbage
            if current_progress == 1:
                await redis.expire(redis_key, 3600)
            
            if current_progress <= batch_total:
                msg_text = (
                    f"📦 <b>Массовая загрузка ({batch_total} шт.)</b>\n\n"
                    f"⏳ Обработка: {current_progress}/{batch_total}\n"
                    f"🚀 Ожидайте файлы..."
                )
                
                if current_progress == batch_total:
                    msg_text = (
                        f"✅ <b>Загрузка завершена!</b>\n\n"
                        f"🎉 Обработано: {batch_total}/{batch_total}"
                    )
                    await redis.delete(redis_key)
                
                await self._update_status_message(chat_id, message_id, msg_text)
            
            await redis.aclose()
            
        except Exception as e:
            logger.warning("batch_progress_update_failed", error=str(e))

    async def _mark_task_failed(
        self,
        task_id: UUID,
        error_message: str,
    ) -> None:
        """
        Mark task as failed in database.
        
        Args:
            task_id: Task UUID
            error_message: Error description
        """
        async with get_async_session() as session:
            task = await session.get(Task, task_id)
            if task:
                task.mark_failed(error_message)
                await session.commit()

    async def _handle_download_error(
        self,
        task_id: UUID,
        chat_id: int,
        message_id: int,
        error: DownloadError,
        batch_mode: bool = False,
        batch_total: int | None = None,
    ) -> None:
        """
        Handle download errors with user-friendly messages.
        
        Args:
            task_id: Task UUID
            chat_id: Telegram chat ID
            message_id: Status message ID
            error: Download error
            batch_mode: Whether this is batch mode
            batch_total: Total files in batch
        """
        error_msg = str(error)

        # Map errors to user-friendly messages
        if "unavailable" in error_msg.lower() or "private" in error_msg.lower():
            user_message = (
                "❌ <b>Видео недоступно</b>\n\n"
                "Видео удалено или закрыто настройками приватности."
            )
        elif "age" in error_msg.lower() or "authentication" in error_msg.lower():
            user_message = (
                "❌ <b>Требуется авторизация</b>\n\n"
                "Это видео имеет возрастные ограничения."
            )
        elif "rate limit" in error_msg.lower():
            user_message = (
                "❌ <b>Сервис перегружен</b>\n\n"
                "Повторите попытку через 5 минут."
            )
        else:
            user_message = (
                "❌ <b>Не удалось скачать видео</b>\n\n"
                "Проверьте ссылку и попробуйте снова."
            )

        await self._mark_task_failed(task_id, error_msg)
        
        if batch_mode:
            # In batch mode, just update progress counter
            await self._update_batch_progress(chat_id, message_id, batch_total)
        else:
            await self._update_status_message(chat_id, message_id, user_message)

    async def _handle_file_size_error(
        self,
        task_id: UUID,
        chat_id: int,
        message_id: int,
        error: FileSizeError,
        batch_mode: bool = False,
        batch_total: int | None = None,
    ) -> None:
        """Handle file size errors."""
        user_message = (
            "❌ <b>Файл слишком большой</b>\n\n"
            "Размер видео превышает 2 GB.\n"
            "Telegram не поддерживает такие большие файлы."
        )

        await self._mark_task_failed(task_id, str(error))
        
        if batch_mode:
            await self._update_batch_progress(chat_id, message_id, batch_total)
        else:
            await self._update_status_message(chat_id, message_id, user_message)

    async def _handle_no_media_error(
        self,
        task_id: UUID,
        chat_id: int,
        message_id: int,
        error: NoMediaError,
        batch_mode: bool = False,
        batch_total: int | None = None,
    ) -> None:
        """Handle no media found errors."""
        user_message = (
            "📭 <b>Медиа не найдено</b>\n\n"
            f"{str(error)}\n\n"
            "На этой странице нет видео, аудио или изображений для скачивания."
        )

        await self._mark_task_failed(task_id, str(error))
        
        if batch_mode:
            await self._update_batch_progress(chat_id, message_id, batch_total)
        else:
            await self._update_status_message(chat_id, message_id, user_message)

    async def close(self) -> None:
        """Close bot session."""
        await self.bot.session.close()

