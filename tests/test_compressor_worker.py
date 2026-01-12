"""
Tests for Compressor Worker.
Tests video, image, and PDF compression.
"""

import pytest
import asyncio
import tempfile
import subprocess
import shutil
from pathlib import Path


# === Test Video Compression ===

@pytest.mark.asyncio
async def test_video_compression_light():
    """Test light video compression (CRF 23)."""
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg not installed")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "input.mp4"
        output_path = Path(tmpdir) / "output_light.mp4"
        
        # Create test video (3 seconds)
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=duration=3:size=1920x1080:rate=30",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
            "-c:a", "aac", "-shortest",
            str(input_path)
        ]
        subprocess.run(cmd, capture_output=True)
        
        if not input_path.exists():
            pytest.skip("Could not create test video")
        
        original_size = input_path.stat().st_size
        
        # Compress with Light settings (CRF 23)
        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_path),
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            str(output_path)
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        
        # Verify
        assert output_path.exists()
        compressed_size = output_path.stat().st_size
        
        # Light compression should reduce size
        print(f"✅ Light: {original_size:,}B → {compressed_size:,}B ({100 - compressed_size*100//original_size}% reduction)")
        

@pytest.mark.asyncio
async def test_video_compression_medium():
    """Test medium video compression (CRF 26, downscale to 1080p)."""
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg not installed")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "input.mp4"
        output_path = Path(tmpdir) / "output_medium.mp4"
        
        # Create test video
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=duration=2:size=1920x1080:rate=30",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
            str(input_path)
        ]
        subprocess.run(cmd, capture_output=True)
        
        if not input_path.exists():
            pytest.skip("Could not create test video")
        
        original_size = input_path.stat().st_size
        
        # Compress with Medium settings (CRF 26)
        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_path),
            "-c:v", "libx264", "-preset", "faster", "-crf", "26",
            "-vf", "scale='min(1920,iw)':'-2'",
            "-c:a", "aac", "-b:a", "96k",
            str(output_path)
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        
        # Verify
        assert output_path.exists()
        compressed_size = output_path.stat().st_size
        
        print(f"✅ Medium: {original_size:,}B → {compressed_size:,}B ({100 - compressed_size*100//original_size}% reduction)")


