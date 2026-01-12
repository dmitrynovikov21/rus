"""
Entry point for Compressor Worker.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from common import setup_logger, get_logger, get_settings

settings = get_settings()
setup_logger(log_level=settings.log_level, json_format=not settings.debug)
logger = get_logger(__name__)


async def main():
    """Run the compressor worker."""
    from services.worker_compressor.worker import CompressionWorker
    
    worker = CompressionWorker()
    
    logger.info("compressor_worker_started")
    
    try:
        await worker.run()
    except KeyboardInterrupt:
        logger.info("compressor_worker_stopped")
    except Exception as e:
        logger.error("compressor_worker_crashed", error=str(e))
        raise


if __name__ == "__main__":
    asyncio.run(main())

