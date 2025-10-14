"""
Database schema definitions and initialization.
"""

import logging
from .connection import DatabaseConnection, get_db_connection

logger = logging.getLogger(__name__)


# SQL schema for all tables
SCHEMA_SQL = """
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


def initialize_schema(db_conn: DatabaseConnection = None):
    """
    Create database tables if they don't exist.
    
    Args:
        db_conn: Optional DatabaseConnection instance
    """
    if db_conn is None:
        db_conn = get_db_connection()
    
    try:
        with db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_SQL)
        logger.info("Database schema initialized successfully")
        return True
    except Exception as e:
        logger.error(f"Failed to initialize schema: {e}")
        raise


def drop_all_tables(db_conn: DatabaseConnection = None, confirm: bool = False):
    """
    Drop all tables (use with caution!).
    
    Args:
        db_conn: Optional DatabaseConnection instance
        confirm: Must be True to actually drop tables
    """
    if not confirm:
        raise ValueError("Must pass confirm=True to drop all tables")
    
    if db_conn is None:
        db_conn = get_db_connection()
    
    drop_sql = """
    DROP TABLE IF EXISTS video_build_jobs CASCADE;
    DROP TABLE IF EXISTS built_videos CASCADE;
    DROP TABLE IF EXISTS cached_videos CASCADE;
    DROP TABLE IF EXISTS images CASCADE;
    """
    
    try:
        with db_conn.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(drop_sql)
        logger.warning("All tables dropped")
        return True
    except Exception as e:
        logger.error(f"Failed to drop tables: {e}")
        raise


if __name__ == "__main__":
    # Test schema initialization
    print("Initializing database schema...")
    
    try:
        initialize_schema()
        print("✓ Schema initialized successfully!")
    except Exception as e:
        print(f"✗ Schema initialization failed: {e}")
