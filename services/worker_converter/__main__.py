"""
Entry point for Converter Worker.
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
    """Run the converter worker."""
    from services.worker_converter.worker import ConversionWorker
    
    worker = ConversionWorker()
    
    logger.info("converter_worker_started")
    
    try:
        await worker.run()
    except KeyboardInterrupt:
        logger.info("converter_worker_stopped")
    except Exception as e:
        logger.error("converter_worker_crashed", error=str(e))
        raise


if __name__ == "__main__":
    asyncio.run(main())

