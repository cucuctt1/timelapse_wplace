"""
Database handler for timelapse_wplace application.
Manages image snapshots, cached videos, and built videos in PostgreSQL.
"""

import os
import logging
from typing import Optional, List, Dict, Any, Tuple, Generator
from datetime import datetime
from contextlib import contextmanager
import psycopg
from psycopg import Connection
from psycopg.rows import dict_row
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DatabaseConfig:
    """Database configuration from environment variables."""
    
    def __init__(self):
        self.host = os.getenv("DB_HOST", "localhost")
        self.port = int(os.getenv("DB_PORT", "5432"))
        self.dbname = os.getenv("DB_NAME", "timelapse_db")
        self.user = os.getenv("DB_USER", "postgres")
        self.password = os.getenv("DB_PASSWORD", "")
        self.connect_timeout = int(os.getenv("DB_TIMEOUT", "10"))
    
    def get_connection_string(self) -> str:
        """Get PostgreSQL connection string."""
        return (
            f"host={self.host} "
            f"port={self.port} "
            f"dbname={self.dbname} "
            f"user={self.user} "
            f"password={self.password} "
            f"connect_timeout={self.connect_timeout}"
        )


class DatabaseHandler:
    """Main database handler for timelapse application."""
    
    def __init__(self, config: Optional[DatabaseConfig] = None):
        """
        Initialize database handler.
        
        Args:
            config: Optional DatabaseConfig object. If None, uses default from env.
        """
        self.config = config or DatabaseConfig()
        self._ensure_schema()

    @staticmethod
    def _normalize_image_record(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Ensure returned image dictionaries include legacy keys."""
        if record is None:
            return None

        if not isinstance(record, dict):
            record = dict(record)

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

    @staticmethod
    def _normalize_cached_video(record: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """Ensure cached video records expose bytes instead of memoryviews."""
        if record is None:
            return None

        if not isinstance(record, dict):
            record = dict(record)

        video_data = record.get('video_data')
        if isinstance(video_data, memoryview):
            record['video_data'] = video_data.tobytes()

        return record
    
    @contextmanager
    def get_connection(self) -> Generator[Connection, None, None]:
        """
        Context manager for database connections.
        
        Yields:
            psycopg Connection object
        
        Example:
            with db.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
        """
        conn = None
        try:
            conn = psycopg.connect(self.config.get_connection_string())
            yield conn
            conn.commit()
        except Exception as e:
            if conn:
                conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            if conn:
                conn.close()
    
    def _ensure_schema(self):
        """Create database tables if they don't exist."""
        schema_sql = """
        -- Table for storing image snapshots
        CREATE TABLE IF NOT EXISTS images (
            id BIGSERIAL PRIMARY KEY,
            timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            image_data BYTEA NOT NULL,
            compressed_data BYTEA,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            format VARCHAR(10) DEFAULT 'JPEG',
            file_size INTEGER,
            compressed_size INTEGER,
            quality INTEGER DEFAULT 85,
            metadata JSONB DEFAULT '{}',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        
        -- Index for timestamp queries
        CREATE INDEX IF NOT EXISTS idx_images_timestamp ON images(timestamp);
        CREATE INDEX IF NOT EXISTS idx_images_created_at ON images(created_at);
        
        -- Table for cached video segments
        CREATE TABLE IF NOT EXISTS cached_videos (
            id BIGSERIAL PRIMARY KEY,
            start_time TIMESTAMPTZ NOT NULL,
            end_time TIMESTAMPTZ NOT NULL,
            video_data BYTEA NOT NULL,
            duration_seconds REAL NOT NULL,
            fps INTEGER DEFAULT 30,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            codec VARCHAR(20) DEFAULT 'h264',
            file_size INTEGER NOT NULL,
            frame_count INTEGER,
            metadata JSONB DEFAULT '{}',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            last_accessed TIMESTAMPTZ DEFAULT NOW()
        );
        
        -- Indexes for cached videos
        CREATE INDEX IF NOT EXISTS idx_cached_videos_time_range ON cached_videos(start_time, end_time);
        CREATE INDEX IF NOT EXISTS idx_cached_videos_created_at ON cached_videos(created_at);
        
        -- Table for built/final videos
        CREATE TABLE IF NOT EXISTS built_videos (
            id BIGSERIAL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            start_time TIMESTAMPTZ NOT NULL,
            end_time TIMESTAMPTZ NOT NULL,
            video_data BYTEA NOT NULL,
            duration_seconds REAL NOT NULL,
            fps INTEGER DEFAULT 30,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            codec VARCHAR(20) DEFAULT 'h264',
            file_size INTEGER NOT NULL,
            frame_count INTEGER,
            image_count INTEGER,
            metadata JSONB DEFAULT '{}',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        );
        
        -- Indexes for built videos
        CREATE INDEX IF NOT EXISTS idx_built_videos_name ON built_videos(name);
        CREATE INDEX IF NOT EXISTS idx_built_videos_time_range ON built_videos(start_time, end_time);
        CREATE INDEX IF NOT EXISTS idx_built_videos_created_at ON built_videos(created_at);
        
        -- Table for video build jobs/queue
        CREATE TABLE IF NOT EXISTS video_build_jobs (
            id BIGSERIAL PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            start_time TIMESTAMPTZ NOT NULL,
            end_time TIMESTAMPTZ NOT NULL,
            status VARCHAR(20) DEFAULT 'pending',
            progress INTEGER DEFAULT 0,
            error_message TEXT,
            built_video_id BIGINT REFERENCES built_videos(id),
            metadata JSONB DEFAULT '{}',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            started_at TIMESTAMPTZ,
            completed_at TIMESTAMPTZ
        );
        
        -- Index for job status queries
        CREATE INDEX IF NOT EXISTS idx_video_jobs_status ON video_build_jobs(status);
        CREATE INDEX IF NOT EXISTS idx_video_jobs_created_at ON video_build_jobs(created_at);
        """
        
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(schema_sql)
            logger.info("Database schema ensured successfully")
        except Exception as e:
            logger.error(f"Failed to ensure schema: {e}")
            raise
    
    # ==================== IMAGE FUNCTIONS ====================
    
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
        
        Example:
            >>> with open('snapshot.jpg', 'rb') as f:
            ...     data = f.read()
            >>> image_id = db.add_image(data, 1920, 1080)
        """
        sql = """
        INSERT INTO images (
            timestamp, image_data, compressed_data, width, height,
            format, file_size, compressed_size, quality, metadata
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """
        
        timestamp = timestamp or datetime.now()
        file_size = len(image_data)
        compressed_size = len(compressed_data) if compressed_data else None
        metadata = metadata or {}
        
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (
                    timestamp, image_data, compressed_data, width, height,
                    format, file_size, compressed_size, quality, metadata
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
        
        with self.get_connection() as conn:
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
        
        with self.get_connection() as conn:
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
        
        with self.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (count,))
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
        
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (days,))
                deleted_count = cur.rowcount
        
        logger.info(f"Deleted {deleted_count} images older than {days} days")
        return deleted_count
    
    # ==================== CACHED VIDEO FUNCTIONS ====================
    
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
        
        file_size = len(video_data)
        metadata = metadata or {}
        
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (
                    start_time, end_time, video_data, duration_seconds,
                    fps, width, height, codec, file_size, frame_count, metadata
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
        
        with self.get_connection() as conn:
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
        
        with self.get_connection() as conn:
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
        
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (days,))
                deleted_count = cur.rowcount
        
        logger.info(f"Deleted {deleted_count} cached videos older than {days} days")
        return deleted_count
    
    # ==================== BUILT VIDEO FUNCTIONS ====================
    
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
        
        file_size = len(video_data)
        metadata = metadata or {}
        
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (
                    name, description, start_time, end_time, video_data,
                    duration_seconds, fps, width, height, codec, file_size,
                    frame_count, image_count, metadata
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
        
        with self.get_connection() as conn:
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
        
        with self.get_connection() as conn:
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
        
        with self.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, (limit, offset))
                rows = cur.fetchall()
                return [self._normalize_cached_video(row) for row in rows]
    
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
            params.append(metadata)
        
        if not updates:
            return False
        
        updates.append("updated_at = NOW()")
        params.append(video_id)
        
        sql = f"""
        UPDATE built_videos
        SET {', '.join(updates)}
        WHERE id = %s
        """
        
        with self.get_connection() as conn:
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
        
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (video_id,))
                deleted = cur.rowcount > 0
        
        if deleted:
            logger.info(f"Deleted built video {video_id}")
        return deleted
    
    # ==================== STATISTICS & UTILITY FUNCTIONS ====================
    
    def get_database_stats(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with counts and sizes
        """
        sql = """
        SELECT
            (SELECT COUNT(*) FROM images) as image_count,
            (SELECT COALESCE(SUM(file_size), 0) FROM images) as images_total_size,
            (SELECT COUNT(*) FROM cached_videos) as cached_video_count,
            (SELECT COALESCE(SUM(file_size), 0) FROM cached_videos) as cached_videos_total_size,
            (SELECT COUNT(*) FROM built_videos) as built_video_count,
            (SELECT COALESCE(SUM(file_size), 0) FROM built_videos) as built_videos_total_size,
            (SELECT MIN(timestamp) FROM images) as earliest_image,
            (SELECT MAX(timestamp) FROM images) as latest_image
        """
        
        with self.get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql)
                stats = cur.fetchone()
        
        # Convert bytes to MB
        stats['images_size_mb'] = stats['images_total_size'] / (1024 * 1024)
        stats['cached_videos_size_mb'] = stats['cached_videos_total_size'] / (1024 * 1024)
        stats['built_videos_size_mb'] = stats['built_videos_total_size'] / (1024 * 1024)
        
        return stats
    
    def cleanup_database(self, image_days: int = 30, cache_days: int = 7):
        """
        Cleanup old data from database.
        
        Args:
            image_days: Keep images from last N days
            cache_days: Keep cached videos from last N days
        
        Returns:
            Dictionary with cleanup results
        """
        logger.info(f"Starting database cleanup (image_days={image_days}, cache_days={cache_days})")
        
        results = {
            'images_deleted': self.delete_old_images(image_days),
            'cached_videos_deleted': self.delete_old_cached_videos(cache_days)
        }
        
        logger.info(f"Cleanup complete: {results}")
        return results


# Convenience functions for quick access
_db_instance: Optional[DatabaseHandler] = None


def get_db() -> DatabaseHandler:
    """Get singleton database handler instance."""
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabaseHandler()
    return _db_instance


if __name__ == "__main__":
    # Demo usage
    print("Database Handler Demo")
    print("="*60)
    
    # Initialize database
    db = DatabaseHandler()
    
    # Show stats
    print("\nDatabase Statistics:")
    stats = db.get_database_stats()
    print(f"  Images: {stats['image_count']}")
    print(f"  Images Size: {stats['images_size_mb']:.2f} MB")
    print(f"  Cached Videos: {stats['cached_video_count']}")
    print(f"  Cached Videos Size: {stats['cached_videos_size_mb']:.2f} MB")
    print(f"  Built Videos: {stats['built_video_count']}")
    print(f"  Built Videos Size: {stats['built_videos_size_mb']:.2f} MB")
    
    if stats['earliest_image']:
        print(f"  Earliest Image: {stats['earliest_image']}")
        print(f"  Latest Image: {stats['latest_image']}")
    
    print("\n" + "="*60)
    print("Database handler ready!")
    print("\nExample usage:")
    print("  # Add an image")
    print("  db.add_image(image_bytes, width=1920, height=1080)")
    print("")
    print("  # Get images by time range")
    print("  images = db.get_images_by_time_range(start_time, end_time)")
    print("")
    print("  # Add a cached video")
    print("  db.add_cached_video(video_bytes, start_time, end_time, duration, 1920, 1080)")
    print("")
    print("  # Add a built video")
    print("  db.add_built_video('MyVideo', video_bytes, start_time, end_time, duration, 1920, 1080)")
