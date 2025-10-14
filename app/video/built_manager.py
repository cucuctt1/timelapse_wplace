"""
Built video manager for managing final/permanent videos.
"""

import logging
from typing import Optional, Dict, Any, List
from datetime import datetime

from ..database import get_db
# Avoid circular import when cache manager depends on built manager
from .cache_manager import VideoCacheManager

logger = logging.getLogger(__name__)


class BuiltVideoManager:
    """
    Manage built/final video operations.
    
    Provides high-level interface for permanent video storage.
    """
    
    def __init__(self):
        """Initialize built video manager."""
        self.db = get_db()
        self.cache_mgr = VideoCacheManager()
    
    def save_built_video(
        self,
        name: str,
        video_data: bytes,
        start_time: datetime,
        end_time: datetime,
        duration_seconds: float,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        codec: str = 'h264',
        frame_count: Optional[int] = None,
        image_count: Optional[int] = None,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None
    ) -> int:
        """
        Save a built video permanently.
        
        Args:
            name: Video name
            video_data: Video bytes
            start_time: Start timestamp of video content
            end_time: End timestamp of video content
            duration_seconds: Video duration in seconds
            width: Video width
            height: Video height
            fps: Frames per second
            codec: Video codec
            frame_count: Number of frames
            image_count: Number of source images
            description: Optional description
            metadata: Optional metadata
            tags: Optional tags for categorization
        
        Returns:
            Video ID
        
        Example:
            >>> manager = BuiltVideoManager()
            >>> video_id = manager.save_built_video(
            ...     "January 2024 Timelapse",
            ...     video_bytes,
            ...     start_time,
            ...     end_time,
            ...     3600.0,
            ...     tags=["monthly", "2024"]
            ... )
        """
        size_bytes = len(video_data)
        
        # Prepare metadata
        full_metadata = metadata or {}
        
        if tags:
            full_metadata['tags'] = tags
        
        # Save to database
        video_id = self.db.add_built_video(
            name=name,
            video_data=video_data,
            start_time=start_time,
            end_time=end_time,
            duration_seconds=duration_seconds,
            width=width,
            height=height,
            fps=fps,
            codec=codec,
            frame_count=frame_count,
            image_count=image_count,
            description=description,
            metadata=full_metadata
        )
        
        logger.info(f"Saved built video: {name} ({size_bytes / 1024 / 1024:.2f} MB)")

        # Ensure only the most recent built video is stored
        try:
            self.db.delete_built_videos_except(video_id)
        except Exception as prune_err:
            logger.warning("Failed to prune old built videos after storing %s: %s", video_id, prune_err)

        # Ensure cached copy is updated without duplicate entries
        try:
            cache_entry = self.cache_mgr.find_cached_video(start_time, end_time)
            if cache_entry:
                self.cache_mgr.invalidate_cache(start_time, end_time)
            self.cache_mgr.cache_video(
                start_time=start_time,
                end_time=end_time,
                video_data=video_data,
                duration_seconds=duration_seconds,
                fps=fps,
                width=width,
                height=height,
                codec=codec,
                frame_count=frame_count,
                metadata={
                    'source': 'built_video_manager',
                    'built_video_id': video_id,
                    'tags': tags or []
                }
            )
        except Exception as cache_err:
            logger.warning(f"Failed to update cache with built video {video_id}: {cache_err}")
        
        return video_id
    
    def get_video(self, video_id: int) -> Optional[Dict[str, Any]]:
        """
        Get video by ID.
        
        Args:
            video_id: Video ID
        
        Returns:
            Video dictionary or None
        """
        return self.db.get_built_video(video_id)
    
    def get_video_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get video by name.
        
        Args:
            name: Video name
        
        Returns:
            Video dictionary or None
        """
        return self.db.get_built_video_by_name(name)
    
    def get_video_data(self, video_id: int) -> Optional[bytes]:
        """
        Get just the video data bytes.
        
        Args:
            video_id: Video ID
        
        Returns:
            Video bytes or None
        """
        video = self.get_video(video_id)
        return video['video_data'] if video else None
    
    def list_videos(
        self,
        limit: int = 50,
        offset: int = 0,
        order_by: str = 'created_at'
    ) -> List[Dict[str, Any]]:
        """
        List built videos.
        
        Args:
            limit: Maximum number of results
            offset: Offset for pagination
            order_by: Sort field ('created_at', 'name', 'size_bytes')
        
        Returns:
            List of video dictionaries
        """
        return self.db.list_built_videos(limit, offset, order_by)
    
    def list_videos_by_time_range(
        self,
        start_time: datetime,
        end_time: datetime
    ) -> List[Dict[str, Any]]:
        """
        List videos covering a specific time range.
        
        Args:
            start_time: Range start
            end_time: Range end
        
        Returns:
            List of video dictionaries
        """
        all_videos = self.list_videos(limit=1000)
        
        # Filter by time range
        matching = []
        for video in all_videos:
            video_start = video['start_time']
            video_end = video['end_time']
            
            # Check for overlap
            if video_start <= end_time and video_end >= start_time:
                matching.append(video)
        
        return matching
    
    def search_videos(self, query: str) -> List[Dict[str, Any]]:
        """
        Search videos by name or tags.
        
        Args:
            query: Search query
        
        Returns:
            List of matching videos
        """
        all_videos = self.list_videos(limit=1000)
        query_lower = query.lower()
        
        matching = []
        for video in all_videos:
            # Search in name
            if query_lower in video['name'].lower():
                matching.append(video)
                continue
            
            # Search in tags
            metadata = video.get('metadata', {})
            tags = metadata.get('tags', [])
            if any(query_lower in tag.lower() for tag in tags):
                matching.append(video)
        
        return matching
    
    def update_metadata(
        self,
        video_id: int,
        metadata: Dict[str, Any]
    ) -> bool:
        """
        Update video metadata.
        
        Args:
            video_id: Video ID
            metadata: New metadata (merged with existing)
        
        Returns:
            True if updated, False if not found
        """
        return self.db.update_built_video_metadata(video_id, metadata=metadata)
    
    def add_tags(self, video_id: int, tags: List[str]) -> bool:
        """
        Add tags to a video.
        
        Args:
            video_id: Video ID
            tags: Tags to add
        
        Returns:
            True if updated
        """
        video = self.get_video(video_id)
        if not video:
            return False
        
        metadata = video.get('metadata', {})
        existing_tags = set(metadata.get('tags', []))
        existing_tags.update(tags)
        
        metadata['tags'] = list(existing_tags)
        return self.update_metadata(video_id, metadata)
    
    def delete_video(self, video_id: int) -> bool:
        """
        Delete a built video.
        
        Args:
            video_id: Video ID
        
        Returns:
            True if deleted, False if not found
        """
        success = self.db.delete_built_video(video_id)
        
        if success:
            logger.info(f"Deleted video ID {video_id}")
        
        return success
    
    def get_storage_stats(self) -> Dict[str, Any]:
        """
        Get storage statistics for built videos.
        
        Returns:
            Dictionary with storage stats
        """
        stats = self.db.get_database_stats()
        
        storage_stats = {
            'video_count': stats['built_video_count'],
            'total_size_bytes': stats['built_videos_total_size'],
            'total_size_mb': stats['built_videos_total_size'] / 1024 / 1024,
            'total_size_gb': stats['built_videos_total_size'] / 1024 / 1024 / 1024,
            'average_size_mb': (stats['built_videos_total_size'] / stats['built_video_count'] / 1024 / 1024) 
                               if stats['built_video_count'] > 0 else 0
        }
        
        return storage_stats
    
    def export_video(self, video_id: int, output_path: str) -> bool:
        """
        Export video to file.
        
        Args:
            video_id: Video ID
            output_path: Path to save video file
        
        Returns:
            True if exported successfully
        """
        video_data = self.get_video_data(video_id)
        
        if not video_data:
            logger.error(f"Video {video_id} not found")
            return False
        
        try:
            with open(output_path, 'wb') as f:
                f.write(video_data)
            
            logger.info(f"Exported video {video_id} to {output_path}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to export video {video_id}: {e}")
            return False
    
    def import_video(
        self,
        name: str,
        file_path: str,
        start_time: datetime,
        end_time: datetime,
        duration_seconds: float,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Optional[int]:
        """
        Import video from file.
        
        Args:
            name: Video name
            file_path: Path to video file
            start_time: Start timestamp
            end_time: End timestamp
            duration_seconds: Video duration
            width: Video width
            height: Video height
            fps: Frames per second
            metadata: Optional metadata
        
        Returns:
            Video ID or None if failed
        """
        try:
            with open(file_path, 'rb') as f:
                video_data = f.read()
            
            video_id = self.save_built_video(
                name=name,
                video_data=video_data,
                start_time=start_time,
                end_time=end_time,
                duration_seconds=duration_seconds,
                width=width,
                height=height,
                fps=fps,
                metadata=metadata
            )
            
            logger.info(f"Imported video from {file_path}")
            return video_id
            
        except Exception as e:
            logger.error(f"Failed to import video from {file_path}: {e}")
            return None


if __name__ == "__main__":
    # Test built video manager
    print("Built Video Manager Test")
    print("="*60)
    
    try:
        manager = BuiltVideoManager()
        print("✓ Built video manager initialized")
        
        # Get stats
        stats = manager.get_storage_stats()
        print(f"\nStorage stats:")
        print(f"  Videos: {stats['video_count']}")
        print(f"  Total size: {stats['total_size_mb']:.2f} MB")
        if stats['video_count'] > 0:
            print(f"  Average size: {stats['average_size_mb']:.2f} MB")
        
        # List videos
        videos = manager.list_videos(limit=5)
        print(f"\nRecent videos: {len(videos)}")
        for video in videos:
            print(f"  - {video['name']} ({video['size_bytes'] / 1024 / 1024:.2f} MB)")
        
        print("\n✓ All tests passed!")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
