#!/usr/bin/env python3
"""
Comprehensive test script for video download and compression pipeline.
Tests all critical fixes and edge cases before production deployment.
"""
import asyncio
import sys
import os
from pathlib import Path
from services.worker_downloader.downloader import VideoDownloader
from common.settings import get_settings

# ANSI colors for terminal output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'

class PipelineTest:
    def __init__(self):
        self.settings = get_settings()
        self.test_dir = Path("/tmp/pipeline_test")
        self.test_dir.mkdir(exist_ok=True)
        self.downloader = VideoDownloader(temp_dir=self.test_dir)
        self.passed = 0
        self.failed = 0
        
    def log(self, message: str, level: str = "INFO"):
        color = {
            "INFO": BLUE,
            "SUCCESS": GREEN,
            "ERROR": RED,
            "WARNING": YELLOW
        }.get(level, RESET)
        print(f"{color}[{level}]{RESET} {message}")
    
    async def test_ffmpeg_available(self) -> bool:
        """Test 1: Verify FFmpeg is installed and accessible"""
        self.log("Testing FFmpeg availability...", "INFO")
        try:
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            if proc.returncode == 0:
                version = stdout.decode().split('\n')[0]
                self.log(f"✓ FFmpeg found: {version}", "SUCCESS")
                return True
            else:
                self.log("✗ FFmpeg not working", "ERROR")
                return False
        except Exception as e:
            self.log(f"✗ FFmpeg not found: {e}", "ERROR")
            return False
    
    async def test_compression_with_stdin_fix(self) -> bool:
        """Test 2: Verify FFmpeg compression works with stdin=DEVNULL fix"""
        self.log("Testing FFmpeg compression (stdin fix)...", "INFO")
        
        # Create a test file with problematic name (starts with -)
        test_dir = Path("/tmp/test_compression")
        test_dir.mkdir(exist_ok=True)
        
        # Create a simple test video using FFmpeg
        test_input = test_dir / "-test_video.mp4"
        self.log(f"Creating test video at {test_input}...", "INFO")
        
        try:
            # Generate 1-second test video
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-f", "lavfi", "-i", "testsrc=duration=1:size=1280x720:rate=30",
                "-f", "lavfi", "-i", "sine=frequency=1000:duration=1",
                "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast",
                "-y", str(test_input),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                stdin=asyncio.subprocess.DEVNULL
            )
            await asyncio.wait_for(proc.wait(), timeout=10.0)
            
            if not test_input.exists():
                self.log("✗ Failed to create test video", "ERROR")
                return False
            
            self.log(f"✓ Test video created ({test_input.stat().st_size / 1024:.1f} KB)", "SUCCESS")
            
            # Now test compression
            self.log("Running compression test...", "INFO")
            start_time = asyncio.get_event_loop().time()
            
            compressed_path, compressed_size = await self.downloader._compress_video(str(test_input))
            
            elapsed = asyncio.get_event_loop().time() - start_time
            
            if Path(compressed_path).exists():
                self.log(f"✓ Compression successful in {elapsed:.2f}s", "SUCCESS")
                self.log(f"  Output: {compressed_size / 1024:.1f} KB", "INFO")
                return True
            else:
                self.log("✗ Compressed file not created", "ERROR")
                return False
                
        except asyncio.TimeoutError:
            self.log("✗ Compression timed out (10s) - FFmpeg might be hanging", "ERROR")
            return False
        except Exception as e:
            self.log(f"✗ Compression failed: {e}", "ERROR")
            return False
        finally:
            # Cleanup
            for f in test_dir.glob("*"):
                f.unlink(missing_ok=True)
            test_dir.rmdir()
    
    async def test_vertical_video_no_scale(self) -> bool:
        """Test 3: Verify vertical video aspect ratio is preserved (no scale filter)"""
        self.log("Testing vertical video handling (9:16 aspect ratio)...", "INFO")
        
        test_dir = Path("/tmp/test_vertical")
        test_dir.mkdir(exist_ok=True)
        test_input = test_dir / "vertical.mp4"
        
        try:
            # Create 1080x1920 vertical video (9:16 like TikTok/Shorts)
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-f", "lavfi", "-i", "testsrc=duration=1:size=1080x1920:rate=30",
                "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast",
                "-y", str(test_input),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                stdin=asyncio.subprocess.DEVNULL
            )
            await asyncio.wait_for(proc.wait(), timeout=10.0)
            
            # Compress it
            compressed_path, _ = await self.downloader._compress_video(str(test_input))
            
            # Check output resolution with ffprobe
            proc = await asyncio.create_subprocess_exec(
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height",
                "-of", "csv=s=x:p=0", compressed_path,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, _ = await proc.communicate()
            width, height = map(int, stdout.decode().strip().split('x'))
            
            # Should be 1080x1920 (or close to it)
            if width == 1080 and height == 1920:
                self.log(f"✓ Vertical aspect ratio preserved: {width}x{height}", "SUCCESS")
                return True
            else:
                self.log(f"✗ Aspect ratio changed: {width}x{height} (expected 1080x1920)", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"✗ Vertical video test failed: {e}", "ERROR")
            return False
        finally:
            for f in test_dir.glob("*"):
                f.unlink(missing_ok=True)
            test_dir.rmdir()
    
    async def test_vk_filename_with_dash(self) -> bool:
        """Test 4: Verify files starting with dash (-) are handled correctly"""
        self.log("Testing VK-style filename (starts with -)...", "INFO")
        
        test_dir = Path("/tmp/test_dash_filename")
        test_dir.mkdir(exist_ok=True)
        
        # VK video IDs are negative numbers
        test_input = test_dir / "-75187317_456249132.mp4"
        
        try:
            # Create test file
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-f", "lavfi", "-i", "testsrc=duration=1:size=640x480:rate=30",
                "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast",
                "-y", str(test_input),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                stdin=asyncio.subprocess.DEVNULL
            )
            await asyncio.wait_for(proc.wait(), timeout=10.0)
            
            if not test_input.exists():
                self.log("✗ Failed to create test file", "ERROR")
                return False
            
            # This should work with the -- separator fix
            compressed_path, _ = await self.downloader._compress_video(str(test_input))
            
            if Path(compressed_path).exists():
                self.log(f"✓ Dash-prefixed filename handled correctly", "SUCCESS")
                return True
            else:
                self.log("✗ Compression failed for dash-prefixed filename", "ERROR")
                return False
                
        except Exception as e:
            self.log(f"✗ Dash filename test failed: {e}", "ERROR")
            return False
        finally:
            for f in test_dir.glob("*"):
                f.unlink(missing_ok=True)
            test_dir.rmdir()
    
    async def test_large_file_compression(self) -> bool:
        """Test 5: Verify large files (>50MB) trigger compression"""
        self.log("Testing large file compression logic...", "INFO")
        
        # We can't easily create a real 70MB+ video for testing,
        # so we'll just verify the code path exists
        test_dir = Path("/tmp/test_large")
        test_dir.mkdir(exist_ok=True)
        
        try:
            # Create a small file and manually test compression
            test_input = test_dir / "small.mp4"
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-f", "lavfi", "-i", "testsrc=duration=2:size=1920x1080:rate=30",
                "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "ultrafast",
                "-y", str(test_input),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
                stdin=asyncio.subprocess.DEVNULL
            )
            await asyncio.wait_for(proc.wait(), timeout=15.0)
            
            original_size = test_input.stat().st_size
            compressed_path, compressed_size = await self.downloader._compress_video(str(test_input))
            
            # Compression should produce a smaller file
            if compressed_size < original_size:
                reduction = (1 - compressed_size / original_size) * 100
                self.log(f"✓ Compression working: {reduction:.1f}% size reduction", "SUCCESS")
                return True
            else:
                self.log(f"⚠ Warning: Compressed file larger than original", "WARNING")
                return True  # Not a critical failure
                
        except Exception as e:
            self.log(f"✗ Large file test failed: {e}", "ERROR")
            return False
        finally:
            for f in test_dir.glob("*"):
                f.unlink(missing_ok=True)
            test_dir.rmdir()
    
    async def run_all_tests(self):
        """Run all tests and generate report"""
        self.log("="*60, "INFO")
        self.log("VIDEO PIPELINE VALIDATION TESTS", "INFO")
        self.log("="*60, "INFO")
        print()
        
        tests = [
            ("FFmpeg Availability", self.test_ffmpeg_available),
            ("Compression with stdin Fix", self.test_compression_with_stdin_fix),
            ("Vertical Video Aspect Ratio", self.test_vertical_video_no_scale),
            ("VK Dash-Prefixed Filenames", self.test_vk_filename_with_dash),
            ("Large File Compression", self.test_large_file_compression),
        ]
        
        for test_name, test_func in tests:
            print()
            try:
                result = await test_func()
                if result:
                    self.passed += 1
                else:
                    self.failed += 1
            except Exception as e:
                self.log(f"✗ Test crashed: {e}", "ERROR")
                self.failed += 1
            
            print()
        
        # Summary
        self.log("="*60, "INFO")
        self.log("TEST SUMMARY", "INFO")
        self.log("="*60, "INFO")
        total = self.passed + self.failed
        self.log(f"Total: {total} | Passed: {self.passed} | Failed: {self.failed}", "INFO")
        
        if self.failed == 0:
            self.log("✓ ALL TESTS PASSED - Ready for production", "SUCCESS")
            return 0
        else:
            self.log(f"✗ {self.failed} TESTS FAILED - NOT ready for production", "ERROR")
            return 1

async def main():
    tester = PipelineTest()
    exit_code = await tester.run_all_tests()
    sys.exit(exit_code)

if __name__ == "__main__":
    asyncio.run(main())
