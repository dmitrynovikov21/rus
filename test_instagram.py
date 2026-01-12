#!/usr/bin/env python3
"""
Test script for Instagram Hybrid Downloader.
Downloads Instagram videos/reels using cookie rotation + API fallback.
"""

import asyncio
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from services.instagram import get_instagram_manager
from common.settings import get_settings
from common import setup_logger, get_logger

# Setup logging
setup_logger(log_level="INFO", json_format=False)
logger = get_logger(__name__)


# Test Instagram URLs (public reels and posts)
TEST_URLS = [
    # Reels
    "https://www.instagram.com/reel/C0example1/",
    "https://www.instagram.com/reel/C1example2/",
    
    # Posts with video
    "https://www.instagram.com/p/C2example3/",
    "https://www.instagram.com/p/C3example4/",
]


async def download_and_save(url: str, output_dir: Path, index: int):
    """
    Download Instagram video and save to output directory.
    
    Args:
        url: Instagram URL
        output_dir: Directory to save files
        index: File index for naming
    """
    logger.info(f"📥 Downloading {index+1}: {url}")
    
    settings = get_settings()
    instagram_manager = get_instagram_manager(api_key=settings.rocket_api_key)
    
    try:
        result, method = await instagram_manager.process_instagram_link(url)
        
        if result:
            logger.info(f"✅ Success via {method.upper()}")
            
            # Handle different result types
            if method == 'local':
                # Result is file path
                source_path = Path(result)
                dest_path = output_dir / f"instagram_{index+1}{source_path.suffix}"
                
                # Copy file
                import shutil
                shutil.copy(source_path, dest_path)
                logger.info(f"💾 Saved to: {dest_path}")
                
            elif method == 'api':
                # Result is URL, need to download
                import aiohttp
                dest_path = output_dir / f"instagram_{index+1}.mp4"
                
                async with aiohttp.ClientSession() as session:
                    async with session.get(result) as response:
                        if response.status == 200:
                            with open(dest_path, 'wb') as f:
                                async for chunk in response.content.iter_chunked(8192):
                                    f.write(chunk)
                            logger.info(f"💾 Saved to: {dest_path}")
                        else:
                            logger.error(f"❌ Failed to download: HTTP {response.status}")
        else:
            logger.error(f"❌ Download failed for: {url}")
            
    except Exception as e:
        logger.error(f"❌ Error: {e}")


async def main():
    """Main test function."""
    logger.info("🚀 Starting Instagram Downloader Test")
    
    # Create output directory
    output_dir = Path("./instagram_downloads")
    output_dir.mkdir(exist_ok=True)
    logger.info(f"📁 Output directory: {output_dir.absolute()}")
    
    # Download all test URLs
    tasks = []
    for i, url in enumerate(TEST_URLS):
        task = download_and_save(url, output_dir, i)
        tasks.append(task)
    
    # Run all downloads concurrently
    await asyncio.gather(*tasks, return_exceptions=True)
    
    logger.info("✅ Test complete! Check ./instagram_downloads/ folder")


if __name__ == "__main__":
    asyncio.run(main())
