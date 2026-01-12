    async def _ensure_telegram_format(self, input_path: str) -> tuple[str, int]:
        """
        Convert video to Telegram-compatible format without heavy compression.
        This ensures correct aspect ratio for vertical videos (Reels/Shorts/TikTok).
        
        Uses fast encoding (-preset ultrafast) with minimal quality loss (-crf 23).
        Does NOT resize video - preserves original dimensions.
        """
        output_path = str(Path(input_path).parent / "telegram_ready.mp4")
        
        cmd = [
            "ffmpeg",
            "-i", input_path,
            "-c:v", "libx264",
            "-crf", "23",  # Better quality than compression (23 vs 28)
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p",  # CRITICAL for Telegram compatibility
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-y",
            "--",  # Explicit separator for dash-prefixed filenames
            output_path
        ]
        
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            
            await process.wait()
            
            if process.returncode != 0:
                # If conversion fails, return original
                logger.warning("format_conversion_failed", keeping_original=True)
                return input_path, Path(input_path).stat().st_size
            
            # Remove original
            Path(input_path).unlink()
            
            new_size = Path(output_path).stat().st_size
            logger.info("format_conversion_complete", new_size_mb=new_size / 1024**2)
            
            return output_path, new_size
            
        except Exception as e:
            logger.error("format_conversion_error", error=str(e))
            # Return original if conversion fails
            if Path(input_path).exists():
                return input_path, Path(input_path).stat().st_size
            raise
