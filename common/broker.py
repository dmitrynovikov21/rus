"""
Simple Redis Broker for task queueing.
"""

import json
from typing import Any, Optional

import redis.asyncio as redis
from pydantic import BaseModel


class SimpleBroker:
    """
    A lightweight Redis broker context manager.
    
    Usage:
        async with SimpleBroker(redis_url) as broker:
            await broker.enqueue("queue_name", task_payload)
            task = await broker.dequeue("queue_name")
    """

    def __init__(self, redis_url: str):
        self.redis_url = redis_url
        self.client: Optional[redis.Redis] = None

    async def __aenter__(self):
        self.client = redis.from_url(self.redis_url, decode_responses=False)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.aclose()

    async def enqueue(self, queue_name: str, payload: BaseModel | dict) -> None:
        """Push a task to the tail of the queue."""
        if not self.client:
            raise RuntimeError("Broker not initialized. Use 'async with' context.")

        if isinstance(payload, BaseModel):
            data = payload.model_dump_json()
        else:
            data = json.dumps(payload)

        await self.client.rpush(queue_name, data)

    async def dequeue(self, queue_name: str, timeout: int = 0) -> Optional[bytes]:
        """
        Pop a task from the head of the queue (blocking).
        Returns raw bytes or None if timeout.
        """
        if not self.client:
            raise RuntimeError("Broker not initialized. Use 'async with' context.")

        # blpop returns (queue_name, element) or None
        result = await self.client.blpop(queue_name, timeout=timeout)
        if result:
            return result[1]
        return None
