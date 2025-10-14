"""
Cache video job - automatically builds cache videos every N frames.
"""

import logging
from typing import Optional, Dict, Any, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class CacheVideoJob:
    """
    Automated job to build cache videos from recent frames.
    
    Features:
    - Monitors database for new frames
    - Builds cache video every N frames
    - Compresses video to maintain small size
    - Updates cache automatically
    """
    
    def __init__(
        self,
        db_handler,
        video_builder,
        cache_manager,
        frames_per_cache: int = 100,
        video_fps: int = 30,
    video_width: Optional[int] = None,
    video_height: Optional[int] = None,
        video_codec: str = 'mp4v',
        compression_quality: int = 23  # CRF value for video compression
    ):
        """
        Initialize cache video job.
        
        Args:
            db_handler: DatabaseHandler instance
            video_builder: VideoBuilder instance
            cache_manager: VideoCacheManager instance
            frames_per_cache: Build cache video every N frames
            video_fps: Video FPS
            video_width: Video width (None = match source)
            video_height: Video height (None = match source)
            video_codec: Video codec
            compression_quality: Video compression quality (lower = better, 18-28 recommended)
        """
        self.db = db_handler
        self.builder = video_builder
        self.cache_mgr = cache_manager
        self.frames_per_cache = frames_per_cache
        self.video_fps = video_fps
        self.video_width = self._clean_dimension(video_width)
        self.video_height = self._clean_dimension(video_height)
        self.video_codec = video_codec
        self.compression_quality = compression_quality
        self.last_processed_count = 0
        self.cache_builds = 0
        self._last_output_resolution: Optional[Tuple[int, int]] = None
        
        resolution_desc = (
            f"{self.video_width}x{self.video_height}"
            if self.video_width and self.video_height
            else "auto (source resolution)"
        )
        logger.info(
            f"CacheVideoJob initialized: frames_per_cache={frames_per_cache}, "
            f"fps={video_fps}, resolution={resolution_desc}"
        )

    @staticmethod
    def _clean_dimension(value: Optional[int]) -> Optional[int]:
        return value if isinstance(value, int) and value > 0 else None
    
    def should_build_cache(self) -> bool:
        """
        Check if we should build a new cache video.
        
        Returns:
            True if cache should be built
        """
        # Get current image count
        current_count = self.db.get_image_count()
        
        # Check if we have enough new frames
        new_frames = current_count - self.last_processed_count

        should_build = False
        trigger_reason: Optional[str] = None

        if new_frames >= self.frames_per_cache:
            should_build = True
            trigger_reason = (
                f"{new_frames} new frames reached threshold {self.frames_per_cache}"
            )
        else:
            try:
                cached_count = self.db.get_cached_video_count()
            except AttributeError:
                cached_count = 0

            if cached_count == 0 and current_count > 0 and new_frames > 0:
                should_build = True
                trigger_reason = (
                    "no existing cache and initial frames available"
                )
        
        if should_build:
            if trigger_reason is None:
                trigger_reason = "manual trigger"
            logger.info("Cache build triggered (%s)", trigger_reason)
        
        return should_build
    
    def build_cache_video(self) -> Optional[int]:
        """
        Build a cache video from recent frames.
        
        Returns:
            Cache ID if successful, None otherwise
        """
        try:
            # Get images since last processed
            current_count = self.db.get_image_count()
            
            # Get recent images
            images = self.db.get_latest_images(count=self.frames_per_cache)
            
            if not images:
                logger.warning("No images to build cache video")
                return None
            
            # Reverse to get chronological order
            images = list(reversed(images))
            
            logger.info(f"Building cache video from {len(images)} images...")
            
            # Get time range
            start_time = images[0]['timestamp']
            end_time = images[-1]['timestamp']
            
            # Prepare image data for video builder
            image_data = []
            for img in images:
                # Use compressed data if available, otherwise original
                data = img.get('compressed_data') or img.get('data')
                if isinstance(data, memoryview):
                    data = data.tobytes()
                if data:
                    image_data.append({
                        'data': data,
                        'timestamp': img['timestamp']
                    })
            
            if not image_data:
                logger.warning("No valid image data available to build cache video; skipping")
                return None

            # Build video
            video_bytes, metadata = self.builder.build_from_images(
                images=image_data,
                width=self.video_width,
                height=self.video_height
            )

            frame_count = metadata.get('frame_count', 0)
            if frame_count <= 0:
                logger.warning("Video builder returned zero frames; skipping cache video")
                return None

            if not video_bytes:
                logger.warning("Video builder produced empty output; skipping cache video")
                return None

            output_width = metadata.get('width') or self.video_width
            output_height = metadata.get('height') or self.video_height

            if not output_width or not output_height:
                raise ValueError("Video builder did not return output dimensions")

            self._last_output_resolution = (output_width, output_height)
            
            # Compress video to reduce size
            compressed_video = self._compress_video(video_bytes)

            if not compressed_video:
                logger.warning("Compressed cache video is empty; skipping cache storage")
                return None

            compression_ratio = None
            if len(compressed_video) > 0:
                compression_ratio = len(video_bytes) / len(compressed_video)
            
            # Cache the video
            cache_metadata = {
                'source': 'cache_job',
                'original_size': len(video_bytes),
                'compressed_size': len(compressed_video),
                'image_count': len(images),
                'quality': self.compression_quality,
                'output_resolution': f"{output_width}x{output_height}"
            }

            if compression_ratio is not None:
                cache_metadata['compression_ratio'] = compression_ratio

            cache_id = self.cache_mgr.cache_video(
                start_time=start_time,
                end_time=end_time,
                video_data=compressed_video,
                duration_seconds=metadata['duration_seconds'],
                fps=self.video_fps,
                width=output_width,
                height=output_height,
                codec=self.video_codec,
                frame_count=metadata['frame_count'],
                metadata=cache_metadata
            )
            
            self.last_processed_count = current_count
            self.cache_builds += 1
            
            logger.info(
                f"Cache video built: ID={cache_id}, "
                f"size={len(compressed_video)/1024/1024:.2f}MB, "
                f"frames={frame_count}, "
                f"duration={metadata['duration_seconds']:.1f}s, "
                f"resolution={output_width}x{output_height}"
            )
            
            return cache_id
            
        except Exception as e:
            logger.error(f"Failed to build cache video: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _compress_video(self, video_bytes: bytes) -> bytes:
        """
        Compress video to reduce size while maintaining quality.
        
        Args:
            video_bytes: Original video bytes
        
        Returns:
            Compressed video bytes
        """
        # For now, return as-is
        # In production, you could re-encode with ffmpeg at lower bitrate
        # Example: ffmpeg -i input.mp4 -crf 23 -preset medium output.mp4
        
        # TODO: Implement ffmpeg-based compression if needed
        return video_bytes
    
    def run_check(self) -> bool:
        """
        Check and build cache if needed.
        
        Returns:
            True if cache was built, False otherwise
        """
        if self.should_build_cache():
            cache_id = self.build_cache_video()
            return cache_id is not None
        return False
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get cache job statistics.
        
        Returns:
            Dictionary with stats
        """
        current_count = self.db.get_image_count()
        frames_until_next = self.frames_per_cache - (current_count - self.last_processed_count)
        
        return {
            'cache_builds': self.cache_builds,
            'last_processed_count': self.last_processed_count,
            'current_image_count': current_count,
            'frames_until_next_cache': max(0, frames_until_next),
            'frames_per_cache': self.frames_per_cache,
            'video_fps': self.video_fps,
            'video_resolution': self._format_resolution(),
            'configured_resolution': self._format_configured_resolution()
        }

    def _format_configured_resolution(self) -> str:
        if self.video_width and self.video_height:
            return f"{self.video_width}x{self.video_height}"
        return "auto"

    def _format_resolution(self) -> str:
        if self.video_width and self.video_height:
            return f"{self.video_width}x{self.video_height}"
        if self._last_output_resolution:
            width, height = self._last_output_resolution
            return f"{width}x{height} (auto)"
        return "auto"


if __name__ == "__main__":
    # Test cache video job
    from app.database import DatabaseHandler
    from app.video import VideoBuilder, VideoCacheManager
    
    print("="*60)
    print("CACHE VIDEO JOB TEST")
    print("="*60)
    
    try:
        db = DatabaseHandler()
        builder = VideoBuilder(fps=30)
        cache_mgr = VideoCacheManager()
        
        job = CacheVideoJob(
            db_handler=db,
            video_builder=builder,
            cache_manager=cache_mgr,
            frames_per_cache=10,  # Low threshold for testing
            video_fps=30
        )
        
        print(f"✓ CacheVideoJob created")
        print(f"  Frames per cache: {job.frames_per_cache}")
        print(f"  FPS: {job.video_fps}")
        
        # Get stats
        stats = job.get_stats()
        print(f"\nStats:")
        print(f"  Current images: {stats['current_image_count']}")
        print(f"  Frames until next: {stats['frames_until_next_cache']}")
        
        # Check if should build
        should_build = job.should_build_cache()
        print(f"\nShould build cache: {should_build}")
        
        if should_build:
            print("\nBuilding cache video...")
            success = job.run_check()
            if success:
                print("✓ Cache video built!")
            else:
                print("✗ Cache build failed")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
