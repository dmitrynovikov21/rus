"""
Media downloader using yt-dlp.
Handles videos, audio, AND images from various platforms.
"""

import asyncio
import enum
import httpx
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, List

from fake_useragent import UserAgent
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from common import get_logger, get_settings

logger = get_logger(__name__)

# Audio-only platforms
AUDIO_PLATFORMS = [
    'soundcloud', 'spotify', 'bandcamp', 'mixcloud',
    'audiomack', 'deezer', 'yandexmusic', 'applemusic'
]


class MediaType(str, enum.Enum):
    """Type of media content."""
    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"
    NONE = "none"


class FileSizeError(Exception):
    """Raised when file size exceeds limit."""
    pass


class NoMediaError(Exception):
    """Raised when no downloadable media found."""
    pass


@dataclass
class DownloadResult:
    """Result of download operation."""
    file_path: str
    file_size: int
    media_type: MediaType


class MediaDownloader:
    """Downloads videos/audio/images from various platforms using yt-dlp."""

    def __init__(self, temp_dir: str) -> None:
        """Initialize downloader."""
        self.temp_dir = Path(temp_dir)
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        
        settings = get_settings()
        self.ua = UserAgent()
        
        # Base yt-dlp configuration
        self.ydl_opts: Dict = {
            "format": "bestvideo+bestaudio/best",
            "format_sort": ["vcodec:h264", "acodec:m4a"],
            "outtmpl": str(self.temp_dir / "%(id)s.%(ext)s"),
            "noplaylist": True,
            "max_filesize": settings.max_file_size_bytes,
            "quiet": True,
            "no_warnings": True,
            "geo_bypass": True,
            "user_agent": self.ua.random,
            "cookiefile": "/etc/secrets/cookies.txt" if Path("/etc/secrets/cookies.txt").exists() else None,
            "merge_output_format": "mp4",
            "ignoreerrors": False,
            "no_color": True,
        }

    def _is_audio_platform(self, url: str) -> bool:
        """Check if URL is from audio-only platform."""
        url_lower = url.lower()
        return any(platform in url_lower for platform in AUDIO_PLATFORMS)

    async def download(self, url: str) -> DownloadResult:
        """
        Download media from URL.
        Automatically detects content type (video/audio/image).
        
        Returns:
            DownloadResult with file path, size, and media type
        
        Raises:
            NoMediaError: If no downloadable media found
            FileSizeError: If file too large
            DownloadError: If download fails
        """
        logger.info("analyzing_url", url=url)
        
        # Step 1: Extract info WITHOUT downloading
        loop = asyncio.get_event_loop()
        info = await loop.run_in_executor(None, self._extract_info, url)
        
        if info is None:
            raise NoMediaError("Не удалось получить информацию о контенте")
        
        # Step 2: Determine content type
        media_type = self._detect_media_type(info)
        logger.info("media_type_detected", media_type=media_type.value, url=url)
        
        # Step 3: Download based on type
        if media_type == MediaType.VIDEO:
            return await self._download_video(url, info)
        elif media_type == MediaType.AUDIO:
            return await self._download_audio(url, info)
        elif media_type == MediaType.IMAGE:
            return await self._download_images(info)
        else:
            raise NoMediaError("На этой странице нет медиа для скачивания")

    def _extract_info(self, url: str) -> Optional[Dict]:
        """Extract info without downloading."""
        opts = self.ydl_opts.copy()
        opts["quiet"] = True
        opts["no_warnings"] = True
        
        try:
            with YoutubeDL(opts) as ydl:
                return ydl.extract_info(url, download=False)
        except Exception as e:
            logger.warning("extract_info_failed", error=str(e), url=url)
            return None

    def _detect_media_type(self, info: Dict) -> MediaType:
        """
        Detect what type of media is available.
        Priority: Video > Audio > Image > None
        """
        # Check for video formats
        formats = info.get("formats", [])
        has_video = any(
            f.get("vcodec") and f.get("vcodec") != "none" 
            for f in formats
        )
        
        if has_video:
            return MediaType.VIDEO
        
        # Check for audio-only formats
        has_audio = any(
            f.get("acodec") and f.get("acodec") != "none"
            for f in formats
        )
        
        if has_audio:
            return MediaType.AUDIO
        
        # Check for images (thumbnails or direct image URLs)
        thumbnails = info.get("thumbnails", [])
        thumbnail = info.get("thumbnail")
        
        # Twitter/X specific: check for image entries
        if info.get("_type") == "playlist":
            entries = info.get("entries", [])
            for entry in entries:
                if entry and entry.get("thumbnails"):
                    return MediaType.IMAGE
        
        if thumbnails or thumbnail:
            # Filter out generic platform thumbnails (youtube default, etc)
            real_images = [
                t for t in thumbnails 
                if t.get("url") and not any(
                    skip in t.get("url", "").lower() 
                    for skip in ["ytimg.com", "default", "maxresdefault"]
                )
            ]
            if real_images or (thumbnail and "twimg" in thumbnail):
                return MediaType.IMAGE
        
        return MediaType.NONE

    async def _download_video(self, url: str, info: Dict) -> DownloadResult:
        """Download video content."""
        logger.info("downloading_video", url=url)
        
        opts = self.ydl_opts.copy()
        
        loop = asyncio.get_event_loop()
        file_path, file_size = await loop.run_in_executor(
            None, self._download_sync, url, opts
        )
        
        # Compress if needed
        settings = get_settings()
        is_local_api = "api.telegram.org" not in settings.telegram_api_url
        max_size = 2 * 1024 * 1024 * 1024 if is_local_api else 50 * 1024 * 1024
        
        if file_size > max_size:
            logger.info("compressing_video", original_size_mb=file_size / 1024**2)
            file_path, file_size = await self._compress_video(file_path)
        
        return DownloadResult(file_path=file_path, file_size=file_size, media_type=MediaType.VIDEO)

    async def _download_audio(self, url: str, info: Dict) -> DownloadResult:
        """Download audio content."""
        logger.info("downloading_audio", url=url)
        
        opts = self.ydl_opts.copy()
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '320',
        }]
        opts["postprocessor_args"] = []
        
        loop = asyncio.get_event_loop()
        file_path, file_size = await loop.run_in_executor(
            None, self._download_sync, url, opts, True
        )
        
        return DownloadResult(file_path=file_path, file_size=file_size, media_type=MediaType.AUDIO)

    async def _download_images(self, info: Dict) -> DownloadResult:
        """Download images from thumbnails."""
        logger.info("downloading_images")
        
        # Collect all image URLs
        image_urls = []
        
        # Check thumbnails
        thumbnails = info.get("thumbnails", [])
        for thumb in thumbnails:
            url = thumb.get("url")
            if url and "twimg" in url:  # Twitter image
                # Get highest quality version
                url = url.replace("name=small", "name=large").replace("name=medium", "name=large")
                image_urls.append(url)
        
        # Check direct thumbnail
        thumbnail = info.get("thumbnail")
        if thumbnail and thumbnail not in image_urls:
            if "twimg" in thumbnail:
                thumbnail = thumbnail.replace("name=small", "name=large").replace("name=medium", "name=large")
            image_urls.append(thumbnail)
        
        # Check playlist entries (Twitter threads)
        if info.get("_type") == "playlist":
            for entry in info.get("entries", []):
                if entry:
                    for thumb in entry.get("thumbnails", []):
                        url = thumb.get("url")
                        if url and url not in image_urls:
                            if "twimg" in url:
                                url = url.replace("name=small", "name=large").replace("name=medium", "name=large")
                            image_urls.append(url)
        
        if not image_urls:
            raise NoMediaError("Изображения не найдены")
        
        # Download first image (or we could download all and zip them)
        image_url = image_urls[0]
        
        async with httpx.AsyncClient() as client:
            response = await client.get(image_url, headers={"User-Agent": self.ua.random})
            response.raise_for_status()
            
            # Determine extension
            content_type = response.headers.get("content-type", "image/jpeg")
            ext = "jpg"
            if "png" in content_type:
                ext = "png"
            elif "gif" in content_type:
                ext = "gif"
            elif "webp" in content_type:
                ext = "webp"
            
            # Save image
            file_path = self.temp_dir / f"image.{ext}"
            file_path.write_bytes(response.content)
            file_size = file_path.stat().st_size
            
            logger.info("image_downloaded", path=str(file_path), size=file_size)
            
            return DownloadResult(
                file_path=str(file_path),
                file_size=file_size,
                media_type=MediaType.IMAGE
            )

    def _download_sync(self, url: str, opts: Dict, is_audio: bool = False) -> tuple[str, int]:
        """Synchronous download (runs in executor)."""
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            
            if info is None:
                raise DownloadError("Failed to extract video info")
            
            video_id = info.get("id", "video")
            
            # Find downloaded file
            downloaded_file = self._find_downloaded_file(video_id, is_audio)
            
            if not downloaded_file or not downloaded_file.exists():
                raise DownloadError(f"Downloaded file not found for ID: {video_id}")
            
            # Check file size
            file_size = downloaded_file.stat().st_size
            
            settings = get_settings()
            if file_size > settings.max_file_size_bytes:
                downloaded_file.unlink()
                raise FileSizeError(
                    f"File too large: {file_size / (1024**3):.2f}GB "
                    f"(max: {settings.max_file_size_mb / 1024:.2f}GB)"
                )
            
            logger.info(
                "download_completed",
                url=url,
                file_path=str(downloaded_file),
                file_size_mb=file_size / (1024**2),
                is_audio=is_audio
            )
            
            return str(downloaded_file), file_size

    def _find_downloaded_file(self, video_id: str, is_audio: bool = False) -> Path | None:
        """Find downloaded file by video ID."""
        if is_audio:
            patterns = [
                self.temp_dir / f"{video_id}.mp3",
                *self.temp_dir.glob(f"{video_id}*.mp3"),
            ]
        else:
            patterns = [
                self.temp_dir / f"{video_id}.mp4",
                *self.temp_dir.glob(f"{video_id}*.mp4"),
            ]
        
        for file_path in patterns:
            if file_path.exists():
                return file_path
        
        return None

    async def _compress_video(self, input_path: str) -> tuple[str, int]:
        """Compress video using FFmpeg."""
        output_path = str(Path(input_path).parent / "compressed.mp4")
        
        import platform
        is_mac = platform.system() == 'Darwin'
        
        cmd = ["ffmpeg", "-i", input_path]
        
        if is_mac:
            cmd.extend([
                "-c:v", "h264_videotoolbox",
                "-b:v", "1500k",
                "-allow_sw", "1",
            ])
        else:
            cmd.extend([
                "-c:v", "libx264",
                "-crf", "28",
                "-preset", "ultrafast",
            ])
            
        cmd.extend([
            "-vf", "scale=iw:ih:force_original_aspect_ratio=decrease",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-y",
            "--", 
            output_path
        ])
        
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            
            try:
                _, stderr = await asyncio.wait_for(process.communicate(), timeout=300)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                raise Exception("FFmpeg compression timed out")
            
            if process.returncode != 0:
                raise Exception(f"FFmpeg failed with code {process.returncode}")
            
            Path(input_path).unlink()
            new_size = Path(output_path).stat().st_size
            
            return output_path, new_size
            
        except Exception as e:
            logger.error("compression_failed", error=str(e))
            if Path(input_path).exists():
                return input_path, Path(input_path).stat().st_size
            raise


# Backward compatibility alias
VideoDownloader = MediaDownloader
