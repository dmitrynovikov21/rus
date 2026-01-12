#!/usr/bin/env python3
"""Quick test with real Instagram URL."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from services.instagram import get_instagram_manager
from common.settings import get_settings
from common import setup_logger, get_logger

setup_logger(log_level="INFO", json_format=False)
logger = get_logger(__name__)


async def main():
    url = "https://www.instagram.com/reels/C1UABk-xTaY/"
    
    logger.info(f"🎬 Testing Instagram download: {url}")
    
    settings = get_settings()
    instagram_manager = get_instagram_manager(api_key=settings.rocket_api_key)
    
    result, method = await instagram_manager.process_instagram_link(url)
    
    if result:
        logger.info(f"✅ SUCCESS via {method.upper()}!")
        logger.info(f"📍 Result: {result}")
        
        # If it's a file path
        if method == 'local' and Path(result).exists():
            dest = Path("./instagram_test_video.mp4")
            import shutil
            shutil.copy(result, dest)
            logger.info(f"💾 Saved to: {dest.absolute()}")
            
        # If it's API URL
        elif method == 'api':
            logger.info(f"🔗 Direct URL from API: {result}")
            logger.info("You can download it manually or integrate into worker")
    else:
        logger.error("❌ Download failed")


if __name__ == "__main__":
    asyncio.run(main())
