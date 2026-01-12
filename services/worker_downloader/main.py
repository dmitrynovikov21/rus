"""
Main entry point for the Downloader Worker Service.
Listens to Redis queue and processes download tasks.
"""

import asyncio

from taskiq import TaskiqScheduler
from taskiq_redis import ListQueueBroker

from common.database import init_db, close_db
from common.logger import logger
from common.settings import settings
from services.worker_downloader.tasks import process_download_task


async def main() -> None:
    """
    Main function to start the worker.
    Initializes database and starts listening to Redis queue.
    """
    logger.info("Starting Downloader Worker")
    
    # Initialize database
    await init_db()
    logger.info("Database initialized")
    
    # Create TaskIQ broker
    broker = ListQueueBroker(settings.REDIS_URL, queue_name="downloads_queue")
    
    # Register task
    broker.register_task(process_download_task, task_name="process_download")
    
    try:
        logger.info("Worker started. Listening for tasks...")
        await broker.startup()
        
        # Keep worker running
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("Worker stopped by user")
    finally:
        await broker.shutdown()
        await close_db()
        logger.info("Worker stopped")


if __name__ == "__main__":
    asyncio.run(main())