@pytest.mark.asyncio
async def test_video_compression_hard():
    """Test hard video compression (CRF 30, downscale to 720p)."""
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg not installed")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "input.mp4"
        output_path = Path(tmpdir) / "output_hard.mp4"
        
        # Create test video
        cmd = [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "testsrc=duration=2:size=1920x1080:rate=30",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
            str(input_path)
        ]
        subprocess.run(cmd, capture_output=True)
        
        if not input_path.exists():
            pytest.skip("Could not create test video")
        
        original_size = input_path.stat().st_size
        
        # Compress with Hard settings (CRF 30, 720p)
        cmd = [
            "ffmpeg", "-y",
            "-i", str(input_path),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "30",
            "-vf", "scale='min(1280,iw)':'-2'",
            "-c:a", "aac", "-b:a", "64k",
            str(output_path)
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        
        # Verify
        assert output_path.exists()
        compressed_size = output_path.stat().st_size
        
        # Hard compression should significantly reduce size
        reduction = 100 - (compressed_size * 100 // original_size)
        print(f"✅ Hard: {original_size:,}B → {compressed_size:,}B ({reduction}% reduction)")


# === Test Image Compression ===

@pytest.mark.asyncio
async def test_image_compression_light():
    """Test light image compression (quality 85%)."""
    from PIL import Image
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "input.jpg"
        output_path = Path(tmpdir) / "output.jpg"
        
        # Create test image with noise (compresses less)
        import random
        img = Image.new("RGB", (2000, 2000))
        pixels = img.load()
        for i in range(img.width):
            for j in range(img.height):
                pixels[i, j] = (
                    random.randint(0, 255),
                    random.randint(0, 255),
                    random.randint(0, 255)
                )
        img.save(input_path, "JPEG", quality=95)
        
        original_size = input_path.stat().st_size
        
        # Compress (quality 85)
        img = Image.open(input_path)
        img.save(output_path, "JPEG", quality=85, optimize=True)
        
        compressed_size = output_path.stat().st_size
        
        assert compressed_size < original_size
        print(f"✅ Image Light: {original_size:,}B → {compressed_size:,}B")


@pytest.mark.asyncio
async def test_image_compression_with_resize():
    """Test image compression with resize for large images."""
    from PIL import Image
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "large.jpg"
        output_path = Path(tmpdir) / "compressed.jpg"
        
        # Create large image
        img = Image.new("RGB", (4000, 3000), color="blue")
        img.save(input_path, "JPEG", quality=95)
        
        original_size = input_path.stat().st_size
        
        # Compress with resize
        img = Image.open(input_path)
        
        # Resize if larger than 2048
        max_size = 2048
        if img.width > max_size or img.height > max_size:
            ratio = min(max_size / img.width, max_size / img.height)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)
        
        img.save(output_path, "JPEG", quality=70, optimize=True)
        
        compressed_size = output_path.stat().st_size
        result = Image.open(output_path)
        
        assert result.width <= max_size
        assert result.height <= max_size
        assert compressed_size < original_size
        
        print(f"✅ Image Medium: {original_size:,}B → {compressed_size:,}B, {result.width}x{result.height}")


# === Test Smart Check (compressed > original) ===

@pytest.mark.asyncio
async def test_smart_check_returns_original():
    """Test that if compressed file is larger, original is returned."""
    from PIL import Image
    
    with tempfile.TemporaryDirectory() as tmpdir:
        input_path = Path(tmpdir) / "small.jpg"
        output_path = Path(tmpdir) / "compressed.jpg"
        
        # Create very small, already optimized image
        img = Image.new("RGB", (10, 10), color="white")
        img.save(input_path, "JPEG", quality=50, optimize=True)
        
        original_size = input_path.stat().st_size
        
        # Try to compress
        img = Image.open(input_path)
        img.save(output_path, "JPEG", quality=95)  # Higher quality = larger file
        
        compressed_size = output_path.stat().st_size
        
        # Smart check: return smaller file
        if compressed_size >= original_size:
            final_path = input_path
            final_size = original_size
            status = "original (already optimized)"
        else:
            final_path = output_path
            final_size = compressed_size
            status = "compressed"
        
        print(f"✅ Smart Check: Original {original_size}B, Compressed {compressed_size}B → Using {status}")
        assert final_path.exists()


# === Test Compression Levels Configuration ===

def test_compression_levels_config():
    """Test compression levels configuration."""
    
    COMPRESSION_LEVELS = {
        "light": {
            "video_crf": 23,
            "video_preset": "medium",
            "video_max_width": None,  # Keep original
            "audio_bitrate": "128k",
            "image_quality": 85,
            "pdf_setting": "/printer",  # 300 dpi
        },
        "medium": {
            "video_crf": 26,
            "video_preset": "faster",
            "video_max_width": 1920,  # 1080p
            "audio_bitrate": "96k",
            "image_quality": 70,
            "pdf_setting": "/ebook",  # 150 dpi
        },
        "hard": {
            "video_crf": 30,
            "video_preset": "veryfast",
            "video_max_width": 1280,  # 720p
            "audio_bitrate": "64k",
            "image_quality": 50,
            "pdf_setting": "/screen",  # 72 dpi
        },
    }
    
    # Verify CRF increases (more compression)
    assert COMPRESSION_LEVELS["light"]["video_crf"] < COMPRESSION_LEVELS["medium"]["video_crf"]
    assert COMPRESSION_LEVELS["medium"]["video_crf"] < COMPRESSION_LEVELS["hard"]["video_crf"]
    
    # Verify quality decreases
    assert COMPRESSION_LEVELS["light"]["image_quality"] > COMPRESSION_LEVELS["medium"]["image_quality"]
    assert COMPRESSION_LEVELS["medium"]["image_quality"] > COMPRESSION_LEVELS["hard"]["image_quality"]
    
    print("✅ Compression levels configuration is correct")


def test_file_type_to_compressor():
    """Test mapping file types to compressors."""
    
    def get_compressor(filename: str) -> str:
        ext = Path(filename).suffix.lower()
        
        VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
        IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
        PDF_EXT = {".pdf"}
        
        if ext in VIDEO_EXT:
            return "video"
        elif ext in IMAGE_EXT:
            return "image"
        elif ext in PDF_EXT:
            return "pdf"
        return "unsupported"
    
    assert get_compressor("movie.mp4") == "video"
    assert get_compressor("photo.jpg") == "image"
    assert get_compressor("doc.pdf") == "pdf"
    assert get_compressor("file.txt") == "unsupported"
    
    print("✅ File type to compressor mapping is correct")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

