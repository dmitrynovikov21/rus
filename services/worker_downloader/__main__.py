"""
Main entry point for the Worker service.
Refactored for Robustness and Clean Architecture.
"""

import asyncio
import signal
import sys
import json
from pathlib import Path
from typing import Optional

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
from common.schemas import DownloadTaskPayload
from services.worker_downloader.worker import DownloadWorker

# Initialize settings and logger
settings = get_settings()
setup_logger(log_level=settings.log_level, json_format=not settings.debug)
logger = get_logger(__name__)


class WorkerService:
    """
    Worker Service responsible for consuming tasks and executing business logic.
    Handles lifecycle, graceful shutdown, and error boundaries.
    """

    def __init__(self, broker: SimpleBroker):
        self.broker = broker
        self.worker_logic: Optional[DownloadWorker] = None
        self.running = True
        self.current_task_id: Optional[str] = None

    async def startup(self) -> None:
        """Initialize resources."""
        logger.info("worker_startup_sequence_begins")
        
        await init_database()
        # broker is already connected via context manager
        
        # Initialize business logic
        self.worker_logic = DownloadWorker()
        
        logger.info("worker_ready_to_serve")

    async def shutdown(self) -> None:
        """Cleanup resources."""
        logger.info("worker_shutdown_sequence_begins")
        self.running = False
        
        if self.worker_logic:
            await self.worker_logic.close()
            
        await close_database()
        # broker closes via context manager
        
        logger.info("worker_shutdown_complete")

    async def loop(self) -> None:
        """Main processing loop."""
        logger.info("worker_listening_queue", queue="downloads_queue")
        
        while self.running:
            try:
                # Blocking pop with timeout to allow checking self.running
                raw_data = await self.broker.dequeue("downloads_queue", timeout=2)
                
                if not raw_data:
                    continue
                
                # Parse task
                data = json.loads(raw_data)
                task = DownloadTaskPayload(**data)

                self.current_task_id = str(task.task_id)
                logger.info("task_received", task_id=str(task.task_id), url=str(task.url))

                # Execute business logic with ALL task fields
                if self.worker_logic:
                    await self.worker_logic.process_download(
                        task_id=str(task.task_id),
                        url=str(task.url),
                        chat_id=task.chat_id,
                        message_id=task.message_id,
                        user_id=task.user_id,
                        # Pass batch fields properly
                        batch_mode=task.batch_mode,
                        batch_total=task.batch_total,
                        batch_index=task.batch_index,
                    )
                
                self.current_task_id = None

            except asyncio.CancelledError:
                logger.info("worker_loop_cancelled")
                break
            except Exception as e:
                logger.error("worker_loop_error", error=str(e), exc_info=True)
                # Prevent busy loop in case of broker failure
                await asyncio.sleep(5)


async def main() -> None:
    """Bootstrap the worker service."""
    
    # Signal handling for Graceful Shutdown
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()

    def handle_signal():
        logger.info("signal_received_stopping_worker")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, handle_signal)

    # Context Manager for Broker
    async with SimpleBroker(str(settings.redis_url)) as broker:
        service = WorkerService(broker)
        
        try:
            await service.startup()
            
            # Run loop until signal
            task = asyncio.create_task(service.loop())
            
            # Wait for signal
            while not stop_event.is_set():
                if task.done():
                    # If loop exited prematurely (crash), raise exception
                    task.result()
                    break
                await asyncio.sleep(1)
            
            # Signal received, stop service
            service.running = False
            # Wait for loop to finish current task
            try:
                await asyncio.wait_for(task, timeout=30)
            except asyncio.TimeoutError:
                logger.warning("worker_loop_timeout_cancelled")
                task.cancel()
                
        except Exception as e:
            logger.critical("worker_fatal_crash", error=str(e), exc_info=True)
        finally:
            await service.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass
