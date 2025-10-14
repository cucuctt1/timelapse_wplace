"""
Capture job - captures frames at intervals, compresses, and saves to database.
"""

import logging
import time
import io
from typing import Optional, Dict, Any, Tuple
from datetime import datetime
from PIL import Image
import numpy as np

from app.snap_shot import get_snapshot

logger = logging.getLogger(__name__)


class CaptureJob:
    """
    Automated job to capture frames at intervals.
    
    Features:
    - Captures frame from source (camera/screen)
    - Compresses image to reduce size
    - Saves to database
    - Runs on configurable interval
    """
    
    def __init__(
        self,
        db_handler,
        image_compressor,
        interval_seconds: int = 300,  # 5 minutes default
        target_quality: int = 85,
        target_size_kb: Optional[int] = None,
        compression_format: str = 'JPEG',
        snapshot_cord1: Optional[Tuple[int, int, int, int]] = None,
        snapshot_cord2: Optional[Tuple[int, int, int, int]] = None,
        snapshot_use_chunked: bool = True,
        snapshot_max_tiles_per_chunk: int = 10
    ):
        """
        Initialize capture job.
        
        Args:
            db_handler: DatabaseHandler instance
            image_compressor: ImageCompressor instance
            interval_seconds: Capture interval in seconds
            target_quality: JPEG quality (0-100)
            target_size_kb: Target file size in KB (optional)
            compression_format: Image format (JPEG, PNG, WebP)
            snapshot_cord1: Optional starting coordinates (tile_x, tile_y, px_x, px_y)
            snapshot_cord2: Optional ending coordinates (tile_x, tile_y, px_x, px_y)
            snapshot_use_chunked: Whether to download tiles in chunks
            snapshot_max_tiles_per_chunk: Max tiles per chunk when chunked
        """
        self.db = db_handler
        self.compressor = image_compressor
        self.interval_seconds = interval_seconds
        self.target_quality = target_quality
        self.target_size_kb = target_size_kb
        self.compression_format = compression_format
        self.running = False
        self.capture_count = 0
        self.last_capture_time = None

        self.snapshot_cord1 = snapshot_cord1
        self.snapshot_cord2 = snapshot_cord2
        self.snapshot_use_chunked = snapshot_use_chunked
        self.snapshot_max_tiles_per_chunk = snapshot_max_tiles_per_chunk
        self.snapshot_enabled = snapshot_cord1 is not None and snapshot_cord2 is not None
        
        logger.info(f"CaptureJob initialized: interval={interval_seconds}s, quality={target_quality}")
        if self.snapshot_enabled:
            logger.info(
                "Snapshot capture enabled with coordinates %s -> %s (chunked=%s, max_tiles_per_chunk=%d)",
                self.snapshot_cord1,
                self.snapshot_cord2,
                snapshot_use_chunked,
                snapshot_max_tiles_per_chunk
            )
    
    def capture_frame(self) -> Optional[np.ndarray]:
        """
        Capture a frame from the source.
        
        Override this method to implement your capture logic
        (camera, screen capture, etc.)
        
        Returns:
            Numpy array (H, W, 3) in RGB format, or None if capture failed
        """
        if self.snapshot_enabled:
            try:
                logger.info("Capturing snapshot frame via protected downloader")
                snapshot = get_snapshot(
                    cord1=self.snapshot_cord1,
                    cord2=self.snapshot_cord2,
                    use_chunked=self.snapshot_use_chunked,
                    max_tiles_per_chunk=self.snapshot_max_tiles_per_chunk
                )
                logger.info(
                    "Snapshot capture successful: shape=%s, size=%.2f MB",
                    snapshot.shape,
                    snapshot.nbytes / (1024 * 1024)
                )
                return snapshot
            except Exception as exc:
                logger.error(f"Snapshot capture failed: {exc}")

        # TODO: Implement actual capture logic
        # Example for screen capture:
        # from PIL import ImageGrab
        # screenshot = ImageGrab.grab()
        # return np.array(screenshot)

        # Fallback: return a test pattern
        width, height = 1920, 1080
        image = Image.new('RGB', (width, height), color=(50, 100, 150))
        return np.array(image)
    
    def process_and_save(self, frame: np.ndarray) -> Optional[int]:
        """
        Compress and save frame to database.
        
        Args:
            frame: Numpy array image
        
        Returns:
            Image ID if saved successfully, None otherwise
        """
        try:
            # Convert to PIL Image
            if isinstance(frame, np.ndarray):
                image = Image.fromarray(frame)
            else:
                image = frame
            
            if image.mode in ("RGBA", "LA", "P") and self.compression_format.upper() == 'JPEG':
                logger.debug(
                    "Converting image from %s to RGB to support JPEG output", image.mode
                )
                image = image.convert('RGB')

            width, height = image.size
            
            # Compress image
            if self.target_size_kb:
                compressed_data, final_quality, compression_ratio = \
                    self.compressor.compress_image_to_target_size(
                        image,
                        target_size_kb=self.target_size_kb,
                        format=self.compression_format
                    )
            else:
                compressed_data, compression_ratio = \
                    self.compressor.compress_image(
                        image,
                        quality=self.target_quality,
                        format=self.compression_format
                    )
                final_quality = self.target_quality
            
            # Convert to bytes for storage
            original_bytes = io.BytesIO()
            image.save(original_bytes, format='PNG')
            original_bytes.seek(0)
            
            # Save to database
            image_id = self.db.add_image(
                image_data=original_bytes.getvalue(),
                compressed_data=compressed_data,
                width=width,
                height=height,
                format=self.compression_format,
                quality=final_quality,
                timestamp=datetime.now(),
                metadata={
                    'compression_ratio': compression_ratio,
                    'compressed_size': len(compressed_data),
                    'original_size': len(original_bytes.getvalue()),
                    'capture_interval': self.interval_seconds
                }
            )
            
            self.capture_count += 1
            self.last_capture_time = datetime.now()
            
            logger.info(
                f"Captured and saved image {image_id}: "
                f"{width}x{height}, {len(compressed_data)/1024:.1f}KB, "
                f"ratio={compression_ratio:.2f}x"
            )
            
            return image_id
            
        except Exception as e:
            logger.error(f"Failed to process and save frame: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def run_once(self) -> bool:
        """
        Run one capture cycle.
        
        Returns:
            True if successful, False otherwise
        """
        try:
            # Capture frame
            frame = self.capture_frame()
            if frame is None:
                logger.warning("Frame capture returned None")
                return False
            
            # Process and save
            image_id = self.process_and_save(frame)
            
            return image_id is not None
            
        except Exception as e:
            logger.error(f"Capture cycle failed: {e}")
            return False
    
    def run_continuous(self, max_captures: Optional[int] = None):
        """
        Run continuous capture loop.
        
        Args:
            max_captures: Maximum number of captures (None = infinite)
        """
        self.running = True
        captures = 0
        
        logger.info(f"Starting continuous capture (interval={self.interval_seconds}s)")
        
        try:
            while self.running:
                # Run capture
                success = self.run_once()
                
                if success:
                    captures += 1
                    logger.debug(f"Capture {captures} completed")
                    
                    # Check if reached max
                    if max_captures and captures >= max_captures:
                        logger.info(f"Reached max captures: {max_captures}")
                        break
                
                # Wait for next interval
                if self.running:
                    time.sleep(self.interval_seconds)
                    
        except KeyboardInterrupt:
            logger.info("Capture interrupted by user")
        except Exception as e:
            logger.error(f"Capture loop error: {e}")
        finally:
            self.running = False
            logger.info(f"Capture stopped. Total captures: {captures}")
    
    def stop(self):
        """Stop the continuous capture."""
        logger.info("Stopping capture job...")
        self.running = False
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get capture statistics.
        
        Returns:
            Dictionary with stats
        """
        return {
            'running': self.running,
            'capture_count': self.capture_count,
            'last_capture_time': self.last_capture_time,
            'interval_seconds': self.interval_seconds,
            'target_quality': self.target_quality,
            'compression_format': self.compression_format,
            'snapshot_enabled': self.snapshot_enabled,
            'snapshot_coordinates': {
                'cord1': self.snapshot_cord1,
                'cord2': self.snapshot_cord2
            } if self.snapshot_enabled else None
        }


if __name__ == "__main__":
    # Test capture job
    from app.database import DatabaseHandler
    from app.utils.image_compress import compress_image, compress_image_to_target_size
    
    print("="*60)
    print("CAPTURE JOB TEST")
    print("="*60)
    
    # Create mock compressor
    class MockCompressor:
        def compress_image(self, image, quality=85, format='JPEG'):
            img_bytes = io.BytesIO()
            image.save(img_bytes, format=format, quality=quality)
            compressed = img_bytes.getvalue()
            ratio = 1.0
            return compressed, ratio
        
        def compress_image_to_target_size(self, image, target_size_kb=100, format='JPEG'):
            img_bytes = io.BytesIO()
            image.save(img_bytes, format=format, quality=85)
            compressed = img_bytes.getvalue()
            return compressed, 85, 1.0
    
    try:
        db = DatabaseHandler()
        compressor = MockCompressor()
        
        job = CaptureJob(
            db_handler=db,
            image_compressor=compressor,
            interval_seconds=5,  # 5 seconds for testing
            target_quality=85
        )
        
        print(f"✓ CaptureJob created")
        print(f"  Interval: {job.interval_seconds}s")
        print(f"  Quality: {job.target_quality}")
        
        # Run one capture
        print("\nRunning single capture...")
        success = job.run_once()
        
        if success:
            print("✓ Capture successful!")
            stats = job.get_stats()
            print(f"  Captures: {stats['capture_count']}")
            print(f"  Last capture: {stats['last_capture_time']}")
        else:
            print("✗ Capture failed")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
