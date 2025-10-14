"""
Video package for timelapse application.

This package handles video building, caching, and management operations.

Usage:
    from app.video import VideoBuilder, VideoCacheManager
    
    # Build a video
    builder = VideoBuilder()
    video_data = builder.build_from_images(images, fps=30)
    
    # Manage video cache
    cache_mgr = VideoCacheManager()
    cache_mgr.cache_video(start_time, end_time, video_data)
"""

from .builder import VideoBuilder
from .cache_manager import VideoCacheManager
from .built_manager import BuiltVideoManager

__all__ = [
    'VideoBuilder',
    'VideoCacheManager',
    'BuiltVideoManager',
]

__version__ = '1.0.0'
