"""
Database configuration and connection management.
"""

import os
import logging
import json
from typing import Optional
from contextlib import contextmanager
import psycopg
from psycopg import Connection
from psycopg.types.json import Jsonb
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logger = logging.getLogger(__name__)


class DatabaseConfig:
    """Database configuration from environment variables."""
    
    def __init__(self):
        # Support both URL format and individual parameters
        self.database_url = os.getenv("DATABASE_URL")
        
        if not self.database_url:
            # Fallback to individual parameters
            self.host = os.getenv("DB_HOST", "localhost")
            self.port = int(os.getenv("DB_PORT", "5432"))
            self.dbname = os.getenv("DB_NAME", "timelapse_db")
            self.user = os.getenv("DB_USER", "postgres")
            self.password = os.getenv("DB_PASSWORD", "")
            self.connect_timeout = int(os.getenv("DB_TIMEOUT", "10"))
            
            # Build URL from parameters
            self.database_url = self._build_url()
    
    def _build_url(self) -> str:
        """Build PostgreSQL URL from individual parameters."""
        return (
            f"postgresql://{self.user}:{self.password}@"
            f"{self.host}:{self.port}/{self.dbname}"
            f"?connect_timeout={self.connect_timeout}"
        )
    
    def get_connection_url(self) -> str:
        """Get PostgreSQL connection URL."""
        return self.database_url
    
    def get_connection_string(self) -> str:
        """Get PostgreSQL connection string (libpq format)."""
        if self.database_url:
            return self.database_url
        
        return (
            f"host={self.host} "
            f"port={self.port} "
            f"dbname={self.dbname} "
            f"user={self.user} "
            f"password={self.password} "
            f"connect_timeout={self.connect_timeout}"
        )


class DatabaseConnection:
    """Database connection manager."""
    
    def __init__(self, config: Optional[DatabaseConfig] = None):
        """
        Initialize database connection manager.
        
        Args:
            config: Optional DatabaseConfig object. If None, uses default from env.
        """
        self.config = config or DatabaseConfig()
        logger.info("Database configuration initialized")
    
    @contextmanager
    def get_connection(self):
        """
        Context manager for database connections.
        
        Yields:
            psycopg Connection object
        
        Example:
            with db_conn.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
        """
        conn = None
        try:
            conn = psycopg.connect(self.config.get_connection_url())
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
    
    def test_connection(self) -> bool:
        """
        Test database connection.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            with self.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    result = cur.fetchone()
                    return result[0] == 1
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False


# Singleton instance
_db_connection: Optional[DatabaseConnection] = None


def get_db_connection() -> DatabaseConnection:
    """Get singleton database connection manager."""
    global _db_connection
    if _db_connection is None:
        _db_connection = DatabaseConnection()
    return _db_connection


if __name__ == "__main__":
    # Test connection
    print("Testing database connection...")
    
    config = DatabaseConfig()
    print(f"Using database URL: {config.get_connection_url()}")
    
    db_conn = DatabaseConnection(config)
    
    if db_conn.test_connection():
        print("✓ Connection successful!")
    else:
        print("✗ Connection failed!")
        print("\nMake sure:")
        print("1. PostgreSQL is running")
        print("2. .env file has correct DATABASE_URL or DB_* variables")
        print("3. Database exists")
