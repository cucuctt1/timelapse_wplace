"""
Cached video database operations.
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from psycopg.rows import dict_row

from .connection import DatabaseConnection, get_db_connection

logger = logging.getLogger(__name__)


class CachedVideoOperations:
    """Database operations for cached videos."""
    
    def __init__(self, db_conn: DatabaseConnection = None):
        """
        Initialize cached video operations.
        
        Args:
            db_conn: Optional DatabaseConnection instance
        """
        self.db_conn = db_conn or get_db_connection()

    @staticmethod
    def _normalize_cached_video(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Return cached video rows as plain dicts with byte payloads."""
        if record is None:
            return None

        if not isinstance(record, dict):
            record = dict(record)

        video_data = record.get('video_data')
        if isinstance(video_data, memoryview):
            record['video_data'] = video_data.tobytes()

        return record
    
    def add_cached_video(
        self,
        video_data: bytes,
        start_time: datetime,
        end_time: datetime,
        duration_seconds: float,
        width: int,
        height: int,
        fps: int = 30,
        codec: str = "h264",
        frame_count: Optional[int] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Add a cached video segment to the database.
        
        Args:
            video_data: Video file bytes
            start_time: Start timestamp
            end_time: End timestamp
            duration_seconds: Video duration
            width: Video width
            height: Video height
            fps: Frames per second
            codec: Video codec
            frame_count: Number of frames
            metadata: Optional metadata
        
        Returns:
            ID of cached video
        """
        sql = """
        INSERT INTO cached_videos (
            start_time, end_time, video_data, duration_seconds,
            fps, width, height, codec, file_size, frame_count, metadata
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """
        
        from psycopg.types.json import Jsonb
        
        file_size = len(video_data)
        metadata = metadata or {}
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (
                    start_time, end_time, video_data, duration_seconds,
                    fps, width, height, codec, file_size, frame_count, Jsonb(metadata)
                ))
                video_id = cur.fetchone()[0]
        
        logger.info(f"Added cached video {video_id} ({duration_seconds}s, {file_size} bytes)")
        return video_id
    
    def get_cached_video(self, video_id: int) -> Optional[Dict[str, Any]]:
        """
        Get cached video by ID and update last_accessed timestamp.
        
        Args:
            video_id: Cached video ID
        
        Returns:
            Dictionary with video data and metadata
        """
        sql = """
        UPDATE cached_videos
        SET last_accessed = NOW()
        WHERE id = %s
        RETURNING 
            id, start_time, end_time, video_data, duration_seconds,
            fps, width, height, codec, file_size, frame_count, metadata,
            created_at, last_accessed
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (video_id,))
                return self._normalize_cached_video(cur.fetchone())
    
    def find_cached_video(
        self,
        start_time: datetime,
        end_time: datetime
    ) -> Optional[Dict[str, Any]]:
        """
        Find cached video matching the time range.
        
        Args:
            start_time: Start timestamp
            end_time: End timestamp
        
        Returns:
            Cached video dict or None
        """
        sql = """
        SELECT 
            id, start_time, end_time, video_data, duration_seconds,
            fps, width, height, codec, file_size, frame_count, metadata,
            created_at, last_accessed
        FROM cached_videos
        WHERE start_time = %s AND end_time = %s
        LIMIT 1
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (start_time, end_time))
                result = cur.fetchone()
                
                if result:
                    # Update last accessed
                    cur.execute(
                        "UPDATE cached_videos SET last_accessed = NOW() WHERE id = %s",
                        (result['id'],)
                    )
                
                return self._normalize_cached_video(result)
    
    def delete_old_cached_videos(self, days: int = 7) -> int:
        """
        Delete cached videos not accessed in specified days.
        
        Args:
            days: Days since last access
        
        Returns:
            Number of deleted videos
        """
        sql = """
        DELETE FROM cached_videos
        WHERE last_accessed < NOW() - INTERVAL '%s days'
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (days,))
                deleted_count = cur.rowcount
        
        logger.info(f"Deleted {deleted_count} cached videos older than {days} days")
        return deleted_count

    def delete_all_except(self, keep_id: int) -> int:
        """Delete all cached videos except the specified ID."""
        sql = "DELETE FROM cached_videos WHERE id <> %s"

        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (keep_id,))
                deleted_count = cur.rowcount

        if deleted_count:
            logger.info("Pruned %d cached videos, keeping id=%s", deleted_count, keep_id)
        return deleted_count
    
    def get_cached_video_count(self) -> int:
        """Get total number of cached videos."""
        sql = "SELECT COUNT(*) FROM cached_videos"
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchone()[0]
    
    def get_cached_videos_total_size(self) -> int:
        """Get total size of all cached videos in bytes."""
        sql = "SELECT COALESCE(SUM(file_size), 0) FROM cached_videos"
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchone()[0]
    
    def list_cached_videos(
        self,
        limit: int = 50,
        offset: int = 0,
        order_by: str = 'created_at'
    ) -> List[Dict[str, Any]]:
        """
        List cached videos.
        
        Args:
            limit: Maximum number of results
            offset: Offset for pagination
            order_by: Sort field ('created_at', 'start_time', 'file_size')
        
        Returns:
            List of cached video dictionaries
        """
        # Validate order_by to prevent SQL injection
        valid_orders = ['created_at', 'start_time', 'file_size', 'last_accessed']
        if order_by not in valid_orders:
            order_by = 'created_at'
        
        sql = f"""
        SELECT 
            id, start_time, end_time, video_data, duration_seconds,
            fps, width, height, codec, file_size, frame_count, metadata,
            created_at, last_accessed
        FROM cached_videos
        ORDER BY {order_by} DESC
        LIMIT %s OFFSET %s
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (limit, offset))
                rows = cur.fetchall()
                return [self._normalize_cached_video(row) for row in rows]
