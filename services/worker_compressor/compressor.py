"""
Compression algorithms for Video, Image, and PDF.
3 levels: Light (-30%), Medium (-50%), Hard (-80%).
"""

import asyncio
import os
from pathlib import Path
from typing import Literal

from common import get_logger

logger = get_logger(__name__)

CompressionLevel = Literal["light", "medium", "hard"]


class VideoCompressor:
    """
    Compress videos using FFmpeg.
    
    Levels:
    - Light: CRF 23, preset medium, original resolution
    - Medium: CRF 26, preset faster, max 1080p
    - Hard: CRF 30, preset veryfast, max 720p, 64k audio
    """

    SETTINGS = {
        "light": {
            "crf": "23",
            "preset": "medium",
            "max_height": None,  # Keep original
            "audio_bitrate": "128k",
        },
        "medium": {
            "crf": "26",
            "preset": "faster",
            "max_height": 1080,
            "audio_bitrate": "96k",
        },
        "hard": {
            "crf": "30",
            "preset": "veryfast",
            "max_height": 720,
            "audio_bitrate": "64k",
        },
    }

    @staticmethod
    async def compress(
        input_path: str,
        output_dir: str,
        level: CompressionLevel,
    ) -> str:
        """
        Compress video file.
        
        Returns:
            Path to compressed file
        """
        settings = VideoCompressor.SETTINGS[level]
        
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}_compressed.mp4")
        
        # Build FFmpeg command
        cmd = [
            "ffmpeg",
            "-y",
            "-i", input_path,
            "-c:v", "libx264",
            "-crf", settings["crf"],
            "-preset", settings["preset"],
            "-c:a", "aac",
            "-b:a", settings["audio_bitrate"],
            "-movflags", "+faststart",
            "-pix_fmt", "yuv420p",
        ]
        
        # Add scaling if needed
        if settings["max_height"]:
            # Scale to max height while preserving aspect ratio
            cmd.extend([
                "-vf", f"scale=-2:'min({settings['max_height']},ih)'"
            ])
        
        cmd.append(output_path)
        
        logger.info(
            "video_compress_starting",
            level=level,
            crf=settings["crf"],
            max_height=settings["max_height"],
        )
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=600,  # 10 minutes
        )
        
        if process.returncode != 0:
            raise RuntimeError(f"FFmpeg failed: {stderr.decode()[-500:]}")
        
        logger.info("video_compressed", output=output_path)
        
        return output_path


class ImageCompressor:
    """
    Compress images using Pillow/MozJPEG.
    
    Levels:
    - Light: Quality 85%, resize if >3000px
    - Medium: Quality 70%, resize to max 2048px
    - Hard: Quality 50%, resize to max 1500px
    """

    SETTINGS = {
        "light": {"quality": 85, "max_size": 3000},
        "medium": {"quality": 70, "max_size": 2048},
        "hard": {"quality": 50, "max_size": 1500},
    }

    @staticmethod
    async def compress(
        input_path: str,
        output_dir: str,
        level: CompressionLevel,
    ) -> str:
        """
        Compress image file.
        
        Returns:
            Path to compressed file
        """
        from PIL import Image
        
        settings = ImageCompressor.SETTINGS[level]
        
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}_compressed.jpg")
        
        def _compress():
            with Image.open(input_path) as img:
                # Convert to RGB if needed
                if img.mode in ["RGBA", "P"]:
                    img = img.convert("RGB")
                
                # Resize if needed
                width, height = img.size
                max_size = settings["max_size"]
                
                if width > max_size or height > max_size:
                    ratio = min(max_size / width, max_size / height)
                    new_size = (int(width * ratio), int(height * ratio))
                    img = img.resize(new_size, Image.Resampling.LANCZOS)
                    logger.info("image_resized", original=(width, height), new=new_size)
                
                # Save with quality
                img.save(
                    output_path,
                    "JPEG",
                    quality=settings["quality"],
                    optimize=True,
                )
        
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _compress)
        
        logger.info(
            "image_compressed",
            level=level,
            quality=settings["quality"],
            output=output_path,
        )
        
        return output_path


class PDFCompressor:
    """
    Compress PDFs using Ghostscript.
    
    Levels:
    - Light: /printer (300 dpi) - good for printing
    - Medium: /ebook (150 dpi) - best balance
    - Hard: /screen (72 dpi) - for screen only
    """

    SETTINGS = {
        "light": "/printer",
        "medium": "/ebook",
        "hard": "/screen",
    }

    @staticmethod
    async def compress(
        input_path: str,
        output_dir: str,
        level: CompressionLevel,
    ) -> str:
        """
        Compress PDF file.
        
        Returns:
            Path to compressed file
        """
        gs_setting = PDFCompressor.SETTINGS[level]
        
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}_compressed.pdf")
        
        cmd = [
            "gs",
            "-sDEVICE=pdfwrite",
            "-dCompatibilityLevel=1.4",
            f"-dPDFSETTINGS={gs_setting}",
            "-dNOPAUSE",
            "-dQUIET",
            "-dBATCH",
            f"-sOutputFile={output_path}",
            input_path,
        ]
        
        logger.info("pdf_compress_starting", level=level, setting=gs_setting)
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=300,  # 5 minutes
        )
        
        if process.returncode != 0:
            raise RuntimeError(f"Ghostscript failed: {stderr.decode()}")
        
        logger.info("pdf_compressed", output=output_path)
        
        return output_path


async def process_compression(
    input_path: str,
    output_dir: str,
    level: CompressionLevel,
) -> str:
    """
    Route to appropriate compressor based on file extension.
    
    Returns:
        Path to compressed file
    """
    ext = Path(input_path).suffix.lower()
    
    if ext in [".mp4", ".mov", ".avi", ".mkv", ".webm"]:
        return await VideoCompressor.compress(input_path, output_dir, level)
    
    elif ext in [".jpg", ".jpeg", ".png", ".webp"]:
        return await ImageCompressor.compress(input_path, output_dir, level)
    
    elif ext == ".pdf":
        return await PDFCompressor.compress(input_path, output_dir, level)
    
    else:
        raise ValueError(f"Unsupported format: {ext}")

