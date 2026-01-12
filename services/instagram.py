"""
Instagram Hybrid Downloader with Cookie Rotation and API Fallback.

Architecture:
1. Try local download with yt-dlp using rotated cookies
2. If fails -> fallback to RocketAPI
3. Track cooldowns for rate-limited cookies
"""

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import aiohttp
import yt_dlp

from common import get_logger

logger = get_logger(__name__)


@dataclass
class CookieFile:
    """Represents a cookie file with its status."""
    path: Path
    name: str
    is_active: bool = True
    cooldown_until: Optional[datetime] = None


class InstagramManager:
    """
    Manages Instagram downloads with cookie rotation and API fallback.
    
    Flow:
    1. Try yt-dlp with next available cookie
    2. On failure (login/rate limit) -> mark cookie as cooldown
    3. Fallback to RocketAPI if all cookies are down
    """
    
    def __init__(self, cookies_dir: str = "./cookies", api_key: Optional[str] = None):
        self.cookies_dir = Path(cookies_dir)
        self.api_key = api_key
        self.cookie_files: List[CookieFile] = []
        self.current_cookie_index = 0
        
        self._load_cookies()
    
    def _load_cookies(self) -> None:
        """Load all inst_*.txt cookie files from cookies directory."""
        if not self.cookies_dir.exists():
            logger.warning("cookies_dir_not_found", path=str(self.cookies_dir))
            return
        
        cookie_paths = sorted(self.cookies_dir.glob("inst_*.txt"))
        
        for cookie_path in cookie_paths:
            cookie = CookieFile(
                path=cookie_path,
                name=cookie_path.name
            )
            self.cookie_files.append(cookie)
            logger.info("cookie_loaded", name=cookie.name)
        
        if not self.cookie_files:
            logger.warning("no_instagram_cookies_found", dir=str(self.cookies_dir))
    
    def _get_next_active_cookie(self) -> Optional[CookieFile]:
        """Get next available cookie (not in cooldown)."""
        if not self.cookie_files:
            return None
        
        # Check cooldowns and reactivate expired ones
        now = datetime.now()
        for cookie in self.cookie_files:
            if cookie.cooldown_until and now >= cookie.cooldown_until:
                cookie.is_active = True
                cookie.cooldown_until = None
                logger.info("cookie_reactivated", name=cookie.name)
        
        # Round-robin through active cookies
        attempts = 0
        while attempts < len(self.cookie_files):
            cookie = self.cookie_files[self.current_cookie_index]
            self.current_cookie_index = (self.current_cookie_index + 1) % len(self.cookie_files)
            attempts += 1
            
            if cookie.is_active:
                return cookie
        
        return None
    
    def _mark_cookie_cooldown(self, cookie: CookieFile, duration_hours: int = 1) -> None:
        """Mark cookie as inactive with cooldown."""
        cookie.is_active = False
        cookie.cooldown_until = datetime.now() + timedelta(hours=duration_hours)
        logger.warning(
            "cookie_cooldown",
            name=cookie.name,
            until=cookie.cooldown_until.isoformat()
        )
    
    async def download_local(self, url: str, cookie_file: Optional[CookieFile] = None) -> Optional[str]:
        """
        Download Instagram video using yt-dlp with optional cookies.
        
        Args:
            url: Instagram video URL
            cookie_file: Optional cookie file to use
            
        Returns:
            Path to downloaded file or None if failed
        """
        ydl_opts = {
            'format': 'best',
            'outtmpl': '/tmp/instagram_%(id)s.%(ext)s',
            'quiet': True,
            'no_warnings': True,
            'extract_flat': False,
        }
        
        # Add cookies if provided
        if cookie_file:
            ydl_opts['cookiefile'] = str(cookie_file.path)
            logger.info("attempting_local_download", url=url, cookie=cookie_file.name)
        else:
            logger.info("attempting_local_download_no_auth", url=url)
        
        try:
            # Run yt-dlp in thread pool (it's blocking)
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                self._download_with_ytdlp,
                url,
                ydl_opts
            )
            
            if result:
                logger.info("local_download_success", file=result, with_cookie=cookie_file is not None)
                return result
            
            return None
            
        except yt_dlp.utils.DownloadError as e:
            error_msg = str(e).lower()
            
            # Only mark cookie for cooldown if we actually used it
            if cookie_file:
                # Check for specific errors
                if "login" in error_msg or "private" in error_msg:
                    logger.error("cookie_login_required", cookie=cookie_file.name)
                    self._mark_cookie_cooldown(cookie_file, duration_hours=24)
                    
                elif "rate" in error_msg or "too many" in error_msg:
                    logger.error("cookie_rate_limited", cookie=cookie_file.name)
                    self._mark_cookie_cooldown(cookie_file, duration_hours=1)
                
                else:
                    logger.error("local_download_error", error=error_msg, cookie=cookie_file.name)
            else:
                logger.error("local_download_error_no_cookie", error=error_msg)
            
            return None
            
        except Exception as e:
            logger.error("unexpected_local_error", error=str(e), cookie=cookie_file.name if cookie_file else "none")
            return None
    
    def _download_with_ytdlp(self, url: str, opts: dict) -> Optional[str]:
        """Blocking yt-dlp download (runs in thread pool)."""
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if info and 'requested_downloads' in info:
                    return info['requested_downloads'][0]['filepath']
                return None
        except Exception:
            raise
    
    async def download_api(self, url: str) -> Optional[str]:
        """
        Download Instagram video using RapidAPI as fallback.
        
        Args:
            url: Instagram video URL
            
        Returns:
            Direct video URL from API or None if failed
        """
        if not self.api_key:
            logger.error("api_key_missing", url=url)
            return None
        
        # Instagram Downloader API (working endpoint from screenshot)
        api_url = "https://instagram-downloader-download-instagram-videos-stories1.p.rapidapi.com/get-info-rapidapi"
        
        headers = {
            "x-rapidapi-key": self.api_key,
            "x-rapidapi-host": "instagram-downloader-download-instagram-videos-stories1.p.rapidapi.com"
        }
        
        # API expects 'url' parameter
        params = {"url": url}
        
        try:
            logger.info("attempting_api_download", url=url)
            
            async with aiohttp.ClientSession() as session:
                async with session.get(api_url, headers=headers, params=params, timeout=30) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        # Parse response based on API structure
                        # API returns: {"media": [{"type": "...", "quality": "...", "thumbnail": "URL"}]}
                        video_url = None
                        
                        if isinstance(data, dict) and 'media' in data:
                            media_list = data['media']
                            
                            if isinstance(media_list, list) and len(media_list) > 0:
                                # Get first media item
                                media_item = media_list[0]
                                
                                if isinstance(media_item, dict):
                                    # Extract URL from thumbnail field
                                    video_url = media_item.get('thumbnail') or media_item.get('url')
                        
                        if video_url:
                            logger.info("api_download_success", video_url=video_url[:100])
                            return video_url
                        else:
                            logger.error("api_no_video_url", response_structure=str(data)[:200])
                            return None
                    else:
                        error_text = await response.text()
                        logger.error("api_request_failed", status=response.status, error=error_text[:200])
                        return None
                        
        except asyncio.TimeoutError:
            logger.error("api_timeout", url=url)
            return None
            
        except Exception as e:
            logger.error("api_error", error=str(e), url=url)
            return None
    
    async def process_instagram_link(self, url: str) -> Tuple[Optional[str], str]:
        """
        Main orchestrator: Try local without auth → with cookies → API fallback.
        
        Args:
            url: Instagram video URL
            
        Returns:
            Tuple of (file_path_or_url, method_used)
            method_used: 'local_no_auth', 'local_cookie', 'api', or 'failed'
        """
        # Attempt 1: Try yt-dlp WITHOUT cookies (works for public posts)
        logger.info("trying_no_auth_first", url=url)
        result = await self.download_local(url, cookie_file=None)
        if result:
            return result, 'local_no_auth'
        
        logger.info("no_auth_failed_trying_cookies", url=url)
        
        # Attempt 2: Try yt-dlp WITH cookie rotation
        cookie = self._get_next_active_cookie()
        
        if cookie:
            result = await self.download_local(url, cookie)
            if result:
                return result, 'local_cookie'
            
            logger.warning("cookies_failed_trying_api", url=url)
        else:
            logger.warning("no_active_cookies_trying_api", url=url)
        
        # Attempt 3: API fallback (last resort)
        result = await self.download_api(url)
        if result:
            return result, 'api'
        
        # All methods failed
        logger.error("all_methods_failed", url=url)
        return None, 'failed'


# Singleton instance
_instagram_manager: Optional[InstagramManager] = None


def get_instagram_manager(api_key: Optional[str] = None) -> InstagramManager:
    """Get singleton InstagramManager instance."""
    global _instagram_manager
    
    if _instagram_manager is None:
        _instagram_manager = InstagramManager(api_key=api_key)
    
    return _instagram_manager
