"""
Built video database operations.
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from psycopg.rows import dict_row

from .connection import DatabaseConnection, get_db_connection

logger = logging.getLogger(__name__)


class BuiltVideoOperations:
    """Database operations for built videos."""
    
    def __init__(self, db_conn: DatabaseConnection = None):
        """
        Initialize built video operations.
        
        Args:
            db_conn: Optional DatabaseConnection instance
        """
        self.db_conn = db_conn or get_db_connection()
    
    def add_built_video(
        self,
        name: str,
        video_data: bytes,
        start_time: datetime,
        end_time: datetime,
        duration_seconds: float,
        width: int,
        height: int,
        fps: int = 30,
        codec: str = "h264",
        frame_count: Optional[int] = None,
        image_count: Optional[int] = None,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Add a built/final video to the database.
        
        Args:
            name: Video name
            video_data: Video file bytes
            start_time: Start timestamp
            end_time: End timestamp
            duration_seconds: Video duration
            width: Video width
            height: Video height
            fps: Frames per second
            codec: Video codec
            frame_count: Number of frames
            image_count: Number of images used
            description: Optional description
            metadata: Optional metadata
        
        Returns:
            ID of built video
        """
        sql = """
        INSERT INTO built_videos (
            name, description, start_time, end_time, video_data,
            duration_seconds, fps, width, height, codec, file_size,
            frame_count, image_count, metadata
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """
        
        from psycopg.types.json import Jsonb
        
        file_size = len(video_data)
        metadata = metadata or {}
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (
                    name, description, start_time, end_time, video_data,
                    duration_seconds, fps, width, height, codec, file_size,
                    frame_count, image_count, Jsonb(metadata)
                ))
                video_id = cur.fetchone()[0]
        
        logger.info(f"Added built video {video_id}: '{name}' ({duration_seconds}s, {file_size} bytes)")
        return video_id
    
    def get_built_video(self, video_id: int) -> Optional[Dict[str, Any]]:
        """
        Get built video by ID.
        
        Args:
            video_id: Built video ID
        
        Returns:
            Dictionary with video data and metadata
        """
        sql = """
        SELECT 
            id, name, description, start_time, end_time, video_data,
            duration_seconds, fps, width, height, codec, file_size,
            frame_count, image_count, metadata, created_at, updated_at
        FROM built_videos
        WHERE id = %s
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (video_id,))
                return cur.fetchone()
    
    def get_built_video_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Get built video by name.
        
        Args:
            name: Video name
        
        Returns:
            Dictionary with video data and metadata
        """
        sql = """
        SELECT 
            id, name, description, start_time, end_time, video_data,
            duration_seconds, fps, width, height, codec, file_size,
            frame_count, image_count, metadata, created_at, updated_at
        FROM built_videos
        WHERE name = %s
        ORDER BY created_at DESC
        LIMIT 1
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (name,))
                return cur.fetchone()
    
    def list_built_videos(
        self,
        limit: int = 50,
        offset: int = 0,
        include_data: bool = False
    ) -> List[Dict[str, Any]]:
        """
        List all built videos.
        
        Args:
            limit: Maximum number to return
            offset: Offset for pagination
            include_data: If True, include video_data (can be large)
        
        Returns:
            List of video dictionaries
        """
        data_column = "video_data," if include_data else ""
        sql = f"""
        SELECT 
            id, name, description, start_time, end_time,
            {data_column}
            duration_seconds, fps, width, height, codec, file_size,
            frame_count, image_count, metadata, created_at, updated_at
        FROM built_videos
        ORDER BY created_at DESC
        LIMIT %s OFFSET %s
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (limit, offset))
                return cur.fetchall()
    
    def update_built_video_metadata(
        self,
        video_id: int,
        name: Optional[str] = None,
        description: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        Update built video metadata.
        
        Args:
            video_id: Video ID
            name: New name (optional)
            description: New description (optional)
            metadata: New metadata (optional)
        
        Returns:
            True if updated, False if not found
        """
        from psycopg.types.json import Jsonb
        
        updates = []
        params = []
        
        if name is not None:
            updates.append("name = %s")
            params.append(name)
        if description is not None:
            updates.append("description = %s")
            params.append(description)
        if metadata is not None:
            updates.append("metadata = %s")
            params.append(Jsonb(metadata))
        
        if not updates:
            return False
        
        updates.append("updated_at = NOW()")
        params.append(video_id)
        
        sql = f"""
        UPDATE built_videos
        SET {', '.join(updates)}
        WHERE id = %s
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return cur.rowcount > 0
    
    def delete_built_video(self, video_id: int) -> bool:
        """
        Delete a built video.
        
        Args:
            video_id: Video ID
        
        Returns:
            True if deleted, False if not found
        """
        sql = "DELETE FROM built_videos WHERE id = %s"
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (video_id,))
                deleted = cur.rowcount > 0
        
        if deleted:
            logger.info(f"Deleted built video {video_id}")
        return deleted

    def delete_all_except(self, keep_id: int) -> int:
        """Delete all built videos except the specified ID."""
        sql = "DELETE FROM built_videos WHERE id <> %s"

        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (keep_id,))
                deleted = cur.rowcount

        if deleted:
            logger.info("Pruned %d built videos, keeping id=%s", deleted, keep_id)
        return deleted
    
    def get_built_video_count(self) -> int:
        """Get total number of built videos."""
        sql = "SELECT COUNT(*) FROM built_videos"
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchone()[0]
    
    def get_built_videos_total_size(self) -> int:
        """Get total size of all built videos in bytes."""
        sql = "SELECT COALESCE(SUM(file_size), 0) FROM built_videos"
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchone()[0]
