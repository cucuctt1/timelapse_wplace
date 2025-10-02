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
import cv2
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
        
        # Debug mode settings
        self.debug_mode = os.getenv('DEBUG_MODE', 'false').lower() == 'true'
        self.debug_disable_ram_limits = os.getenv('DEBUG_DISABLE_RAM_LIMITS', 'false').lower() == 'true'
        
        # Memory limits (disabled in debug mode)
        if self.debug_mode and self.debug_disable_ram_limits:
            self.max_db_size_mb = 10000  # 10GB for local testing
            self.max_ram_frames = 1000   # 1000 frame cache for local testing
            logger.info("🐛 DEBUG MODE: RAM limits disabled for local testing")
        else:
            self.max_db_size_mb = 1000  # 1GB database limit (1000MB)
            self.max_ram_frames = 20    # 20 frame RAM cache limit (reduced for 200MB total)
            
        self.max_chunk_size_mb = 50  # 50MB per zip chunk
        self.video_rebuild_interval = 20  # Rebuild video every 20 frames
        
        # RAM cache for when database is unavailable
        self.ram_cache = deque(maxlen=self.max_ram_frames)
        self.cache_metadata = deque(maxlen=self.max_ram_frames)
        
        # Video cache for RAM mode
        self.cached_video_data = None
        self.cached_video_frames = 0
        
        # Database connection pool
        self.pool: Optional[asyncpg.Pool] = None
        self.is_db_alive = False
        
        # Current video session
        self.current_video_id = None
        
        # Video processing
        self.last_video_rebuild_frame = 0
        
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
            
            # Video cache table for pre-built videos
            await conn.execute("""
                CREATE TABLE IF NOT EXISTS video_cache (
                    id SERIAL PRIMARY KEY,
                    video_id INTEGER REFERENCES videos(id) ON DELETE CASCADE,
                    video_data BYTEA NOT NULL,
                    frame_count INTEGER NOT NULL,
                    last_frame_number INTEGER NOT NULL,
                    video_format VARCHAR(10) DEFAULT 'mp4',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    file_size_bytes INTEGER NOT NULL
                )
            """)
            
            # Create indexes for better performance
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_frames_video_id ON frames(video_id)
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_frames_timestamp ON frames(timestamp)
            """)
            await conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_video_cache_video_id ON video_cache(video_id)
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
    
    def _replace_transparent_pixels(self, image_array: np.ndarray) -> np.ndarray:
        """
        Replace transparent pixels with placeholder color [158, 189, 255, 255]
        
        Args:
            image_array: NumPy array representing the image
            
        Returns:
            Modified image array with replaced transparent pixels
        """
        if len(image_array.shape) == 3 and image_array.shape[2] == 4:  # RGBA
            # Create mask for transparent pixels (alpha == 0)
            transparent_mask = image_array[:, :, 3] == 0
            # Replace with placeholder color
            image_array[transparent_mask] = [158, 189, 255, 255]
        
        return image_array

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
            # Replace transparent pixels first
            image_array = self._replace_transparent_pixels(image_array.copy())
            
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
                
                # Check if we need to rebuild video
                await self._check_video_rebuild(conn, frame_number)
                
                logger.debug(f"Frame saved to database (compressed: {frame_data['compressed_size']} bytes)")
                return True
                
        except Exception as e:
            logger.error(f"Database save failed: {e}")
            # Fallback to cache
            return self._save_frame_to_cache(frame_data)
    
    def _save_frame_to_cache(self, frame_data: Dict[str, Any]) -> bool:
        """Save frame to RAM cache when database is unavailable"""
        try:
            # Check if cache will be full
            was_full = len(self.ram_cache) >= self.max_ram_frames
            
            # Add to cache (automatically removes oldest if at capacity)
            self.ram_cache.append(frame_data['webp_data'])
            self.cache_metadata.append({
                'timestamp': frame_data['timestamp'],
                'original_size': frame_data['original_size'],
                'compressed_size': frame_data['compressed_size'],
                'metadata': frame_data['metadata']
            })
            
            # Log with appropriate level
            cache_info = f"({len(self.ram_cache)}/{self.max_ram_frames})"
            if was_full:
                logger.info(f"💾 Frame saved to RAM cache {cache_info} - oldest frame removed")
            else:
                logger.info(f"💾 Frame saved to RAM cache {cache_info}")
                
            return True
            
        except Exception as e:
            logger.error(f"❌ RAM cache save failed: {e}")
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
    
    async def _check_video_rebuild(self, conn, current_frame_number: int):
        """Check if video needs rebuilding and trigger if necessary"""
        try:
            if (current_frame_number - self.last_video_rebuild_frame) >= self.video_rebuild_interval:
                await self._rebuild_video_cache(conn)
                self.last_video_rebuild_frame = current_frame_number
                logger.info(f"Video rebuilt at frame {current_frame_number}")
        except Exception as e:
            logger.error(f"Video rebuild check failed: {e}")
    
    async def _rebuild_video_cache(self, conn):
        """Rebuild video cache from current frames"""  
        try:
            if not self.current_video_id:
                return
                
            # Get all frames for current video
            frames = await conn.fetch("""
                SELECT webp_data, frame_number FROM frames 
                WHERE video_id = $1 
                ORDER BY frame_number ASC
            """, self.current_video_id)
            
            if len(frames) < 1:  # Need at least 1 frame for video (even static image as video)
                logger.warning("⚠️ No frames available for video building")
                return
            
            # Generate video using memory-efficient processing
            video_data = await self._create_video_from_frames(frames)
            
            if video_data:
                # Delete old video cache
                await conn.execute("""
                    DELETE FROM video_cache WHERE video_id = $1
                """, self.current_video_id)
                
                # Insert new video cache
                await conn.execute("""
                    INSERT INTO video_cache (video_id, video_data, frame_count, 
                                           last_frame_number, file_size_bytes)
                    VALUES ($1, $2, $3, $4, $5)
                """, self.current_video_id, video_data, len(frames), 
                    frames[-1]['frame_number'], len(video_data))
                
                logger.info(f"Video cache updated: {len(frames)} frames, {len(video_data)} bytes")
                
        except Exception as e:
            logger.error(f"Video cache rebuild failed: {e}")
    
    async def _create_video_from_frames(self, frames) -> bytes:
        """
        Create video from frames using app.py working method
        Memory-efficient processing with proper video format
        """
        try:
            import io
            import tempfile
            from PIL import Image
            
            logger.info(f"🎬 Creating video from {len(frames)} frames using working app.py method")
            
            if len(frames) == 0:
                logger.warning("⚠️ No frames provided for video creation")
                return None
            
            # Create temporary video file
            temp_video = tempfile.NamedTemporaryFile(suffix='.mp4', delete=False)
            temp_video_path = temp_video.name
            temp_video.close()
            
            video_writer = None
            processed_count = 0
            target_fps = int(os.getenv('TARGET_FPS', 30))
            
            try:
                for frame_data in frames:
                    try:
                        # Get WebP data
                        webp_data = frame_data['webp_data']
                        
                        # Convert WebP to PIL Image
                        img_buffer = io.BytesIO(webp_data)
                        pil_image = Image.open(img_buffer)
                        
                        # Convert RGBA to RGB with background color if needed
                        if pil_image.mode == 'RGBA':
                            # Create background color (same as app.py: #9EBDFF)
                            rgb_img = Image.new('RGB', pil_image.size, (158, 189, 255))
                            rgb_img.paste(pil_image, mask=pil_image.split()[3])  # Use alpha channel as mask
                            pil_image = rgb_img
                        elif pil_image.mode != 'RGB':
                            pil_image = pil_image.convert('RGB')
                        
                        # Try OpenCV approach first, fallback to PIL if needed
                        try:
                            # Convert PIL to OpenCV format (RGB → BGR)
                            frame = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
                            
                            # Initialize video writer with first frame
                            if video_writer is None:
                                height, width = frame.shape[:2]
                                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                                video_writer = cv2.VideoWriter(temp_video_path, fourcc, target_fps, (width, height))
                                logger.info(f"📹 Video writer initialized: {width}x{height} @ {target_fps} fps")
                            
                            # Write frame to video
                            video_writer.write(frame)
                            
                        except Exception as cv_error:
                            logger.warning(f"⚠️ OpenCV failed, using PIL fallback: {cv_error}")
                            # Fallback: collect frames for GIF creation
                            if not hasattr(self, '_fallback_frames'):
                                self._fallback_frames = []
                            self._fallback_frames.append(pil_image)
                            video_writer = 'fallback'  # Signal fallback mode
                        processed_count += 1
                        
                        # Progress logging for larger videos
                        if processed_count % 10 == 0:
                            logger.info(f"📹 Processed {processed_count}/{len(frames)} frames")
                        
                    except Exception as frame_error:
                        logger.warning(f"⚠️ Skipped corrupted frame: {frame_error}")
                        continue
                
                # Handle video creation completion
                if video_writer == 'fallback':
                    # Use PIL GIF fallback
                    logger.info("🔄 Using PIL GIF fallback for video creation")
                    if hasattr(self, '_fallback_frames') and self._fallback_frames:
                        output_buffer = io.BytesIO()
                        
                        # Create GIF from collected frames
                        duration = max(33, int(1000 / target_fps))  # Calculate duration from FPS
                        
                        if len(self._fallback_frames) == 1:
                            # Single frame GIF
                            self._fallback_frames[0].save(
                                output_buffer,
                                format='GIF',
                                save_all=False,
                                duration=1000,
                                optimize=True
                            )
                        else:
                            # Multi-frame GIF
                            self._fallback_frames[0].save(
                                output_buffer,
                                format='GIF',
                                save_all=True,
                                append_images=self._fallback_frames[1:],
                                duration=duration,
                                loop=0,
                                optimize=True
                            )
                        
                        # Clean up fallback frames
                        del self._fallback_frames
                        
                        video_bytes = output_buffer.getvalue()
                        logger.info(f"🎬 GIF video created successfully: {len(video_bytes)} bytes")
                        return video_bytes
                    else:
                        logger.error("❌ No fallback frames collected")
                        return None
                        
                elif video_writer:
                    # OpenCV video creation
                    video_writer.release()
                    logger.info(f"✅ MP4 video file created: {processed_count} frames processed")
                    
                    # Read the created video file as bytes
                    if os.path.exists(temp_video_path) and os.path.getsize(temp_video_path) > 0:
                        with open(temp_video_path, 'rb') as f:
                            video_bytes = f.read()
                        
                        # Clean up temporary file
                        os.unlink(temp_video_path)
                        
                        logger.info(f"🎬 MP4 video created successfully: {len(video_bytes)} bytes")
                        return video_bytes
                    else:
                        logger.error("❌ Video file was not created or is empty")
                        return None
                else:
                    logger.error("❌ No video writer was initialized")
                    return None
                    
            except Exception as video_error:
                logger.error(f"❌ Video creation error: {video_error}")
                # Clean up on error
                if video_writer and video_writer != 'fallback':
                    video_writer.release()
                if os.path.exists(temp_video_path):
                    os.unlink(temp_video_path)
                # Clean up fallback frames if they exist
                if hasattr(self, '_fallback_frames'):
                    del self._fallback_frames
                return None
            
        except Exception as e:
            logger.error(f"❌ Video creation failed: {e}")
            import traceback
            logger.error(f"Traceback: {traceback.format_exc()}")
            return None
    
    async def _rebuild_video_from_cache(self) -> bool:
        """Build video from RAM cache frames"""
        try:
            if len(self.ram_cache) < 1:
                logger.warning("⚠️ Not enough frames in RAM cache for video")
                return False
            
            logger.info(f"🎬 Creating video from {len(self.ram_cache)} cached frames")
            
            # Convert RAM cache to frame format expected by video creation
            frames = []
            for i, (timestamp, webp_data) in enumerate(self.ram_cache):
                frames.append({
                    'webp_data': webp_data,
                    'frame_number': i + 1
                })
            
            # Create video data
            video_data = await self._create_video_from_frames(frames)
            
            if video_data:
                # Store video data in memory (since DB is not available)
                self.cached_video_data = video_data
                self.cached_video_frames = len(frames)
                logger.info(f"✅ Video cached in memory: {len(frames)} frames, {len(video_data)} bytes")
                return True
            else:
                logger.error("❌ Failed to create video data")
                return False
                
        except Exception as e:
            logger.error(f"❌ RAM cache video rebuild failed: {e}")
            return False
    
    async def get_video_cache(self) -> Optional[bytes]:
        """Get cached video data"""
        try:
            # Try database first
            if self.is_db_alive and await self.check_database_health():
                async with self.pool.acquire() as conn:
                    if not self.current_video_id:
                        return None
                        
                    video_cache = await conn.fetchrow("""
                        SELECT video_data FROM video_cache 
                        WHERE video_id = $1 
                        ORDER BY created_at DESC 
                        LIMIT 1
                    """, self.current_video_id)
                    
                    return video_cache['video_data'] if video_cache else None
            
            # Fallback to RAM cached video
            elif self.cached_video_data:
                logger.info(f"📹 Returning cached video from RAM ({self.cached_video_frames} frames)")
                return self.cached_video_data
            
            else:
                logger.warning("⚠️ No video cache available in database or RAM")
                return None
                
        except Exception as e:
            logger.error(f"Failed to get video cache: {e}")
            return None
    
    async def get_database_usage(self) -> Dict[str, Any]:
        """Get database usage statistics"""
        try:
            if not self.is_db_alive or not await self.check_database_health():
                return {
                    'total_size_mb': 0,
                    'max_size_mb': self.max_db_size_mb,
                    'usage_percentage': 0,
                    'frames_count': len(self.ram_cache),
                    'storage_mode': 'cache'
                }
                
            async with self.pool.acquire() as conn:
                # Get total size of all data
                frames_size = await conn.fetchval("""
                    SELECT COALESCE(SUM(compressed_size_bytes), 0) FROM frames
                """) or 0
                
                video_cache_size = await conn.fetchval("""
                    SELECT COALESCE(SUM(file_size_bytes), 0) FROM video_cache
                """) or 0
                
                total_frames = await conn.fetchval("""
                    SELECT COUNT(*) FROM frames
                """) or 0
                
                total_size_bytes = frames_size + video_cache_size
                total_size_mb = total_size_bytes / (1024 * 1024)
                usage_percentage = (total_size_mb / self.max_db_size_mb) * 100
                
                return {
                    'total_size_mb': round(total_size_mb, 2),
                    'max_size_mb': self.max_db_size_mb,
                    'usage_percentage': round(usage_percentage, 1),
                    'frames_count': total_frames,
                    'storage_mode': 'database',
                    'frames_size_mb': round(frames_size / (1024 * 1024), 2),
                    'video_cache_size_mb': round(video_cache_size / (1024 * 1024), 2)
                }
                
        except Exception as e:
            logger.error(f"Failed to get database usage: {e}")
            return {
                'total_size_mb': 0,
                'max_size_mb': self.max_db_size_mb,
                'usage_percentage': 0,
                'frames_count': 0,
                'storage_mode': 'error'
            }
    
    async def force_rebuild_video(self) -> bool:
        """Force rebuild video cache"""
        try:
            # Check if database is available
            if self.is_db_alive and await self.check_database_health():
                logger.info("📀 Using database mode for video rebuild")
                async with self.pool.acquire() as conn:
                    await self._rebuild_video_cache(conn)
                    return True
            
            # Fallback: Try to build video from RAM cache
            elif len(self.ram_cache) >= 1:  # Allow video with just 1 frame
                logger.info(f"💾 Building video from RAM cache ({len(self.ram_cache)} frames)")
                success = await self._rebuild_video_from_cache()
                if success:
                    logger.info("✅ Video built from RAM cache successfully")
                    return True
                else:
                    logger.error("❌ Failed to build video from RAM cache")
                    return False
            else:
                logger.warning(f"⚠️ No frames available for video building (RAM cache: {len(self.ram_cache)})")
                return False
                
        except Exception as e:
            logger.error(f"❌ Force video rebuild failed: {e}")
            return False
    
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
