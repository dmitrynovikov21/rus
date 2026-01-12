"""
Health check endpoints for aiohttp (webhook mode).
"""

import json
from aiohttp import web

from common import get_settings, get_logger, QueueMonitor

logger = get_logger(__name__)


async def health_check(request: web.Request) -> web.Response:
    """Basic health check endpoint."""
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
    
    # Check Database
    try:
        from common import get_async_session
        from sqlalchemy import text
        async with get_async_session() as session:
            await session.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as e:
        logger.error("db_health_check_failed", error=str(e))
        db_status = "error"
    
    overall = "healthy" if redis_status == "ok" and db_status == "ok" else "degraded"
    
    return web.json_response({
        "status": overall,
        "bot": "running",
        "database": db_status,
        "redis": redis_status,
        "queues": queues
    })


async def queue_status(request: web.Request) -> web.Response:
    """Get detailed queue status."""
    settings = get_settings()
    
    try:
        monitor = QueueMonitor(str(settings.redis_url))
        queues = await monitor.get_all_queues_status()
        await monitor.close()
        
        total = sum(queues.values())
        status = "ok" if total < 100 else "busy" if total < 200 else "overloaded"
        
        return web.json_response({
            "downloads_queue": queues.get("downloads_queue", 0),
            "tg_scraper_tasks": queues.get("tg_scraper_tasks", 0),
            "tg_validation_queue": queues.get("tg_validation_queue", 0),
            "tg_archive_queue": queues.get("tg_archive_queue", 0),
            "total": total,
            "status": status
        })
    except Exception as e:
        logger.error("queue_status_failed", error=str(e))
        return web.json_response({
            "downloads_queue": -1,
            "tg_scraper_tasks": -1,
            "tg_validation_queue": -1,
            "tg_archive_queue": -1,
            "total": -1,
            "status": "error"
        }, status=500)


async def readiness_check(request: web.Request) -> web.Response:
    """Kubernetes-style readiness probe."""
    settings = get_settings()
    
    try:
        monitor = QueueMonitor(str(settings.redis_url))
        queue_len = await monitor.get_queue_length("downloads_queue")
        await monitor.close()
        
        if queue_len > 200:
            return web.json_response(
                {"ready": False, "reason": "queue_overloaded", "queue_length": queue_len},
                status=503
            )
        
        return web.json_response({"ready": True, "queue_length": queue_len})
    except Exception as e:
        return web.json_response(
            {"ready": False, "reason": str(e)},
            status=503
        )


async def liveness_check(request: web.Request) -> web.Response:
    """Kubernetes-style liveness probe."""
    return web.json_response({"alive": True})


def setup_health_routes(app: web.Application) -> None:
    """Register health check routes."""
    app.router.add_get("/health", health_check)
    app.router.add_get("/health/", health_check)
    app.router.add_get("/health/queues", queue_status)
    app.router.add_get("/health/ready", readiness_check)
    app.router.add_get("/health/live", liveness_check)
    
    logger.info("health_routes_registered")

