"""
Conversion handlers for different file types.
Uses FFmpeg, LibreOffice, and Pillow.
"""

import asyncio
import os
import tempfile
from pathlib import Path
from typing import Optional

from common import get_logger

logger = get_logger(__name__)


class ImageHandler:
    """Handle image conversions using Pillow."""

    SUPPORTED_FORMATS = {
        "to_png": "PNG",
        "to_jpg": "JPEG",
        "to_webp": "WEBP",
        "to_ico": "ICO",
        "to_pdf": "PDF",
    }

    @staticmethod
    async def convert(
        input_path: str,
        target_format: str,
        output_dir: str,
    ) -> str:
        """
        Convert image to target format.
        
        Returns:
            Path to converted file
        """
        from PIL import Image
        import pillow_heif
        
        # Register HEIF opener
        pillow_heif.register_heif_opener()
        
        output_format = ImageHandler.SUPPORTED_FORMATS.get(target_format)
        if not output_format:
            raise ValueError(f"Unsupported format: {target_format}")
        
        # Determine output extension
        ext_map = {
            "PNG": ".png",
            "JPEG": ".jpg",
            "WEBP": ".webp",
            "ICO": ".ico",
            "PDF": ".pdf",
        }
        ext = ext_map.get(output_format, ".png")
        
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}{ext}")
        
        def _convert():
            with Image.open(input_path) as img:
                # Convert to RGB if necessary (for JPEG/PDF)
                if output_format in ["JPEG", "PDF"] and img.mode in ["RGBA", "P"]:
                    img = img.convert("RGB")
                
                # Resize for ICO
                if output_format == "ICO":
                    img = img.resize((256, 256), Image.Resampling.LANCZOS)
                
                # Save with quality settings
                if output_format == "JPEG":
                    img.save(output_path, format=output_format, quality=95)
                elif output_format == "WEBP":
                    img.save(output_path, format=output_format, quality=90)
                else:
                    img.save(output_path, format=output_format)
        
        # Run in thread pool
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _convert)
        
        logger.info(
            "image_converted",
            input=input_path,
            output=output_path,
            format=output_format,
        )
        
        return output_path


class DocumentHandler:
    """Handle document conversions using LibreOffice."""

    @staticmethod
    async def convert_to_pdf(
        input_path: str,
        output_dir: str,
    ) -> str:
        """
        Convert document to PDF using LibreOffice.
        
        Returns:
            Path to converted PDF
        """
        # LibreOffice command
        cmd = [
            "soffice",
            "--headless",
            "--convert-to", "pdf",
            "--outdir", output_dir,
            input_path,
        ]
        
        logger.info("libreoffice_starting", cmd=" ".join(cmd))
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=120,  # 2 minutes timeout
        )
        
        if process.returncode != 0:
            logger.error(
                "libreoffice_failed",
                returncode=process.returncode,
                stderr=stderr.decode(),
            )
            raise RuntimeError(f"LibreOffice failed: {stderr.decode()}")
        
        # Find output file
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}.pdf")
        
        if not os.path.exists(output_path):
            raise FileNotFoundError(f"Output file not found: {output_path}")
        
        logger.info("document_converted", output=output_path)
        
        return output_path


class MediaHandler:
    """Handle audio/video conversions using FFmpeg."""

    @staticmethod
    async def convert_audio(
        input_path: str,
        target_format: str,
        output_dir: str,
    ) -> str:
        """
        Convert audio to target format.
        
        Returns:
            Path to converted file
        """
        format_map = {
            "to_mp3": ("mp3", ["-codec:a", "libmp3lame", "-q:a", "2"]),
            "to_wav": ("wav", ["-codec:a", "pcm_s16le"]),
            "to_ogg": ("ogg", ["-codec:a", "libvorbis", "-q:a", "6"]),
        }
        
        if target_format not in format_map:
            raise ValueError(f"Unsupported audio format: {target_format}")
        
        ext, codec_args = format_map[target_format]
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}.{ext}")
        
        cmd = [
            "ffmpeg",
            "-y",  # Overwrite
            "-i", input_path,
            *codec_args,
            output_path,
        ]
        
        logger.info("ffmpeg_audio_starting", target=target_format)
        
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
            logger.error("ffmpeg_audio_failed", stderr=stderr.decode()[-500:])
            raise RuntimeError(f"FFmpeg failed: {stderr.decode()[-500:]}")
        
        logger.info("audio_converted", output=output_path)
        
        return output_path

    @staticmethod
    async def extract_audio(
        input_path: str,
        output_dir: str,
    ) -> str:
        """
        Extract audio from video as MP3.
        
        Returns:
            Path to extracted audio
        """
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}_audio.mp3")
        
        cmd = [
            "ffmpeg",
            "-y",
            "-i", input_path,
            "-vn",  # No video
            "-codec:a", "libmp3lame",
            "-q:a", "2",
            output_path,
        ]
        
        logger.info("ffmpeg_extract_audio_starting")
        
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=300,
        )
        
        if process.returncode != 0:
            raise RuntimeError(f"FFmpeg failed: {stderr.decode()[-500:]}")
        
        logger.info("audio_extracted", output=output_path)
        
        return output_path

    @staticmethod
    async def convert_to_gif(
        input_path: str,
        output_dir: str,
        max_duration: int = 15,
    ) -> str:
        """
        Convert video to GIF.
        
        Returns:
            Path to GIF file
        """
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}.gif")
        
        # Two-pass GIF creation for better quality
        palette_path = os.path.join(output_dir, "palette.png")
        
        # Generate palette
        palette_cmd = [
            "ffmpeg",
            "-y",
            "-t", str(max_duration),
            "-i", input_path,
            "-vf", "fps=10,scale=480:-1:flags=lanczos,palettegen",
            palette_path,
        ]
        
        logger.info("ffmpeg_gif_palette_starting")
        
        process = await asyncio.create_subprocess_exec(
            *palette_cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        await asyncio.wait_for(process.communicate(), timeout=120)
        
        # Create GIF with palette
        gif_cmd = [
            "ffmpeg",
            "-y",
            "-t", str(max_duration),
            "-i", input_path,
            "-i", palette_path,
            "-lavfi", "fps=10,scale=480:-1:flags=lanczos[x];[x][1:v]paletteuse",
            output_path,
        ]
        
        process = await asyncio.create_subprocess_exec(
            *gif_cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        
        stdout, stderr = await asyncio.wait_for(
            process.communicate(),
            timeout=300,
        )
        
        if process.returncode != 0:
            raise RuntimeError(f"FFmpeg GIF failed: {stderr.decode()[-500:]}")
        
        # Cleanup palette
        if os.path.exists(palette_path):
            os.remove(palette_path)
        
        logger.info("gif_created", output=output_path)
        
        return output_path

    @staticmethod
    async def convert_to_mp4(
        input_path: str,
        output_dir: str,
    ) -> str:
        """
        Convert video to MP4 (H.264 + AAC).
        
        Returns:
            Path to MP4 file
        """
        input_name = Path(input_path).stem
        output_path = os.path.join(output_dir, f"{input_name}.mp4")
        
        cmd = [
            "ffmpeg",
            "-y",
            "-i", input_path,
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-pix_fmt", "yuv420p",
            output_path,
        ]
        
        logger.info("ffmpeg_mp4_starting")
        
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
            raise RuntimeError(f"FFmpeg MP4 failed: {stderr.decode()[-500:]}")
        
        logger.info("mp4_created", output=output_path)
        
        return output_path

