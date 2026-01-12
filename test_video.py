import asyncio
import os
from services.worker_downloader.downloader import VideoDownloader
import shutil

async def test():
    print("🚀 STARTING DIAGNOSTIC TEST...")
    url = "https://www.youtube.com/shorts/LWUEHg6ifSI"
    temp_dir = "/tmp/test_task"
    
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)
    
    dl = VideoDownloader(temp_dir)
    
    print(f"📥 Downloading {url}...")
    try:
        file_path, size = await dl.download(url)
        print(f"✅ Downloaded: {file_path}")
        print(f"📦 Size: {size / 1024 / 1024:.2f} MB")
        
        # Check Metadata with ffprobe
        print("\n🔍 ANALYZING FILE METADATA...")
        cmd = f"ffprobe -v error -select_streams v:0 -show_entries stream=width,height,codec_name,pix_fmt -of default=noprint_wrappers=1 {file_path}"
        process = await asyncio.create_subprocess_shell(
            cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        
        print("--- VIDEO INFO ---")
        print(stdout.decode())
        print("------------------")
        
        if "h264" in stdout.decode():
            print("✅ Codec is H.264 (Good for Telegram)")
        else:
            print("❌ Codec is NOT H.264 (Bad!)")
            
        if "yuv420p" in stdout.decode():
            print("✅ Pixel Format is yuv420p (Good for iPhone)")
        else:
            print("❌ Pixel Format is NOT yuv420p (May show black screen)")

    except Exception as e:
        print(f"❌ ERROR: {e}")
    finally:
        dl.cleanup()

if __name__ == "__main__":
    asyncio.run(test())







