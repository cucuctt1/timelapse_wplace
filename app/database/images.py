"""
Image database operations.
"""

import logging
from typing import Optional, List, Dict, Any
from datetime import datetime
from psycopg.rows import dict_row

from .connection import DatabaseConnection, get_db_connection

logger = logging.getLogger(__name__)


class ImageOperations:
    """Database operations for images."""
    
    def __init__(self, db_conn: DatabaseConnection = None):
        """
        Initialize image operations.
        
        Args:
            db_conn: Optional DatabaseConnection instance
        """
        self.db_conn = db_conn or get_db_connection()

    @staticmethod
    def _normalize_image_record(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Ensure returned image dictionaries expose legacy keys."""
        if record is None:
            return None

        # Convert to a mutable dict (psycopg's DictRow is read-only)
        if not isinstance(record, dict):
            record = dict(record)

        # Ensure binary blobs are returned as bytes
        for blob_key in ('image_data', 'compressed_data', 'data'):
            blob_value = record.get(blob_key)
            if isinstance(blob_value, memoryview):
                record[blob_key] = blob_value.tobytes()

        data = record.get('data') or record.get('image_data') or record.get('compressed_data')

        if data is not None:
            record.setdefault('data', data)
            record.setdefault('image_data', data)

        timestamp = record.get('timestamp') or record.get('captured_at')
        if timestamp is not None:
            record.setdefault('timestamp', timestamp)
            record.setdefault('captured_at', timestamp)

        return record
    
    def add_image(
        self,
        image_data: bytes,
        width: int,
        height: int,
        timestamp: Optional[datetime] = None,
        compressed_data: Optional[bytes] = None,
        format: str = "JPEG",
        quality: int = 85,
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Add an image snapshot to the database.
        
        Args:
            image_data: Raw image bytes
            width: Image width in pixels
            height: Image height in pixels
            timestamp: Optional timestamp (defaults to now)
            compressed_data: Optional compressed version of image
            format: Image format (JPEG, PNG, WebP)
            quality: Compression quality (1-100)
            metadata: Optional metadata as dict
        
        Returns:
            ID of inserted image
        """
        sql = """
        INSERT INTO images (
            timestamp, image_data, compressed_data, width, height,
            format, file_size, compressed_size, quality, metadata
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """
        
        from psycopg.types.json import Jsonb
        
        timestamp = timestamp or datetime.now()
        file_size = len(image_data)
        compressed_size = len(compressed_data) if compressed_data else None
        metadata = metadata or {}
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (
                    timestamp, image_data, compressed_data, width, height,
                    format, file_size, compressed_size, quality, Jsonb(metadata)
                ))
                image_id = cur.fetchone()[0]
        
        logger.info(f"Added image {image_id} ({width}x{height}, {file_size} bytes)")
        return image_id
    
    def get_image(self, image_id: int, compressed: bool = False) -> Optional[Dict[str, Any]]:
        """
        Get image by ID.
        
        Args:
            image_id: Image ID
            compressed: If True, return compressed data instead of original
        
        Returns:
            Dictionary with image data and metadata, or None if not found
        """
        data_column = "compressed_data" if compressed else "image_data"
        sql = f"""
        SELECT 
            id,
            timestamp,
            image_data,
            compressed_data,
            {data_column} as data,
            width,
            height,
            format,
            file_size,
            compressed_size,
            quality,
            metadata,
            created_at
        FROM images
        WHERE id = %s
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (image_id,))
                image = cur.fetchone()
                return self._normalize_image_record(image)
    
    def get_images_by_time_range(
        self,
        start_time: datetime,
        end_time: datetime,
        limit: int = 1000,
        compressed: bool = False
    ) -> List[Dict[str, Any]]:
        """
        Get images within a time range.
        
        Args:
            start_time: Start datetime
            end_time: End datetime
            limit: Maximum number of images to return
            compressed: If True, return compressed data
        
        Returns:
            List of image dictionaries
        """
        data_column = "compressed_data" if compressed else "image_data"
        sql = f"""
        SELECT 
            id,
            timestamp,
            image_data,
            compressed_data,
            {data_column} as data,
            width,
            height,
            format,
            file_size,
            compressed_size,
            quality,
            metadata
        FROM images
        WHERE timestamp BETWEEN %s AND %s
        ORDER BY timestamp ASC
        LIMIT %s
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (start_time, end_time, limit))
                results = [self._normalize_image_record(row) for row in cur.fetchall()]
        
        logger.info(f"Retrieved {len(results)} images between {start_time} and {end_time}")
        return results
    
    def get_latest_images(self, count: int = 10, compressed: bool = False, **kwargs) -> List[Dict[str, Any]]:
        """
        Get the most recent images.
        
        Args:
            count: Number of images to retrieve
            compressed: If True, return compressed data
            limit: Backwards-compatible alias for count (optional keyword)
        
        Returns:
            List of image dictionaries
        """
        if 'limit' in kwargs and kwargs['limit'] is not None:
            count = kwargs['limit']
        if 'count' in kwargs and kwargs['count'] is not None:
            count = kwargs['count']
        data_column = "compressed_data" if compressed else "image_data"
        sql = f"""
        SELECT 
            id,
            timestamp,
            image_data,
            compressed_data,
            {data_column} as data,
            width,
            height,
            format,
            file_size,
            compressed_size,
            quality,
            metadata,
            created_at
        FROM images
        ORDER BY timestamp DESC
        LIMIT %s
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (count,))
                return [self._normalize_image_record(row) for row in cur.fetchall()]

    def get_all_images(self, compressed: bool = False) -> List[Dict[str, Any]]:
        """Get all images ordered chronologically."""
        data_column = "compressed_data" if compressed else "image_data"
        sql = f"""
        SELECT 
            id,
            timestamp,
            image_data,
            compressed_data,
            {data_column} as data,
            width,
            height,
            format,
            file_size,
            compressed_size,
            quality,
            metadata,
            created_at
        FROM images
        ORDER BY timestamp ASC
        """

        with self.db_conn.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql)
                return [self._normalize_image_record(row) for row in cur.fetchall()]
    
    def delete_old_images(self, days: int = 30) -> int:
        """
        Delete images older than specified days.
        
        Args:
            days: Number of days to keep
        
        Returns:
            Number of deleted images
        """
        sql = """
        DELETE FROM images
        WHERE created_at < NOW() - INTERVAL '%s days'
        """
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (days,))
                deleted_count = cur.rowcount
        
        logger.info(f"Deleted {deleted_count} images older than {days} days")
        return deleted_count
    
    def get_image_count(self) -> int:
        """Get total number of images."""
        sql = "SELECT COUNT(*) FROM images"
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchone()[0]
    
    def get_images_total_size(self) -> int:
        """Get total size of all images in bytes."""
        sql = "SELECT COALESCE(SUM(file_size), 0) FROM images"
        
        with self.db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                return cur.fetchone()[0]
