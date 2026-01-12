"""
Client for Backend Core API.
Used by all bots to sync users, log events, and get ads.
"""

from typing import Optional

import aiohttp

from common import get_settings, get_logger

logger = get_logger(__name__)
settings = get_settings()

# Backend Core URL (configurable)
BACKEND_CORE_URL = settings.backend_core_url if hasattr(settings, 'backend_core_url') else "http://localhost:8080"


class CoreClient:
    """HTTP client for Backend Core API."""

    def __init__(self, base_url: str = BACKEND_CORE_URL):
        self.base_url = base_url.rstrip("/")
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=10)
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    async def sync_user(
        self,
        telegram_id: int,
        username: Optional[str],
        full_name: str,
        language_code: str = "en",
        bot_source: str = "downloader",
    ) -> dict:
        """
        Sync user data with Backend Core.
        
        Returns:
            Dict with user_id, is_new, is_blocked
        """
        session = await self._get_session()
        
        try:
            async with session.post(
                f"{self.base_url}/internal/sync-user",
                json={
                    "telegram_id": telegram_id,
                    "username": username,
                    "full_name": full_name,
                    "language_code": language_code,
                    "bot_source": bot_source,
                },
            ) as resp:
                if resp.status == 200:
                    return await resp.json()
                else:
                    logger.error(
                        "sync_user_failed",
                        status=resp.status,
                        telegram_id=telegram_id,
                    )
                    return {"user_id": 0, "is_new": False, "is_blocked": False}
        except Exception as e:
            logger.error("sync_user_error", error=str(e), telegram_id=telegram_id)
            return {"user_id": 0, "is_new": False, "is_blocked": False}

    async def log_event(
        self,
        telegram_id: int,
        bot_name: str,
        action_type: str,
        action_data: Optional[str] = None,
    ) -> bool:
        """Log user activity event."""
        session = await self._get_session()
        
        try:
            async with session.post(
                f"{self.base_url}/internal/log-event",
                json={
                    "telegram_id": telegram_id,
                    "bot_name": bot_name,
                    "action_type": action_type,
                    "action_data": action_data,
                },
            ) as resp:
                return resp.status == 200
        except Exception as e:
            logger.error("log_event_error", error=str(e))
            return False

    async def get_footer_ad(self, bot_type: str = "downloader") -> Optional[str]:
        """Get footer ad text."""
        session = await self._get_session()
        
        try:
            async with session.get(
                f"{self.base_url}/internal/ads/footer",
                params={"bot_type": bot_type},
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get("text") if data.get("is_active") else None
                return None
        except Exception as e:
            logger.error("get_footer_ad_error", error=str(e))
            return None

    async def mark_user_blocked(self, telegram_id: int) -> bool:
        """Mark user as blocked (they blocked the bot)."""
        session = await self._get_session()
        
        try:
            async with session.post(
                f"{self.base_url}/internal/users/mark-blocked",
                params={"telegram_id": telegram_id},
            ) as resp:
                return resp.status == 200
        except Exception as e:
            logger.error("mark_blocked_error", error=str(e))
            return False


# Global instance
_core_client: Optional[CoreClient] = None


def get_core_client() -> CoreClient:
    """Get or create global CoreClient instance."""
    global _core_client
    if _core_client is None:
        _core_client = CoreClient()
    return _core_client

