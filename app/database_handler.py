import os
import logging
import asyncio
import asyncpg
import zipfile
import tempfile
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from collections import deque
import aiofiles
import io
from PIL import Image
import numpy as np
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseHandler:
    """
    PostgreSQL Database Handler for Timelapse Workplace
    
    Features:
    - Connection management with fallback to RAM cache
    - Image preprocessing and WebP compression
    - Frame management with size limits (250MB database, 40 frame RAM cache)
    - Local backup with chunked zip files
    - Safety mechanisms for memory management
    - Single video storage with overwrite capability
    """
    
    def __init__(self):
        self.database_url = os.getenv('DATABASE_URL')
        self.max_db_size_mb = 250  # 250MB database limit
        self.max_ram_frames = 40   # 40 frame RAM cache limit
        self.max_chunk_size_mb = 50  # 50MB per zip chunk
        
        # RAM cache for when database is unavailable
        self.ram_cache = deque(maxlen=self.max_ram_frames)
        self.cache_metadata = deque(maxlen=self.max_ram_frames)
        
        # Database connection pool
        self.pool: Optional[asyncpg.Pool] = None
        self.is_db_alive = False
        
        # Current video session
        self.current_video_id = None
        
    async def initialize(self):
        """Initialize database connection and create tables if needed"""
        try:
            if not self.database_url:
                logger.warning("DATABASE_URL not found in environment. Using RAM cache only.")
                return False
                
            self.pool = await asyncpg.create_pool(
                self.database_url,
                min_size=1,
                max_size=5,
                command_timeout=30
            )
            
            await self._create_tables()
            self.is_db_alive = True
            logger.info("Database connection established successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize database: {e}")
            self.is_db_alive = False
            return False
    
    async def _create_tables(self):
        """Create necessary database tables"""
        async with self.pool.acquire() as conn:
            # Videos table - stores video metadata
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS videos (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    total_frames INTEGER DEFAULT 0,
                    total_size_bytes BIGINT DEFAULT 0,
                    status VARCHAR(50) DEFAULT 'active'
                )
            """)
            
            # Frames table - stores compressed WebP frames
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS frames (
                    id SERIAL PRIMARY KEY,
                    video_id INTEGER REFERENCES videos(id) ON DELETE CASCADE,
                    frame_number INTEGER NOT NULL,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    webp_data BYTEA NOT NULL,
                    original_size_bytes INTEGER,
                    compressed_size_bytes INTEGER,
                    metadata JSONB
                )
            """)
            
            # Create indexes for better performance
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_frames_video_id ON frames(video_id)
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_frames_timestamp ON frames(timestamp)
            """)
    
    async def check_database_health(self) -> bool:
        """Check if database is alive and responsive"""
        try:
            if not self.pool:
                return False
                
            async with self.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
                self.is_db_alive = True
                return True
                
        except Exception as e:
            logger.warning(f"Database health check failed: {e}")
            self.is_db_alive = False
            return False
    
    def preprocess_image(self, image_array: np.ndarray, quality: int = 80) -> bytes:
        """
        Preprocess image and compress to WebP format for storage efficiency
        
        Args:
            image_array: NumPy array representing the image
            quality: WebP compression quality (0-100)
            
        Returns:
            Compressed WebP image data as bytes
        """
        try:
            # Convert numpy array to PIL Image
            if image_array.dtype != np.uint8:
                image_array = image_array.astype(np.uint8)
                
            # Handle different image modes
            if len(image_array.shape) == 3:
                if image_array.shape[2] == 4:  # RGBA
                    image = Image.fromarray(image_array, mode='RGBA')
                elif image_array.shape[2] == 3:  # RGB
                    image = Image.fromarray(image_array, mode='RGB')
                else:
                    raise ValueError(f"Unsupported number of channels: {image_array.shape[2]}")
            else:
                # Grayscale
                image = Image.fromarray(image_array, mode='L')
            
            # Compress to WebP
            webp_buffer = io.BytesIO()
            image.save(webp_buffer, format='WEBP', quality=quality, method=6)
            webp_data = webp_buffer.getvalue()
            
            logger.debug(f"Image compressed: {image_array.nbytes} -> {len(webp_data)} bytes "
                        f"({len(webp_data)/image_array.nbytes*100:.1f}% of original)")
            
            return webp_data
            
        except Exception as e:
            logger.error(f"Image preprocessing failed: {e}")
            raise
    
    async def save_frame(self, image_array: np.ndarray, metadata: Dict[str, Any] = None) -> bool:
        """
        Save a frame to database or RAM cache with preprocessing
        
        Args:
            image_array: NumPy array representing the frame
            metadata: Optional metadata dictionary
            
        Returns:
            True if saved successfully, False otherwise
        """
        try:
            # Preprocess and compress image
            webp_data = self.preprocess_image(image_array)
            original_size = image_array.nbytes
            compressed_size = len(webp_data)
            
            timestamp = datetime.now()
            frame_data = {
                'timestamp': timestamp,
                'webp_data': webp_data,
                'original_size': original_size,
                'compressed_size': compressed_size,
                'metadata': metadata or {}
            }
            
            # Try database first, fallback to RAM cache
            if self.is_db_alive and await self.check_database_health():
                return await self._save_frame_to_db(frame_data)
            else:
                return self._save_frame_to_cache(frame_data)
                
        except Exception as e:
            logger.error(f"Failed to save frame: {e}")
            return False
    
    async def _save_frame_to_db(self, frame_data: Dict[str, Any]) -> bool:
        """Save frame to PostgreSQL database"""
        try:
            async with self.pool.acquire() as conn:
                # Check database size and manage storage
                await self._manage_database_size(conn)
                
                # Ensure we have a current video
                if not self.current_video_id:
                    self.current_video_id = await self._create_or_get_video(conn)
                
                # Get next frame number
                frame_number = await conn.fetchval(
                    "SELECT COALESCE(MAX(frame_number), 0) + 1 FROM frames WHERE video_id = $1",
                    self.current_video_id
                )
                
                # Insert frame
                await conn.execute("""
                    INSERT INTO frames (video_id, frame_number, timestamp, webp_data, 
                                      original_size_bytes, compressed_size_bytes, metadata)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                """, self.current_video_id, frame_number, frame_data['timestamp'],
                    frame_data['webp_data'], frame_data['original_size'],
                    frame_data['compressed_size'], frame_data['metadata'])
                
                # Update video statistics
                await conn.execute("""
                    UPDATE videos SET 
                        total_frames = total_frames + 1,
                        total_size_bytes = total_size_bytes + $2
                    WHERE id = $1
                """, self.current_video_id, frame_data['compressed_size'])
                
                logger.debug(f"Frame saved to database (compressed: {frame_data['compressed_size']} bytes)")
                return True
                
        except Exception as e:
            logger.error(f"Database save failed: {e}")
            # Fallback to cache
            return self._save_frame_to_cache(frame_data)
    
    def _save_frame_to_cache(self, frame_data: Dict[str, Any]) -> bool:
        """Save frame to RAM cache when database is unavailable"""
        try:
            # Add to cache (automatically removes oldest if at capacity)
            self.ram_cache.append(frame_data['webp_data'])
            self.cache_metadata.append({
                'timestamp': frame_data['timestamp'],
                'original_size': frame_data['original_size'],
                'compressed_size': frame_data['compressed_size'],
                'metadata': frame_data['metadata']
            })
            
            logger.debug(f"Frame saved to RAM cache ({len(self.ram_cache)}/{self.max_ram_frames})")
            return True
            
        except Exception as e:
            logger.error(f"RAM cache save failed: {e}")
            return False
    
    async def _manage_database_size(self, conn):
        """Manage database size to stay within 250MB limit"""
        try:
            # Get current database size
            current_size = await conn.fetchval("""
                SELECT COALESCE(SUM(compressed_size_bytes), 0) 
                FROM frames 
                WHERE video_id = $1
            """, self.current_video_id) if self.current_video_id else 0
            
            max_size_bytes = self.max_db_size_mb * 1024 * 1024
            
            # If approaching limit, remove oldest frames
            if current_size > max_size_bytes * 0.8:  # 80% threshold
                frames_to_remove = await conn.fetchval("""
                    SELECT COUNT(*) FROM frames 
                    WHERE video_id = $1
                """, self.current_video_id) if self.current_video_id else 0
                
                remove_count = max(1, frames_to_remove // 4)  # Remove 25% of frames
                
                await conn.execute("""
                    DELETE FROM frames 
                    WHERE video_id = $1 
                    AND id IN (
                        SELECT id FROM frames 
                        WHERE video_id = $1 
                        ORDER BY timestamp ASC 
                        LIMIT $2
                    )
                """, self.current_video_id, remove_count)
                
                logger.info(f"Removed {remove_count} old frames to manage database size")
                
        except Exception as e:
            logger.error(f"Database size management failed: {e}")
    
    async def _create_or_get_video(self, conn) -> int:
        """Create new video or get existing active video"""
        try:
            # Check for existing active video
            existing_video = await conn.fetchrow("""
                SELECT id FROM videos WHERE status = 'active' LIMIT 1
            """)
            
            if existing_video:
                # Mark old video as archived and create new one
                await conn.execute("""
                    UPDATE videos SET status = 'archived' WHERE id = $1
                """, existing_video['id'])
            
            # Create new video
            video_name = f"timelapse_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            video_id = await conn.fetchval("""
                INSERT INTO videos (name, status) VALUES ($1, 'active') RETURNING id
            """, video_name)
            
            logger.info(f"Created new video: {video_name} (ID: {video_id})")
            return video_id
            
        except Exception as e:
            logger.error(f"Video creation failed: {e}")
            raise
    
    async def create_local_backup(self, output_dir: str = "backups") -> List[str]:
        """
        Create local backup by downloading all frames and packing into chunked zip files
        
        Args:
            output_dir: Directory to save backup files
            
        Returns:
            List of created backup file paths
        """
        try:
            os.makedirs(output_dir, exist_ok=True)
            backup_files = []
            
            if self.is_db_alive and await self.check_database_health():
                backup_files = await self._backup_from_database(output_dir)
            else:
                backup_files = await self._backup_from_cache(output_dir)
            
            logger.info(f"Local backup completed: {len(backup_files)} files created")
            return backup_files
            
        except Exception as e:
            logger.error(f"Local backup failed: {e}")
            return []
    
    async def _backup_from_database(self, output_dir: str) -> List[str]:
        """Create backup from database"""
        backup_files = []
        
        async with self.pool.acquire() as conn:
            # Get all videos
            videos = await conn.fetch("SELECT * FROM videos ORDER BY created_at DESC")
            
            for video in videos:
                video_backup_files = await self._backup_video_chunked(conn, video, output_dir)
                backup_files.extend(video_backup_files)
        
        return backup_files
    
    async def _backup_video_chunked(self, conn, video, output_dir: str) -> List[str]:
        """Backup a single video in chunks"""
        backup_files = []
        video_name = video['name']
        
        # Get all frames for this video
        frames = await conn.fetch("""
            SELECT * FROM frames WHERE video_id = $1 ORDER BY frame_number
        """, video['id'])
        
        if not frames:
            return backup_files
        
        # Create chunks
        max_chunk_bytes = self.max_chunk_size_mb * 1024 * 1024
        current_chunk_size = 0
        chunk_number = 1
        
        # Create temporary directory for current chunk
        with tempfile.TemporaryDirectory() as temp_dir:
            chunk_zip_path = os.path.join(output_dir, f"{video_name}_chunk_{chunk_number:03d}.zip")
            zip_file = zipfile.ZipFile(chunk_zip_path, 'w', zipfile.ZIP_DEFLATED)
            
            for frame in frames:
                frame_filename = f"frame_{frame['frame_number']:06d}.webp"
                frame_size = len(frame['webp_data'])
                
                # Check if we need to start a new chunk
                if current_chunk_size + frame_size > max_chunk_bytes and current_chunk_size > 0:
                    zip_file.close()
                    backup_files.append(chunk_zip_path)
                    
                    # Start new chunk
                    chunk_number += 1
                    current_chunk_size = 0
                    chunk_zip_path = os.path.join(output_dir, f"{video_name}_chunk_{chunk_number:03d}.zip")
                    zip_file = zipfile.ZipFile(chunk_zip_path, 'w', zipfile.ZIP_DEFLATED)
                
                # Add frame to current chunk
                zip_file.writestr(frame_filename, frame['webp_data'])
                current_chunk_size += frame_size
            
            # Close final chunk
            if current_chunk_size > 0:
                zip_file.close()
                backup_files.append(chunk_zip_path)
        
        # Create metadata file
        metadata_path = os.path.join(output_dir, f"{video_name}_metadata.json")
        metadata = {
            'video_name': video_name,
            'created_at': video['created_at'].isoformat(),
            'total_frames': len(frames),
            'total_chunks': len(backup_files),
            'chunk_files': [os.path.basename(f) for f in backup_files]
        }
        
        async with aiofiles.open(metadata_path, 'w') as f:
            import json
            await f.write(json.dumps(metadata, indent=2))
        
        backup_files.append(metadata_path)
        return backup_files
    
    async def _backup_from_cache(self, output_dir: str) -> List[str]:
        """Create backup from RAM cache"""
        if not self.ram_cache:
            return []
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_path = os.path.join(output_dir, f"cache_backup_{timestamp}.zip")
        
        with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for i, (frame_data, metadata) in enumerate(zip(self.ram_cache, self.cache_metadata)):
                frame_filename = f"cached_frame_{i:06d}.webp"
                zip_file.writestr(frame_filename, frame_data)
        
        return [backup_path]
    
    async def get_video_info(self) -> Optional[Dict[str, Any]]:
        """Get information about current active video"""
        try:
            if not self.is_db_alive or not await self.check_database_health():
                return {
                    'source': 'cache',
                    'frames_count': len(self.ram_cache),
                    'total_size_mb': sum(len(frame) for frame in self.ram_cache) / (1024 * 1024)
                }
            
            async with self.pool.acquire() as conn:
                if not self.current_video_id:
                    video = await conn.fetchrow("""
                        SELECT * FROM videos WHERE status = 'active' ORDER BY created_at DESC LIMIT 1
                    """)
                    if video:
                        self.current_video_id = video['id']
                
                if self.current_video_id:
                    video_info = await conn.fetchrow("""
                        SELECT * FROM videos WHERE id = $1
                    """, self.current_video_id)
                    
                    if video_info:
                        return {
                            'source': 'database',
                            'video_name': video_info['name'],
                            'created_at': video_info['created_at'].isoformat(),
                            'frames_count': video_info['total_frames'],
                            'total_size_mb': video_info['total_size_bytes'] / (1024 * 1024)
                        }
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to get video info: {e}")
            return None
    
    async def close(self):
        """Clean up database connections"""
        if self.pool:
            await self.pool.close()
        logger.info("Database handler closed")


# Global database handler instance
db_handler = DatabaseHandler()

async def get_db_handler() -> DatabaseHandler:
    """Get the global database handler instance"""
    if not db_handler.pool and not db_handler.is_db_alive:
        await db_handler.initialize()
    return db_handler
