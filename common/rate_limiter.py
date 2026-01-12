"""
Rate Limiter using Redis.
Implements sliding window algorithm for per-user rate limiting.
"""

import time
from typing import Tuple

import redis.asyncio as redis

from common import get_logger

logger = get_logger(__name__)


class RateLimiter:
    """
    Redis-based rate limiter using sliding window.
    
    Usage:
        limiter = RateLimiter(redis_url)
        allowed, remaining, reset_after = await limiter.check("user:123", limit=5, window=60)
        if not allowed:
            print(f"Rate limited. Try again in {reset_after} seconds")
    """

    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self._client = None

    async def _get_client(self) -> redis.Redis:
        if not self._client:
            self._client = redis.from_url(self.redis_url)
        return self._client

    async def check(
        self,
        key: str,
        limit: int = 5,
        window: int = 60
    ) -> Tuple[bool, int, int]:
        """
        Check if request is allowed under rate limit.
        
        Args:
            key: Unique identifier (e.g., "user:123456")
            limit: Maximum requests per window
            window: Time window in seconds
            
        Returns:
            Tuple of (allowed, remaining_requests, seconds_until_reset)
        """
        client = await self._get_client()
        now = time.time()
        window_start = now - window
        
        # Redis key for this rate limit
        redis_key = f"ratelimit:{key}"
        
        # Use pipeline for atomic operations
        pipe = client.pipeline()
        
        # Remove old entries outside the window
        pipe.zremrangebyscore(redis_key, 0, window_start)
        
        # Count current entries in window
        pipe.zcard(redis_key)
        
        # Add current request with timestamp as score
        pipe.zadd(redis_key, {str(now): now})
        
        # Set expiry on the key
        pipe.expire(redis_key, window)
        
        results = await pipe.execute()
        
        # results[1] is the count BEFORE adding current request
        current_count = results[1]
        
        if current_count >= limit:
            # Rate limited - get oldest entry to calculate reset time
            oldest = await client.zrange(redis_key, 0, 0, withscores=True)
            if oldest:
                oldest_time = oldest[0][1]
                reset_after = int(window - (now - oldest_time)) + 1
            else:
                reset_after = window
            
            logger.warning(
                "rate_limit_exceeded",
                key=key,
                count=current_count,
                limit=limit
            )
            
            return False, 0, reset_after
        
        remaining = limit - current_count - 1
        return True, remaining, 0

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None


class QueueMonitor:
    """
    Monitor Redis queue lengths for backpressure control.
    """

    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self._client = None

    async def _get_client(self) -> redis.Redis:
        if not self._client:
            self._client = redis.from_url(self.redis_url)
        return self._client

    async def get_queue_length(self, queue_name: str) -> int:
        """Get current length of a queue."""
        client = await self._get_client()
        return await client.llen(queue_name)

    async def is_queue_full(self, queue_name: str, max_size: int = 100) -> bool:
        """Check if queue exceeds maximum size."""
        length = await self.get_queue_length(queue_name)
        return length >= max_size

    async def get_all_queues_status(self) -> dict:
        """Get status of all known queues."""
        client = await self._get_client()
        
        queues = [
            "downloads_queue",
            "tg_scraper_tasks",
            "tg_validation_queue",
            "tg_archive_queue",
        ]
        
        status = {}
        for queue in queues:
            status[queue] = await client.llen(queue)
        
        return status

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None

