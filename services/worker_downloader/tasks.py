"""
Task processing logic for downloading videos.
Uses yt-dlp for downloading and handles file operations.
"""

import asyncio
import os
import shutil
from datetime import datetime
from pathlib import Path
from uuid import UUID

from aiogram import Bot
from aiogram.types import FSInputFile
from sqlalchemy import select, update
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from common.database import DownloadTask, async_session_maker
from common.logger import logger
from common.schemas import DownloadTaskMessage
from common.settings import settings


class FileSizeError(Exception):
    """Raised when file size exceeds Telegram limits."""
    pass


async def update_task_status(
    task_id: UUID,
    status: str,
    error_message: str | None = None,
    file_size_bytes: int | None = None,
    completed: bool = False,
) -> None:
    """
    Update task status in database.
    """
    async with async_session_maker() as session:
        update_values = {
            "status": status,
        }
        
        if error_message:
            update_values["error_message"] = error_message
        
        if file_size_bytes:
            update_values["file_size_bytes"] = file_size_bytes
        
        if completed:
            update_values["completed_at"] = datetime.utcnow()
        
        await session.execute(
            update(DownloadTask)
            .where(DownloadTask.id == task_id)
            .values(**update_values)
        )
        await session.commit()


async def update_status_message(
    bot: Bot,
    chat_id: int,
    message_id: int,
    text: str,
) -> None:
    """
    Update status message in Telegram.
    """
    try:
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=text,
            parse_mode="HTML",
        )
    except Exception as e:
        logger.warning("Failed to update status message", error=str(e))


def get_ydl_options(output_path: str) -> dict:
    """
    Get yt-dlp configuration options.
    """
    return {
        'format': 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl': os.path.join(output_path, '%(id)s.%(ext)s'),
        'noplaylist': True,
        'max_filesize': settings.MAX_FILE_SIZE_MB * 1024 * 1024,
        'quiet': True,
        'no_warnings': True,
        'geo_bypass': True,
        'cookiefile': settings.COOKIE_FILE if os.path.exists(settings.COOKIE_FILE) else None,
        'concurrent_fragment_downloads': 5,
    }


async def download_video(url: str, output_path: str) -> str:
    """
    Download video using yt-dlp.
    Returns path to downloaded file.
    """
    options = get_ydl_options(output_path)
    
    # Run yt-dlp in executor to avoid blocking
    loop = asyncio.get_event_loop()
    
    def _download() -> str:
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            if info is None:
                raise DownloadError("Failed to extract video info")
            
            # Find downloaded file
            video_id = info.get('id', 'video')
            ext = info.get('ext', 'mp4')
            file_path = os.path.join(output_path, f"{video_id}.{ext}")
            
            # Check if file exists (might have different extension)
            if not os.path.exists(file_path):
                for file in os.listdir(output_path):
                    if file.startswith(video_id):
                        file_path = os.path.join(output_path, file)
                        break
            
            return file_path
    
    return await loop.run_in_executor(None, _download)


async def process_download_task(task_data: str) -> None:
    """
    Process a download task from the queue.
    This is the main task handler for TaskIQ.
    """
    # Parse task message
    task_message = DownloadTaskMessage.model_validate_json(task_data)
    task_id = task_message.task_id
    
    logger.info(
        "Processing download task",
        task_id=str(task_id),
        url=task_message.url,
    )
    
    # Create temporary directory for this task
    temp_dir = Path(settings.TEMP_DIR) / str(task_id)
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    # Initialize bot
    bot = Bot(token=settings.BOT_TOKEN)
    
    try:
        # Update status: processing
        await update_task_status(task_id, "processing")
        
        if task_message.status_message_id:
            await update_status_message(
                bot,
                task_message.chat_id,
                task_message.status_message_id,
                "🚀 <b>Скачиваю видео...</b>\n\nЭто может занять некоторое время.",
            )
        
        # Download video
        try:
            file_path = await download_video(task_message.url, str(temp_dir))
            logger.info("Video downloaded", task_id=str(task_id), file_path=file_path)
        
        except DownloadError as e:
            error_msg = str(e)
            
            # Map specific errors to user-friendly messages
            if "Sign in to confirm your age" in error_msg or "sign in" in error_msg.lower():
                user_msg = "❌ Видео недоступно. Возможно, требуется вход в аккаунт или видео ограничено по возрасту."
            elif "Video unavailable" in error_msg or "unavailable" in error_msg.lower():
                user_msg = "❌ Видео недоступно или удалено."
            elif "Private video" in error_msg or "private" in error_msg.lower():
                user_msg = "❌ Видео закрыто настройками приватности."
            elif "429" in error_msg:
                user_msg = "❌ Сервис временно перегружен. Попробуйте через 5 минут."
            else:
                user_msg = "❌ Не удалось скачать видео. Проверьте ссылку и попробуйте снова."
            
            await update_task_status(task_id, "failed", error_message=error_msg)
            
            if task_message.status_message_id:
                await update_status_message(
                    bot,
                    task_message.chat_id,
                    task_message.status_message_id,
                    user_msg,
                )
            
            logger.error("Download failed", task_id=str(task_id), error=error_msg)
            return
        
        # Check file size
        file_size = os.path.getsize(file_path)
        
        if file_size > settings.MAX_FILE_SIZE_MB * 1024 * 1024:
            error_msg = f"File too large: {file_size / (1024**3):.2f} GB"
            await update_task_status(task_id, "failed", error_message=error_msg)
            
            if task_message.status_message_id:
                await update_status_message(
                    bot,
                    task_message.chat_id,
                    task_message.status_message_id,
                    f"❌ Файл слишком большой ({file_size / (1024**3):.2f} GB).\n"
                    "Телеграм поддерживает файлы до 2 GB.",
                )
            
            logger.error("File too large", task_id=str(task_id), size_gb=file_size / (1024**3))
            return
        
        # Update status: uploading
        await update_task_status(task_id, "uploading", file_size_bytes=file_size)
        
        if task_message.status_message_id:
            await update_status_message(
                bot,
                task_message.chat_id,
                task_message.status_message_id,
                "📤 <b>Отправляю видео...</b>",
            )
        
        # Send video to user
        video_file = FSInputFile(file_path)
        await bot.send_video(
            chat_id=task_message.chat_id,
            video=video_file,
            supports_streaming=True,
            caption="✅ Готово! Видео скачано без водяных знаков.",
        )
        
        # Delete status message
        if task_message.status_message_id:
            try:
                await bot.delete_message(
                    chat_id=task_message.chat_id,
                    message_id=task_message.status_message_id,
                )
            except Exception:
                pass
        
        # Update status: completed
        await update_task_status(
            task_id,
            "completed",
            file_size_bytes=file_size,
            completed=True,
        )
        
        logger.info(
            "Task completed successfully",
            task_id=str(task_id),
            file_size_mb=file_size / (1024**2),
        )
    
    except Exception as e:
        error_msg = str(e)
        await update_task_status(task_id, "failed", error_message=error_msg)
        
        if task_message.status_message_id:
            await update_status_message(
                bot,
                task_message.chat_id,
                task_message.status_message_id,
                "❌ Внутренняя ошибка сервера. Попробуйте позже.",
            )
        
        logger.error("Unexpected error", task_id=str(task_id), error=error_msg, exc_info=True)
    
    finally:
        # Cleanup: delete temporary directory
        if temp_dir.exists():
            shutil.rmtree(temp_dir, ignore_errors=True)
            logger.debug("Temporary directory cleaned", task_id=str(task_id))
        
        await bot.session.close()

