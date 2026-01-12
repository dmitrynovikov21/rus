"""
Tests for Converter Worker.
Tests image and media conversion without requiring LibreOffice.
"""

import pytest
import asyncio
import tempfile
import os
from pathlib import Path


# === Test Image Conversion ===

@pytest.mark.asyncio
async def test_image_conversion_jpg_to_png():
    """Test JPG to PNG conversion using Pillow."""
    from PIL import Image
    
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test JPG
        input_path = Path(tmpdir) / "test.jpg"
        output_path = Path(tmpdir) / "test.png"
        
        # Create a simple red image
        img = Image.new("RGB", (100, 100), color="red")
        img.save(input_path, "JPEG")
        
        assert input_path.exists(), "Input file should exist"
        
        # Convert
        img = Image.open(input_path)
        img.save(output_path, "PNG")
        
        # Verify
        assert output_path.exists(), "Output file should exist"
        result = Image.open(output_path)
        assert result.format == "PNG"
        assert result.size == (100, 100)
        
        print(f"✅ JPG→PNG: {input_path.stat().st_size}B → {output_path.stat().st_size}B")


@pytest.mark.asyncio
async def test_image_conversion_png_to_webp():
    """Test PNG to WebP conversion."""
    from PIL import Image
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "test.png"
        output_path = Path(tmpdir) / "test.webp"
        
        # Create test PNG with transparency
        img = Image.new("RGBA", (200, 200), color=(0, 255, 0, 128))
        img.save(input_path, "PNG")
        
        # Convert
        img = Image.open(input_path)
        img.save(output_path, "WEBP", quality=85)
        
        # Verify
        assert output_path.exists()
        result = Image.open(output_path)
        assert result.format == "WEBP"
        
        print(f"✅ PNG→WebP: {input_path.stat().st_size}B → {output_path.stat().st_size}B")


@pytest.mark.asyncio
async def test_image_resize():
    """Test image resizing for large images."""
    from PIL import Image
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "large.jpg"
        output_path = Path(tmpdir) / "resized.jpg"
        
        # Create large image (3000x3000)
        img = Image.new("RGB", (3000, 3000), color="blue")
        img.save(input_path, "JPEG")
        
        # Resize to max 2048px
        img = Image.open(input_path)
        max_size = 2048
        
        if img.width > max_size or img.height > max_size:
            ratio = min(max_size / img.width, max_size / img.height)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
        
        img.save(output_path, "JPEG", quality=85)
        
        # Verify
        result = Image.open(output_path)
        assert result.width <= max_size
        assert result.height <= max_size
        
        print(f"✅ Resize: 3000x3000 → {result.width}x{result.height}")


# === Test Media Conversion (FFmpeg) ===

@pytest.mark.asyncio
async def test_audio_extraction_from_video():
    """Test extracting audio from video using FFmpeg."""
    import subprocess
    import shutil
    
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg not installed")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test video with audio
        input_path = Path(tmpdir) / "test.mp4"
        output_path = Path(tmpdir) / "audio.mp3"
        
        # Generate test video (1 second, 320x240, with sine wave audio)
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=duration=1:size=320x240:rate=30",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:v", "libx264", "-c:a", "aac",
            "-shortest", str(input_path)
        ]
        result = subprocess.run(cmd, capture_output=True)
        
        if not input_path.exists():
            pytest.skip("Could not create test video")
        
        # Extract audio
        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_path),
            "-vn", "-acodec", "libmp3lame",
            "-q:a", "2",
            str(output_path)
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        
        # Verify
        assert output_path.exists()
        assert output_path.stat().st_size > 0
        
        print(f"✅ Extract Audio: {input_path.stat().st_size}B → {output_path.stat().st_size}B")


@pytest.mark.asyncio
async def test_video_to_gif():
    """Test video to GIF conversion."""
    import subprocess
    import shutil
    
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg not installed")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "test.mp4"
        output_path = Path(tmpdir) / "output.gif"
        
        # Generate test video
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=duration=1:size=320x240:rate=10",
            "-c:v", "libx264",
            str(input_path)
        ]
        subprocess.run(cmd, capture_output=True)
        
        if not input_path.exists():
            pytest.skip("Could not create test video")
        
        # Convert to GIF
        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_path),
            "-vf", "fps=10,scale=320:-1:flags=lanczos",
            str(output_path)
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        
        # Verify
        assert output_path.exists()
        assert output_path.stat().st_size > 0
        
        print(f"✅ Video→GIF: {input_path.stat().st_size}B → {output_path.stat().st_size}B")


# === Test Conversion Handler Logic ===

def test_detect_file_category():
    """Test file category detection by extension."""
    
    IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif", ".bmp"}
    DOCUMENT_EXTENSIONS = {".docx", ".xlsx", ".pptx", ".txt", ".pdf"}
    AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}
    VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
    
    def get_category(filename: str) -> str:
        ext = Path(filename).suffix.lower()
        if ext in IMAGE_EXTENSIONS:
            return "image"
        elif ext in DOCUMENT_EXTENSIONS:
            return "document"
        elif ext in AUDIO_EXTENSIONS:
            return "audio"
        elif ext in VIDEO_EXTENSIONS:
            return "video"
        return "unknown"
    
    # Test cases
    assert get_category("photo.jpg") == "image"
    assert get_category("photo.JPEG") == "image"
    assert get_category("image.png") == "image"
    assert get_category("photo.heic") == "image"
    
    assert get_category("document.docx") == "document"
    assert get_category("spreadsheet.xlsx") == "document"
    
    assert get_category("song.mp3") == "audio"
    assert get_category("voice.ogg") == "audio"
    
    assert get_category("video.mp4") == "video"
    assert get_category("movie.mov") == "video"
    
    assert get_category("random.xyz") == "unknown"
    
    print("✅ File category detection works correctly")


def test_conversion_options_by_category():
    """Test that correct conversion options are returned for each category."""
    
    def get_conversion_options(category: str) -> list[str]:
        options = {
            "image": ["PNG", "JPG", "WEBP", "PDF", "ICO"],
            "document": ["PDF"],
            "audio": ["MP3", "WAV"],
            "video": ["MP3 (audio)", "GIF", "MP4"],
        }
        return options.get(category, [])
    
    assert "PNG" in get_conversion_options("image")
    assert "JPG" in get_conversion_options("image")
    assert "PDF" in get_conversion_options("document")
    assert "MP3" in get_conversion_options("audio")
    assert "GIF" in get_conversion_options("video")
    
    print("✅ Conversion options are correct")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

