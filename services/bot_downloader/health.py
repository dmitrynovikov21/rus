"""
Health check endpoints for monitoring system status.
"""

from fastapi import APIRouter, Response
from pydantic import BaseModel

from common import get_settings, get_logger, QueueMonitor

logger = get_logger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


class HealthStatus(BaseModel):
    """Health check response."""
    status: str
    bot: str
    database: str
    redis: str
    queues: dict[str, int]


class QueueStatus(BaseModel):
    """Queue status response."""
    downloads_queue: int
    tg_scraper_tasks: int
    tg_validation_queue: int
    tg_archive_queue: int
    total: int
    status: str


@router.get("/", response_model=HealthStatus)
async def health_check():
    """
    Basic health check endpoint.
    Returns overall system status.
    """
    settings = get_settings()
    
    # Check Redis and get queue lengths
    try:
        monitor = QueueMonitor(str(settings.redis_url))
        queues = await monitor.get_all_queues_status()
        await monitor.close()
        redis_status = "ok"
    except Exception as e:
        logger.error("redis_health_check_failed", error=str(e))
        queues = {}
        redis_status = "error"
    
    # Check Database (simple connection test)
    try:
        from common import get_async_session
        from sqlalchemy import text
        async with get_async_session() as session:
            await session.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as e:
        logger.error("db_health_check_failed", error=str(e))
        db_status = "error"
    
    # Overall status
    overall = "healthy" if redis_status == "ok" and db_status == "ok" else "degraded"
    
    return HealthStatus(
        status=overall,
        bot="running",
        database=db_status,
        redis=redis_status,
        queues=queues
    )


@router.get("/queues", response_model=QueueStatus)
async def queue_status():
    """
    Get detailed queue status.
    Useful for monitoring backpressure.
    """
    settings = get_settings()
    
    try:
        monitor = QueueMonitor(str(settings.redis_url))
        queues = await monitor.get_all_queues_status()
        await monitor.close()
        
        total = sum(queues.values())
        status = "ok" if total < 100 else "busy" if total < 200 else "overloaded"
        
        return QueueStatus(
            downloads_queue=queues.get("downloads_queue", 0),
            tg_scraper_tasks=queues.get("tg_scraper_tasks", 0),
            tg_validation_queue=queues.get("tg_validation_queue", 0),
            tg_archive_queue=queues.get("tg_archive_queue", 0),
            total=total,
            status=status
        )
    except Exception as e:
        logger.error("queue_status_failed", error=str(e))
        return QueueStatus(
            downloads_queue=-1,
            tg_scraper_tasks=-1,
            tg_validation_queue=-1,
            tg_archive_queue=-1,
            total=-1,
            status="error"
        )


@router.get("/ready")
async def readiness_check(response: Response):
    """
    Kubernetes-style readiness probe.
    Returns 200 if ready to accept traffic, 503 otherwise.
    """
    settings = get_settings()
    
    try:
        monitor = QueueMonitor(str(settings.redis_url))
        queue_len = await monitor.get_queue_length("downloads_queue")
        await monitor.close()
        
        # Not ready if queue is too long
        if queue_len > 200:
            response.status_code = 503
            return {"ready": False, "reason": "queue_overloaded", "queue_length": queue_len}
        
        return {"ready": True, "queue_length": queue_len}
    except Exception as e:
        response.status_code = 503
        return {"ready": False, "reason": str(e)}


@router.get("/live")
async def liveness_check():
    """
    Kubernetes-style liveness probe.
    Returns 200 if the service is alive.
    """
    return {"alive": True}

