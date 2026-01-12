"""
Worker Service for Telegram Scraper.
Consumes tasks from Redis, runs ChannelScraper, and sends results back to user.
"""

import asyncio
# Force standard event loop policy to avoid Pyrogram conflict with uvloop
asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())

import json
import signal
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from aiogram import Bot
from aiogram.types import FSInputFile, InputMediaPhoto, InputMediaVideo
from aiogram.enums import ParseMode

from common import get_settings, get_logger, SimpleBroker
from common.database import init_database, close_database
from common.schemas import TgScraperTask, ChannelValidationTask, ChannelValidationResult
from services.worker_tg_scraper.validator import validate_channel_access
from services.worker_tg_scraper.dumper import ChannelDumper
from services.worker_tg_scraper.generator import ArchiveGenerator
from common.schemas import ChannelArchiveTask
from services.worker_tg_scraper.client import SessionManager
from services.worker_tg_scraper.scraper import ChannelScraper

logger = get_logger(__name__)


async def update_task_status(
    task_id, 
    status: str,
    error_message: str = None
):
    """Update task status in database (simplified version)."""
    # TODO: Implement proper database update
    logger.info("task_status_updated", task_id=str(task_id), status=status)


class ScraperWorkerService:
    def __init__(self):
        self.settings = get_settings()
        self.broker = SimpleBroker(str(self.settings.redis_url))
        self._redis = None  # Shared Redis connection for queue listening
        
        # Create bot with API base URL if configured
        bot_session = None
        if "api.telegram.org" not in self.settings.telegram_api_url:
            from aiogram.client.session.aiohttp import AiohttpSession
            from aiogram.client.telegram import TelegramAPIServer
            
            api_server = TelegramAPIServer.from_base(self.settings.telegram_api_url)
            bot_session = AiohttpSession(api=api_server)
        
        self.bot = Bot(
            token=self.settings.bot_token,
            parse_mode=ParseMode.HTML,
            session=bot_session
        )
            
        self.is_running = True


    async def start(self):
        """Start the worker."""
        logger.info("scraper_worker_starting")

        await init_database()
        
        # Initialize shared Redis connection
        import redis.asyncio as aioredis
        self._redis = aioredis.from_url(str(self.settings.redis_url))
        
        try:
            await SessionManager.get_instance()  # Warmup SessionManager
        except Exception as e:
            logger.error("session_manager_init_failed", error=str(e))
            # Continue without sessions, tasks will fail but worker stays up
        
        # Setup signal handlers
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, lambda: asyncio.create_task(self.shutdown()))

        # Start consuming queues concurrently
        try:
            await asyncio.gather(
                self._consume_validation_queue(),
                self._consume_scraper_queue(),
                self._consume_archive_queue()
            )
        except Exception as e:
            logger.critical("scraper_worker_crashed", error=str(e))
        finally:
            await self.shutdown()

    async def _consume_archive_queue(self):
        """Consume archive tasks."""
        async for raw_data in self._listen_queue("tg_archive_queue"):
            if not self.is_running:
                break
            await self.process_archive_task(raw_data)

    async def process_archive_task(self, raw_data: bytes):
        """Process channel archive task."""
        try:
            data = json.loads(raw_data)
            task = ChannelArchiveTask(**data)
            
            logger.info("archive_task_received", task_id=str(task.task_id), channel=task.target_channel)
            await update_task_status(task.task_id, "processing")
            
            # Update status message
            await self.bot.edit_message_text(
                chat_id=task.chat_id,
                message_id=task.message_id,
                text=f"📦 <b>Архивирую канал @{task.target_channel}</b>\n\nСобираю текстовые посты...",
                parse_mode="HTML"
            )
            
            # 1. Dump Channel (text-only by default)
            dumper = ChannelDumper(str(task.task_id))
            messages = await dumper.dump_channel(
                target_channel=task.target_channel,
                limit=task.limit,
                text_only=task.text_only
            )
            
            # 2. Generate Archive
            generator = ArchiveGenerator(str(task.task_id), dumper.base_dir)
            zip_path = generator.generate(task.target_channel, messages)
            
            # 3. Send Archive ZIP to user
            from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
            
            await self.bot.send_document(
                chat_id=task.chat_id,
                document=FSInputFile(zip_path),
                caption=f"📦 <b>Архив канала @{task.target_channel}</b>\n\nСообщений: {len(messages)}",
                parse_mode="HTML",
                reply_to_message_id=task.message_id,
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")]
                ])
            )
            
            # Cleanup
            dumper.cleanup()
            await update_task_status(task.task_id, "completed")
            
        except Exception as e:
            logger.error("archive_task_failed", error=str(e))
            if 'task' in locals():
                try:
                    await self.bot.send_message(
                        chat_id=task.chat_id,
                        text=f"❌ <b>Ошибка архивации</b>\n\n{str(e)}",
                        reply_to_message_id=task.message_id
                    )
                except:
                    pass

    async def _listen_queue(self, queue_name: str):
        """Listen to Redis queue using shared connection."""
        while self.is_running:
            try:
                result = await self._redis.blpop(queue_name, timeout=1)
                if result:
                    _, payload = result
                    yield payload
            except Exception as e:
                logger.error("queue_listen_error", error=str(e))
                await asyncio.sleep(1)

    async def _consume_validation_queue(self):
        """Consume validation tasks."""
        async for raw_data in self._listen_queue("tg_validation_queue"):
            if not self.is_running:
                break
            await self.process_validation_task(raw_data)

    async def _consume_scraper_queue(self):
        """Consume scraper tasks."""
        async for raw_data in self._listen_queue("tg_scraper_tasks"):
            if not self.is_running:
                break
            await self.process_scraper_task(raw_data)

    async def shutdown(self):
        """Graceful shutdown."""
        logger.info("scraper_worker_shutting_down")
        self.is_running = False
        
        # Close shared Redis connection
        if self._redis:
            await self._redis.aclose()
        
        await SessionManager.stop()
        await close_database()
        await self.bot.session.close()
        logger.info("scraper_worker_stopped")
        sys.exit(0)

    async def process_validation_task(self, raw_data: bytes):
        """Process channel validation task."""
        try:
            data = json.loads(raw_data)
            task = ChannelValidationTask(**data)
            
            logger.info("validation_task_received", channel=task.target_channel)
            
            # Run validation
            logger.info("validation_getting_client")
            manager = await SessionManager.get_instance()
            client = await manager.get_client()
            logger.info("validation_running_check", channel=task.target_channel)
            result = await validate_channel_access(client, task.target_channel)
            logger.info("validation_check_complete", accessible=result["accessible"])
            
            # Send result back to user
            if result["accessible"]:
                # Show archive period selection directly (as per updated flow)
                # Actually, handler sends to validation, then we show filter keyboard
                # Let's import keyboard builder
                from services.bot_downloader.keyboards import build_channel_filter_keyboard
                
                await self.bot.edit_message_text(
                    chat_id=task.chat_id,
                    message_id=task.message_id,
                    text=(
                        f"✅ <b>{result['channel_info']['title']}</b>\n"
                        f"👥 Подписчиков: {result['channel_info']['members_count']:,}\n\n"
                        f"Выберите параметры скачивания:"
                    ),
                    reply_markup=build_channel_filter_keyboard(),
                    parse_mode="HTML"
                )
                
            else:
                # Show error message
                error_messages = {
                    "not_found": "❌ <b>Канал не найден</b>\n\nПроверьте правильность ссылки.",
                    "private": "🔒 <b>Канал приватный</b>\n\nБот может скачивать только из публичных каналов.",
                    "empty": "📭 <b>Канал пустой</b>\n\nВ этом канале нет ни одного поста.",
                    "banned": "⛔️ <b>Канал заблокирован</b>\n\nЭтот канал заблокирован администрацией Telegram.",
                    "flood_wait": f"⏱ <b>Слишком много запросов</b>\n\n{result['error_message']}",
                    "invalid_format": "⚠️ <b>Неверный формат</b>\n\nОтправьте ссылку на канал (t.me/username)",
                }
                
                error_text = error_messages.get(
                    result["error_code"],
                    f"❌ <b>Ошибка</b>\n\n{result['error_message']}"
                )
                
                await self.bot.edit_message_text(
                    chat_id=task.chat_id,
                    message_id=task.message_id,
                    text=error_text
                )
                
        except Exception as e:
            logger.error("validation_task_failed", error=str(e))

    async def process_scraper_task(self, raw_data: bytes):
        """Process scraping task."""
        task_id = None
        scraper = None
        
        try:
            data = json.loads(raw_data)
            task = TgScraperTask(**data)
            task_id = task.task_id
            
            logger.info(
                "scraper_task_received",
                task_id=str(task_id),
                channel=task.target_channel,
                filter=task.media_filter
            )
            await update_task_status(task_id, "processing")

            # Get client and scraper
            manager = await SessionManager.get_instance()
            client = await manager.get_client()
            scraper = ChannelScraper(client, str(task_id))
            
            # Scrape messages
            messages = await scraper.scrape(
                target_channel=task.target_channel,
                limit=task.limit_messages,
                offset_id=task.offset_id,
                media_filter=task.media_filter
            )
                
            # Download and send media files
            for msg in messages:
                    try:
                        file_path = await scraper.download_message(msg)
                        
                        # Determine media type for sending
                        if msg.photo:
                            await self.bot.send_photo(
                                chat_id=task.chat_id,
                                photo=FSInputFile(file_path)
                            )
                        elif msg.video or msg.animation:
                            await self.bot.send_video(
                                chat_id=task.chat_id,
                                video=FSInputFile(file_path)
                            )
                        else:
                            await self.bot.send_document(
                                chat_id=task.chat_id,
                                document=FSInputFile(file_path)
                            )
                        
                        await asyncio.sleep(2)  # Rate limiting
                    except Exception as e:
                        logger.warning("send_file_failed", error=str(e))

            await self.bot.send_message(
                chat_id=task.chat_id,
                text=f"✅ <b>Готово!</b>\n\nОтправлено файлов: {len(messages)}",
                reply_to_message_id=task.message_id
            )

            await update_task_status(task_id, "completed")
            logger.info("scraper_task_completed", task_id=str(task_id))

        except Exception as e:
            logger.error("scraper_task_failed", task_id=str(task_id), error=str(e))
            if task_id:
                await update_task_status(task_id, "failed", error_message=str(e))
                try:
                    await self.bot.send_message(
                        chat_id=data.get("chat_id"),
                        text=f"❌ <b>Ошибка</b>\n\n{str(e)}",
                        reply_to_message_id=data.get("message_id")
                    )
                except:
                    pass
        finally:
            if scraper:
                scraper._cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
