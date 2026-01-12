"""
Main entry point for the Downloader Bot Service.
Handles webhook setup and bot initialization.
"""

import asyncio
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage
from redis.asyncio import Redis

from common.database import init_database, close_database
from common.logger import get_logger
from common.settings import get_settings
from services.bot_downloader.handlers import router
from services.bot_downloader.middlewares import UserRegistrationMiddleware

logger = get_logger(__name__)
settings = get_settings()


async def main() -> None:
    """
    Main function to start the bot.
    Initializes database, sets up bot and dispatcher, starts polling.
    """
    logger.info("Starting Downloader Bot", bot_token=settings.bot_token[:10] + "...")
    
    # Initialize database
    await init_database()
    logger.info("Database initialized")
    
    # Initialize Redis storage for FSM
    redis = Redis.from_url(str(settings.redis_url))
    storage = RedisStorage(redis=redis)
    
    # Initialize bot with Local API URL
    bot = Bot(
        token=settings.bot_token,
        parse_mode=ParseMode.HTML,
    )
    
    # Override API server URL to use Local Bot API
    if "api.telegram.org" not in settings.telegram_api_url:
        bot.session.api.base = settings.telegram_api_url
    
    # Initialize dispatcher
    dp = Dispatcher(storage=storage)
    
    # Register middleware
    dp.message.middleware(UserRegistrationMiddleware())
    
    # Register routers
    dp.include_router(router)
    
    try:
        logger.info("Bot started. Polling for updates...")
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        logger.info("Shutting down bot...")
        await bot.session.close()
        await redis.close()
        await close_database()
        logger.info("Bot stopped")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")

