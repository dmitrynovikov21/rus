"""
Main entry point for the Telegram Bot service.
Handles user interactions and creates download tasks.
"""

import asyncio
import sys
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from common import (
    get_settings,
    setup_logger,
    get_logger,
    init_database,
    close_database,
)
from common.broker import SimpleBroker
from services.bot_downloader.handlers import router
from services.bot_downloader.middlewares import UserRegistrationMiddleware
from common.database import User

# Initialize settings and logger
settings = get_settings()
setup_logger(log_level=settings.log_level, json_format=not settings.debug)
logger = get_logger(__name__)


async def set_bot_commands(bot: Bot) -> None:
    """
    Set bot commands for menu.
    """
    commands = [
        BotCommand(command="start", description="Начать работу"),
        BotCommand(command="help", description="Помощь"),
        BotCommand(command="archive", description="Архив канала"),
    ]
    await bot.set_my_commands(commands)


async def update_user_activity(handler, event, data: dict):
    """Middleware to update user's last_active timestamp."""
    from datetime import datetime, timezone
    from sqlalchemy import select
    from common.database import get_async_session

    # Get user_id from data (set by UserRegistrationMiddleware)
    user_id = data.get("db_user_id")
    
    if user_id:
        async with get_async_session() as session:
            try:
                # Update via execute to be faster? Or scalar get.
                # Since we don't have the user object in session, fetching it first.
                result = await session.execute(
                    select(User).where(User.id == user_id)
                )
                user = result.scalar_one_or_none()
                
                if user:
                    user.last_active = datetime.now(timezone.utc)
                    await session.commit()
            except Exception as e:
                logger.error("activity_update_failed", error=str(e))
    
    # Call next handler
    return await handler(event, data)


async def on_startup(bot: Bot) -> None:
    """
    Actions to perform on bot startup.
    """
    logger.info("bot_startup", bot_token_suffix=settings.bot_token[-10:])

    # Initialize database
    try:
        await init_database()
        logger.info("database_initialized")
    except Exception as e:
        logger.error("database_init_failed", error=str(e))
        raise

    # Set bot commands
    try:
        await set_bot_commands(bot)
        logger.info("bot_commands_set")
    except Exception as e:
        logger.warning("bot_commands_set_failed", error=str(e))

    # Set webhook if configured
    if settings.webhook_url:
        try:
            await bot.set_webhook(
                url=settings.webhook_url,
                drop_pending_updates=True,
            )
            logger.info("webhook_set", webhook_url=settings.webhook_url)
        except Exception as e:
            logger.error("webhook_set_failed", error=str(e))
            raise


async def on_shutdown(bot: Bot) -> None:
    """
    Actions to perform on bot shutdown.
    """
    logger.info("bot_shutdown")

    # Delete webhook
    if settings.webhook_url:
        try:
            await bot.delete_webhook(drop_pending_updates=True)
            logger.info("webhook_deleted")
        except Exception as e:
            logger.warning("webhook_delete_failed", error=str(e))

    # Close database connections
    try:
        await close_database()
        logger.info("database_closed")
    except Exception as e:
        logger.warning("database_close_failed", error=str(e))


async def main() -> None:
    """Main function to run the bot."""
    use_webhook = bool(settings.webhook_url)
    logger.info(
        "bot_starting",
        webhook_mode=use_webhook,
        telegram_api_url=settings.telegram_api_url,
    )

    # Create bot with custom API session if using local Bot API
    bot_session = None
    if "api.telegram.org" not in settings.telegram_api_url:
        from aiogram.client.session.aiohttp import AiohttpSession
        from aiogram.client.telegram import TelegramAPIServer
        
        api_server = TelegramAPIServer.from_base(settings.telegram_api_url)
        bot_session = AiohttpSession(api=api_server)
        logger.info("using_local_bot_api", base_url=settings.telegram_api_url)

    bot = Bot(
        token=settings.bot_token,
        parse_mode=ParseMode.HTML,
        session=bot_session
    )

    # Initialize dispatcher
    dp = Dispatcher()

    # Register middleware
    dp.message.middleware(UserRegistrationMiddleware())
    dp.update.middleware(update_user_activity)

    # Register handlers
    dp.include_router(router)

    # Register startup/shutdown handlers
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    # Start Broker Context and Bot
    async with SimpleBroker(str(settings.redis_url)) as broker:
        # Pass Broker to handlers via workflow_data
        dp.workflow_data.update({"broker": broker})
        
        try:
            if settings.webhook_url:
                # Webhook mode
                logger.info(
                    "starting_webhook_mode",
                    host=settings.webapp_host,
                    port=settings.webapp_port,
                    webhook_path=settings.webhook_path,
                )

                app = web.Application()
                webhook_handler = SimpleRequestHandler(dispatcher=dp, bot=bot)
                webhook_handler.register(app, path=settings.webhook_path)
                setup_application(app, dp, bot=bot)
                
                # Add health endpoints
                from services.bot_downloader.health_aiohttp import setup_health_routes
                setup_health_routes(app)

                web.run_app(app, host=settings.webapp_host, port=settings.webapp_port)
            else:
                # Polling mode with background health server
                logger.info("starting_polling_mode")
                
                # Start health server in background
                from services.bot_downloader.health_aiohttp import setup_health_routes
                health_app = web.Application()
                setup_health_routes(health_app)
                
                runner = web.AppRunner(health_app)
                await runner.setup()
                site = web.TCPSite(runner, "0.0.0.0", 8000)
                await site.start()
                logger.info("health_server_started", port=8000)
                
                try:
                    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
                finally:
                    await runner.cleanup()

        except Exception as e:
            logger.error("bot_crashed", error=str(e), exc_info=True)
            raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("bot_stopped_by_user")
    except Exception as e:
        logger.critical("bot_fatal_error", error=str(e), exc_info=True)
        sys.exit(1)
