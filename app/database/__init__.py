"""
Database package for timelapse application.

This package provides database operations for managing images, cached videos,
and built videos using PostgreSQL.

Usage:
    from app.database import DatabaseHandler, get_db
    
    # Using singleton
    db = get_db()
    
    # Using custom URL
    db = DatabaseHandler("postgresql://user:pass@localhost:5432/mydb")
    
    # Add image
    image_id = db.add_image(image_data, width, height)
    
    # Get statistics
    stats = db.get_database_stats()
"""

from .connection import DatabaseConnection, DatabaseConfig, get_db_connection
from .schema import initialize_schema, drop_all_tables
from .images import ImageOperations
from .cached_videos import CachedVideoOperations
from .built_videos import BuiltVideoOperations
from .handler import DatabaseHandler, get_db

__all__ = [
    # Main interfaces
    'DatabaseHandler',
    'get_db',
    
    # Connection management
    'DatabaseConnection',
    'DatabaseConfig',
    'get_db_connection',
    
    # Schema management
    'initialize_schema',
    'drop_all_tables',
    
    # Individual operation classes
    'ImageOperations',
    'CachedVideoOperations',
    'BuiltVideoOperations',
]

__version__ = '1.0.0'
