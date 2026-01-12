
import os
import asyncio
import logging
from aiogram import Bot

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def debug_bot():
    # Load token manually to ensure we see what's happening
    try:
        with open('.env') as f:
            for line in f:
                if line.startswith('BOT_TOKEN='):
                    token = line.strip().split('=', 1)[1]
                    break
    except Exception as e:
        logger.error(f"Failed to read .env: {e}")
        return

    logger.info(f"Testing Token: {token[:10]}...")
    
    bot = Bot(token=token)
    
    try:
        # 1. Check User (getMe)
        me = await bot.get_me()
        logger.info(f"✅ Auth Success! Bot: @{me.username} (ID: {me.id})")
        
        # 2. Check Webhook Status
        webhook_info = await bot.get_webhook_info()
        logger.info(f"Webhook Info: url='{webhook_info.url}', pending_updates={webhook_info.pending_update_count}")
        
        if webhook_info.url:
            logger.warning("⚠️ Webhook is set! This blocking Polling.")
            logger.info("Attempting to delete webhook...")
            await bot.delete_webhook(drop_pending_updates=False)
            logger.info("✅ Webhook deleted.")
        else:
            logger.info("✅ No webhook set (Polling should work).")

        # 3. Test Polling manually
        logger.info("Trying to fetch updates (test polling)...")
        updates = await bot.get_updates(limit=1, timeout=5)
        logger.info(f"✅ Connectivity OK. Fetched {len(updates)} updates.")

    except Exception as e:
        logger.error(f"❌ Connection Failed: {e}")
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(debug_bot())
