"""
Script to authenticate Pyrogram UserBot.
Run this locally once to generate the session file.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from pyrogram import Client
from common import get_settings

async def main():
    settings = get_settings()
    
    if not settings.tg_api_id or not settings.tg_api_hash:
        print("❌ Error: TG_API_ID or TG_API_HASH not found in .env")
        return

    print(f"🚀 Starting authentication for session '{settings.tg_session_name}'...")
    
    app = Client(
        name=settings.tg_session_name,
        api_id=settings.tg_api_id,
        api_hash=settings.tg_api_hash,
        workdir="." # Save session in root or specific folder
    )

    await app.start()
    
    me = await app.get_me()
    print(f"✅ Successfully logged in as: {me.first_name} (@{me.username})")
    print(f"📁 Session file saved: {settings.tg_session_name}.session")
    
    await app.stop()

if __name__ == "__main__":
    asyncio.run(main())




