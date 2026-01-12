"""
Diagnostic script for Channel Archiver (REAL MODE).
Tests Dumper and Generator components using REAL Telegram connection.
Requires .env with TG_API_ID, TG_API_HASH.
"""

import asyncio
import os
import shutil
from pathlib import Path
from uuid import uuid4
from dotenv import load_dotenv

load_dotenv()

# Mock temporary dir, but use real settings for connection
os.environ["TEMP_DIR"] = "/tmp/test_archive_real"

from services.worker_tg_scraper.dumper import ChannelDumper
from services.worker_tg_scraper.generator import ArchiveGenerator
from services.worker_tg_scraper.client import SessionManager
from common import get_settings

async def test_archiver_real():
    print("🚀 STARTING ARCHIVER DIAGNOSTIC (REAL MODE)...")
    
    settings = get_settings()
    if not settings.tg_api_id or not settings.tg_api_hash:
        print("❌ CRITICAL: Custom settings (TG_API_ID, TG_API_HASH) not found in .env!")
        print("   Please add them to run real tests.")
        return

    # 1. Setup
    task_id = str(uuid4())
    target_channel = "durov" # Known public channel
    print(f"🆔 Task ID: {task_id}")
    print(f"🎯 Target: t.me/{target_channel}")
    
    # 2. Connect
    print("🔌 Connecting to Telegram (UserBot)...")
    try:
        manager = await SessionManager.get_instance()
        client = await manager.get_client()
        me = await client.get_me()
        print(f"✅ Connected as: {me.first_name} (@{me.username})")
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        return

    # 3. Test Dumper
    print("📥 Scraping messages (Limit: 5)...")
    dumper = ChannelDumper(task_id)
    try:
        messages = await dumper.dump_channel(target_channel, limit=5)
        print(f"✅ Scraped {len(messages)} messages")
        if messages:
            print(f"📝 Sample: {messages[0]['text'][:50]}...")
            print(f"📅 Date: {messages[0]['date']}")
    except Exception as e:
        print(f"❌ Scraping failed: {e}")
        return

    # 4. Test Generator
    print("🔨 Generating HTML Archive...")
    try:
        generator = ArchiveGenerator(task_id, dumper.base_dir)
        zip_path = generator.generate(target_channel, messages)
        print(f"✅ Archive created: {zip_path}")
        print(f"📦 Size: {os.path.getsize(zip_path) / 1024:.2f} KB")
        
    except Exception as e:
        print(f"❌ Generation failed: {e}")
    finally:
        # Cleanup
        print("✨ Done!")

if __name__ == "__main__":
    asyncio.run(test_archiver_real())
