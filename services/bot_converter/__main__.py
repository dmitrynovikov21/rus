"""
Entry point for Converter Bot.
"""

import asyncio
import sys
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.types import BotCommand

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from common import (
    get_settings,
    setup_logger,
    get_logger,
    init_database,
    close_database,
    SimpleBroker,
)
from services.bot_converter.handlers import router
from services.bot_downloader.middlewares import UserRegistrationMiddleware

settings = get_settings()
setup_logger(log_level=settings.log_level, json_format=not settings.debug)
logger = get_logger(__name__)


async def set_bot_commands(bot: Bot) -> None:
    """Set bot commands for menu."""
    commands = [
        BotCommand(command="start", description="Начать работу"),
        BotCommand(command="help", description="Помощь"),
    ]
    await bot.set_my_commands(commands)


async def on_startup(bot: Bot) -> None:
    """Startup actions."""
    logger.info("converter_bot_starting")
    
    try:
        await init_database()
        logger.info("database_initialized")
    except Exception as e:
        logger.error("database_init_failed", error=str(e))
        raise
    
    await set_bot_commands(bot)


async def on_shutdown(bot: Bot) -> None:
    """Shutdown actions."""
    logger.info("converter_bot_stopping")
    
    try:
        await close_database()
    except Exception as e:
        logger.warning("database_close_failed", error=str(e))


async def main() -> None:
    """Main function."""
    logger.info("converter_bot_main")
    
    # Create bot with custom API if configured
    from aiogram.client.session.aiohttp import AiohttpSession
    
    bot_session = None
    if "api.telegram.org" not in settings.telegram_api_url:
        from aiogram.client.telegram import TelegramAPIServer
        api_server = TelegramAPIServer.from_base(settings.telegram_api_url)
        bot_session = AiohttpSession(api=api_server)
    
    bot = Bot(
        token=settings.bot_token,
        parse_mode=ParseMode.HTML,
        session=bot_session,
    )
    
    dp = Dispatcher()
    
    # Middleware
    dp.message.middleware(UserRegistrationMiddleware())
    
    # Handlers
    dp.include_router(router)
    
    # Lifecycle
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)
    
    # Run
    async with SimpleBroker(str(settings.redis_url)):
        logger.info("starting_polling_mode")
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("bot_stopped")

