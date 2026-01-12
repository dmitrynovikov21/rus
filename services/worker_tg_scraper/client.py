"""
Telegram Session Manager using Pyrogram.
Handles session rotation, FloodWait cooldowns, and Round-Robin selection.
"""

import asyncio
import time
from typing import Optional, List, Dict
from dataclasses import dataclass

from pyrogram import Client
from pyrogram.errors import FloodWait

from common import get_settings, get_logger

logger = get_logger(__name__)


@dataclass
class SessionState:
    client: Client
    session_string: str
    is_connected: bool = False
    cooldown_until: float = 0.0

    @property
    def is_available(self) -> bool:
        return time.time() >= self.cooldown_until


class SessionManager:
    _instance: Optional["SessionManager"] = None

    def __init__(self):
        settings = get_settings()
        self.sessions: List[SessionState] = []
        self._current_index = 0
        self._lock = asyncio.Lock()

        # Load main session
        if settings.tg_session_name and settings.tg_api_id and settings.tg_api_hash:
            # Main session (file based or string)
            # For simplicity, we assume we might leverage multiple sessions.
            # If session strings are provided, use them.
            pass

        # Load extra sessions from strings
        # First, ensure we load any extra sessions from env
        settings.load_extra_sessions()
        
        session_strings = settings.tg_session_strings
        if not session_strings and settings.tg_session_name:
            # Fallback to single session mode if no strings provided
            # We treat the 'name' based session as one entry without string (uses file)
            client = Client(
                name=settings.tg_session_name,
                api_id=settings.tg_api_id,
                api_hash=settings.tg_api_hash,
                workdir="."
            )
            self.sessions.append(SessionState(client=client, session_string="file_session"))
        
        # Add string-based sessions
        for i, s in enumerate(session_strings):
            client = Client(
                name=f"session_{i}",
                api_id=settings.tg_api_id,
                api_hash=settings.tg_api_hash,
                session_string=s,
                in_memory=True
            )
            self.sessions.append(SessionState(client=client, session_string=s))

        if not self.sessions:
            raise ValueError("No Telegram sessions validation configured!")

        logger.info("session_manager_initialized", count=len(self.sessions))

    @classmethod
    async def get_instance(cls) -> "SessionManager":
        if not cls._instance:
            cls._instance = SessionManager()
        return cls._instance

    async def get_client(self) -> Client:
        """
        Get next available client using Round-Robin.
        Waits if all sessions are on cooldown.
        """
        async with self._lock:
            # Try to find available session
            start_index = self._current_index
            attempts = 0
            
            while attempts < len(self.sessions):
                idx = (start_index + attempts) % len(self.sessions)
                session = self.sessions[idx]
                
                if session.is_available:
                    self._current_index = (idx + 1) % len(self.sessions)
                    
                    if not session.is_connected:
                        try:
                            logger.info("connecting_session", index=idx)
                            await session.client.start()
                            session.is_connected = True
                        except Exception as e:
                            logger.error("session_connection_failed", index=idx, error=str(e))
                            # Mark as broken/cooldown for a long time
                            session.cooldown_until = time.time() + 300
                            attempts += 1
                            continue

                    return session.client
                
                attempts += 1

            # If we are here, all sessions are on cooldown
            # Find the one with minimum wait time
            min_wait = min(max(s.cooldown_until - time.time(), 0) for s in self.sessions)
            logger.warning("all_sessions_cooldown", wait_seconds=min_wait)
            
            # Wait and recurse
            await asyncio.sleep(min_wait + 1)
            return await self.get_client()

    async def report_flood_wait(self, client: Client, seconds: int):
        """
        Report FloodWait error for a client to trigger rotation.
        """
        async with self._lock:
            for i, session in enumerate(self.sessions):
                if session.client == client:
                    session.cooldown_until = time.time() + seconds
                    logger.warning(
                        "session_flood_wait", 
                        index=i, 
                        seconds=seconds, 
                        until=time.ctime(session.cooldown_until)
                    )
                    break

    @classmethod
    async def stop(cls) -> None:
        """Stop all clients."""
        if cls._instance:
            for session in cls._instance.sessions:
                if session.is_connected:
                    try:
                        await session.client.stop()
                    except Exception as e:
                        logger.warning("client_stop_error", error=str(e))
            cls._instance = None
            logger.info("session_manager_stopped")

