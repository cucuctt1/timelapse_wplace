"""
Main database handler - combines all database operations.
"""

import logging
from typing import Optional, Dict, Any
from datetime import datetime

from .connection import DatabaseConnection, DatabaseConfig, get_db_connection
from .schema import initialize_schema
from .images import ImageOperations
from .cached_videos import CachedVideoOperations
from .built_videos import BuiltVideoOperations

logger = logging.getLogger(__name__)


class DatabaseHandler:
    """
    Main database handler combining all operations.
    Provides unified interface to all database functionality.
    """
    
    def __init__(self, database_url: Optional[str] = None):
        """
        Initialize database handler.
        
        Args:
            database_url: Optional PostgreSQL connection URL.
                         If None, uses DATABASE_URL from environment.
        
        Example:
            # Using environment variable
            db = DatabaseHandler()
            
            # Using custom URL
            db = DatabaseHandler("postgresql://user:pass@localhost:5432/mydb")
        """
        # Create configuration
        if database_url:
            import os
            os.environ['DATABASE_URL'] = database_url
            config = DatabaseConfig()
        else:
            config = DatabaseConfig()
        
        # Initialize connection
        self.db_conn = DatabaseConnection(config)
        
        # Initialize schema
        initialize_schema(self.db_conn)
        
        # Initialize operation handlers
        self.images = ImageOperations(self.db_conn)
        self.cached_videos = CachedVideoOperations(self.db_conn)
        self.built_videos = BuiltVideoOperations(self.db_conn)
        
        logger.info("DatabaseHandler initialized")
    
    # ==================== CONNECTION METHODS ====================
    
    def get_connection(self):
        """
        Get database connection context manager.
        
        Example:
            with db.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
        """
        return self.db_conn.get_connection()
    
    def test_connection(self) -> bool:
        """Test database connection."""
        return self.db_conn.test_connection()
    
    # ==================== IMAGE METHODS ====================
    
    def add_image(self, *args, **kwargs):
        """Add image to database. See ImageOperations.add_image()."""
        return self.images.add_image(*args, **kwargs)
    
    def get_image(self, *args, **kwargs):
        """Get image by ID. See ImageOperations.get_image()."""
        return self.images.get_image(*args, **kwargs)
    
    def get_images_by_time_range(self, *args, **kwargs):
        """Get images by time range. See ImageOperations.get_images_by_time_range()."""
        return self.images.get_images_by_time_range(*args, **kwargs)
    
    def get_latest_images(self, *args, **kwargs):
        """Get latest images. See ImageOperations.get_latest_images()."""
        return self.images.get_latest_images(*args, **kwargs)

    def get_all_images(self, *args, **kwargs):
        """Get all images. See ImageOperations.get_all_images()."""
        return self.images.get_all_images(*args, **kwargs)
    
    def delete_old_images(self, *args, **kwargs):
        """Delete old images. See ImageOperations.delete_old_images()."""
        return self.images.delete_old_images(*args, **kwargs)
    
    def get_image_count(self, *args, **kwargs):
        """Get total image count. See ImageOperations.get_image_count()."""
        return self.images.get_image_count(*args, **kwargs)
    
    def get_images_total_size(self, *args, **kwargs):
        """Get total images size. See ImageOperations.get_images_total_size()."""
        return self.images.get_images_total_size(*args, **kwargs)
    
    # ==================== CACHED VIDEO METHODS ====================
    
    def add_cached_video(self, *args, **kwargs):
        """Add cached video. See CachedVideoOperations.add_cached_video()."""
        return self.cached_videos.add_cached_video(*args, **kwargs)
    
    def get_cached_video(self, *args, **kwargs):
        """Get cached video. See CachedVideoOperations.get_cached_video()."""
        return self.cached_videos.get_cached_video(*args, **kwargs)
    
    def find_cached_video(self, *args, **kwargs):
        """Find cached video. See CachedVideoOperations.find_cached_video()."""
        return self.cached_videos.find_cached_video(*args, **kwargs)
    
    def delete_old_cached_videos(self, *args, **kwargs):
        """Delete old cached videos. See CachedVideoOperations.delete_old_cached_videos()."""
        return self.cached_videos.delete_old_cached_videos(*args, **kwargs)
    
    def list_cached_videos(self, *args, **kwargs):
        """List cached videos. See CachedVideoOperations.list_cached_videos()."""
        return self.cached_videos.list_cached_videos(*args, **kwargs)

    def delete_cached_videos_except(self, keep_id: int) -> int:
        """Delete all cached videos except the specified ID."""
        return self.cached_videos.delete_all_except(keep_id)

    def get_cached_video_count(self) -> int:
        """Return number of cached videos."""
        return self.cached_videos.get_cached_video_count()
    
    # ==================== BUILT VIDEO METHODS ====================
    
    def add_built_video(self, *args, **kwargs):
        """Add built video. See BuiltVideoOperations.add_built_video()."""
        return self.built_videos.add_built_video(*args, **kwargs)
    
    def get_built_video(self, *args, **kwargs):
        """Get built video. See BuiltVideoOperations.get_built_video()."""
        return self.built_videos.get_built_video(*args, **kwargs)
    
    def get_built_video_by_name(self, *args, **kwargs):
        """Get built video by name. See BuiltVideoOperations.get_built_video_by_name()."""
        return self.built_videos.get_built_video_by_name(*args, **kwargs)
    
    def list_built_videos(self, *args, **kwargs):
        """List built videos. See BuiltVideoOperations.list_built_videos()."""
        return self.built_videos.list_built_videos(*args, **kwargs)
    
    def update_built_video_metadata(self, *args, **kwargs):
        """Update built video metadata. See BuiltVideoOperations.update_built_video_metadata()."""
        return self.built_videos.update_built_video_metadata(*args, **kwargs)
    
    def delete_built_video(self, *args, **kwargs):
        """Delete built video. See BuiltVideoOperations.delete_built_video()."""
        return self.built_videos.delete_built_video(*args, **kwargs)

    def delete_built_videos_except(self, keep_id: int) -> int:
        """Delete all built videos except the specified ID."""
        return self.built_videos.delete_all_except(keep_id)
    
    # ==================== STATISTICS & UTILITY METHODS ====================
    
    def get_database_stats(self) -> Dict[str, Any]:
        """
        Get database statistics.
        
        Returns:
            Dictionary with counts and sizes
        """
        stats = {
            'image_count': self.images.get_image_count(),
            'images_total_size': self.images.get_images_total_size(),
            'cached_video_count': self.cached_videos.get_cached_video_count(),
            'cached_videos_total_size': self.cached_videos.get_cached_videos_total_size(),
            'built_video_count': self.built_videos.get_built_video_count(),
            'built_videos_total_size': self.built_videos.get_built_videos_total_size(),
        }
        
        # Convert to MB
        stats['images_size_mb'] = stats['images_total_size'] / (1024 * 1024)
        stats['cached_videos_size_mb'] = stats['cached_videos_total_size'] / (1024 * 1024)
        stats['built_videos_size_mb'] = stats['built_videos_total_size'] / (1024 * 1024)
        
        # Get earliest and latest image timestamps
        sql = """
        SELECT MIN(timestamp) as earliest, MAX(timestamp) as latest
        FROM images
        """
        
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql)
                result = cur.fetchone()
                stats['earliest_image'] = result[0]
                stats['latest_image'] = result[1]
        
        return stats
    
    def cleanup_database(self, image_days: int = 30, cache_days: int = 7) -> Dict[str, int]:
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


# Singleton instance
_db_instance: Optional[DatabaseHandler] = None


def get_db(database_url: Optional[str] = None) -> DatabaseHandler:
    """
    Get singleton database handler instance.
    
    Args:
        database_url: Optional PostgreSQL connection URL
    
    Returns:
        DatabaseHandler instance
    
    Example:
        db = get_db()
        db = get_db("postgresql://user:pass@localhost:5432/mydb")
    """
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabaseHandler(database_url)
    return _db_instance


if __name__ == "__main__":
    # Demo usage
    print("Database Handler Demo")
    print("="*60)
    
    try:
        # Initialize database
        db = DatabaseHandler()
        
        # Test connection
        if db.test_connection():
            print("✓ Database connected successfully!")
        else:
            print("✗ Connection failed!")
            exit(1)
        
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
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        print("\nMake sure:")
        print("1. PostgreSQL is running")
        print("2. .env has DATABASE_URL or DB_* variables")
        print("3. Database exists")
        import traceback
        traceback.print_exc()
