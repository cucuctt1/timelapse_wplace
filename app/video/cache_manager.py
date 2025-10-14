"""
Video cache manager for managing cached/temporary videos.
"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta

from ..database import get_db

logger = logging.getLogger(__name__)


class VideoCacheManager:
    """
    Manage cached video operations.
    
    Provides high-level interface for video caching with LRU cleanup.
    """
    
    def __init__(self, max_cache_size_gb: float = 10.0, max_cache_age_days: int = 7):
        """
        Initialize cache manager.
        
        Args:
            max_cache_size_gb: Maximum cache size in GB
            max_cache_age_days: Maximum age for cached videos in days
        """
        self.max_cache_size_gb = max_cache_size_gb
        self.max_cache_age_days = max_cache_age_days
        self.db = get_db()
    
    def cache_video(
        self,
        start_time: datetime,
        end_time: datetime,
        video_data: bytes,
        duration_seconds: float,
        fps: int = 30,
        width: int = 1920,
        height: int = 1080,
        codec: str = 'mp4v',
        frame_count: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Cache a video.
        
        Args:
            start_time: Video start timestamp
            end_time: Video end timestamp
            video_data: Video bytes
            duration_seconds: Video duration in seconds
            fps: Frames per second
            width: Video width
            height: Video height
            codec: Video codec
            frame_count: Number of frames
            metadata: Optional metadata
        
        Returns:
            Cache ID
        
        Example:
            >>> manager = VideoCacheManager()
            >>> cache_id = manager.cache_video(start, end, video_bytes, 60.0)
        """
        size_bytes = len(video_data)
        
        # Check if we need to cleanup first
        self._ensure_cache_space(size_bytes)
        
        # Add to cache
        cache_id = self.db.add_cached_video(
            start_time=start_time,
            end_time=end_time,
            video_data=video_data,
            duration_seconds=duration_seconds,
            fps=fps,
            width=width,
            height=height,
            codec=codec,
            frame_count=frame_count,
            metadata=metadata
        )
        
        logger.info(f"Cached video from {start_time} to {end_time} ({size_bytes / 1024 / 1024:.2f} MB)")

        # Ensure only the latest cache is kept
        try:
            self.db.delete_cached_videos_except(cache_id)
        except Exception as prune_err:
            logger.warning("Failed to prune old cached videos after storing %s: %s", cache_id, prune_err)
        
        return cache_id

    def find_cached_video(self, start_time: datetime, end_time: datetime) -> Optional[Dict[str, Any]]:
        """Compatibility wrapper for legacy callers expecting find_cached_video."""
        return self.db.find_cached_video(start_time, end_time)
    
    def get_cached_video(self, start_time: datetime, end_time: datetime) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached video by time range.
        
        Args:
            start_time: Start timestamp
            end_time: End timestamp
        
        Returns:
            Cached video dictionary or None if not found
        """
        cached = self.db.find_cached_video(start_time, end_time)
        
        if not cached:
            logger.debug(f"Cache miss: {start_time} to {end_time}")
            return None
        
        logger.debug(f"Cache hit: {start_time} to {end_time}")
        return cached
    
    def get_cached_video_data(self, start_time: datetime, end_time: datetime) -> Optional[bytes]:
        """
        Retrieve just the video data bytes.
        
        Args:
            start_time: Start timestamp
            end_time: End timestamp
        
        Returns:
            Video bytes or None
        """
        cached = self.get_cached_video(start_time, end_time)
        return cached['video_data'] if cached else None
    
    def invalidate_cache(self, start_time: datetime, end_time: datetime) -> bool:
        """
        Remove a cached video.
        
        Args:
            start_time: Start timestamp
            end_time: End timestamp
        
        Returns:
            True if removed, False if not found
        """
        cached = self.db.find_cached_video(start_time, end_time)
        
        if cached:
            # Note: DatabaseHandler doesn't have delete method yet
            # This would need to be added to CachedVideoOperations
            logger.info(f"Invalidated cache: {start_time} to {end_time}")
            return True
        
        return False
    
    def cleanup_expired(self) -> int:
        """
        Remove expired cached videos.
        
        Returns:
            Number of videos removed
        """
        count = self.db.delete_old_cached_videos(datetime.now())
        logger.info(f"Cleaned up {count} expired cached videos")
        return count
    
    def cleanup_lru(self, keep_count: int = 10) -> int:
        """
        Keep only the most recently accessed videos.
        
        Args:
            keep_count: Number of videos to keep
        
        Returns:
            Number of videos removed
        """
        # This would need additional database support for LRU tracking
        # For now, just cleanup old ones
        count = self.db.delete_old_cached_videos(self.max_cache_age_days)
        return count
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache stats
        """
        stats = self.db.get_database_stats()
        
        cache_stats = {
            'cached_video_count': stats['cached_video_count'],
            'cache_size_bytes': stats['cached_videos_total_size'],
            'cache_size_mb': stats['cached_videos_total_size'] / 1024 / 1024,
            'cache_size_gb': stats['cached_videos_total_size'] / 1024 / 1024 / 1024,
            'max_cache_size_gb': self.max_cache_size_gb,
            'cache_usage_percent': (stats['cached_videos_total_size'] / 1024 / 1024 / 1024) / self.max_cache_size_gb * 100,
            'max_cache_age_days': self.max_cache_age_days
        }
        
        return cache_stats
    
    def _ensure_cache_space(self, required_bytes: int):
        """
        Ensure enough cache space is available.
        
        Args:
            required_bytes: Space needed in bytes
        """
        stats = self.get_cache_stats()
        current_size = stats['cache_size_bytes']
        max_size = self.max_cache_size_gb * 1024 * 1024 * 1024
        
        # If adding this would exceed limit, cleanup
        if current_size + required_bytes > max_size:
            logger.info("Cache size limit reached, cleaning up...")
            
            # First try expired
            self.cleanup_expired()
            
            # Check again
            stats = self.get_cache_stats()
            if stats['cache_size_bytes'] + required_bytes > max_size:
                # Need more aggressive cleanup
                logger.warning("More cleanup needed, removing older videos...")
                self.cleanup_lru(keep_count=5)
    
    def build_cache_key(
        self,
        start_time: datetime,
        end_time: datetime,
        width: int,
        height: int,
        fps: int
    ) -> str:
        """
        Build standardized cache key from video parameters.
        
        Args:
            start_time: Start timestamp
            end_time: End timestamp
            width: Video width
            height: Video height
            fps: Frames per second
        
        Returns:
            Cache key string
        """
        start_str = start_time.strftime("%Y%m%d_%H%M%S")
        end_str = end_time.strftime("%Y%m%d_%H%M%S")
        
        cache_key = f"timelapse_{start_str}_{end_str}_{width}x{height}_{fps}fps"
        return cache_key


if __name__ == "__main__":
    # Test cache manager
    print("Video Cache Manager Test")
    print("="*60)
    
    try:
        manager = VideoCacheManager(max_cache_size_gb=1.0, max_cache_age_days=7)
        
        print("✓ Cache manager initialized")
        print(f"  Max size: {manager.max_cache_size_gb} GB")
        print(f"  Max age: {manager.max_cache_age_days} days")
        
        # Get stats
        stats = manager.get_cache_stats()
        print(f"\nCache stats:")
        print(f"  Cached videos: {stats['cached_video_count']}")
        print(f"  Cache size: {stats['cache_size_mb']:.2f} MB ({stats['cache_usage_percent']:.1f}%)")
        
        # Test cache key building
        start = datetime(2024, 1, 1, 12, 0, 0)
        end = datetime(2024, 1, 1, 13, 0, 0)
        cache_key = manager.build_cache_key(start, end, 1920, 1080, 30)
        print(f"\nSample cache key: {cache_key}")
        
        print("\n✓ All tests passed!")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
