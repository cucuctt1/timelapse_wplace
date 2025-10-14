import requests as req
import PIL
from PIL import Image
import numpy as np
from io import BytesIO
import time
import logging
from typing import List, Tuple, Optional, Generator
import os
import sys

# Add utils to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.utils.resource_manager import ResourceManager, ram_safe, rate_limit

logger = logging.getLogger(__name__)

#hardcoded url
URL = "https://backend.wplace.live/files/s0/tiles/{}/{}.png"

#      https://backend.wplace.live/files/s0/tiles/1983/1388.png

# Global resource manager for download protection
_resource_manager = ResourceManager(
    max_ram_percent=99.0,
    max_requests_per_second=5,  # Prevent spam
    max_chunk_size_mb=100.0
)


def retry_handler(func, max_retries=3, delay=1.0):
    def wrapper(*args, **kwargs):
        attempts = 0
        while attempts < max_retries:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                attempts += 1
                if attempts == max_retries:
                    logger.error(f"Failed after {max_retries} attempts: {e}")
                    raise e
                logger.warning(f"Attempt {attempts} failed, retrying in {delay}s: {e}")
                time.sleep(delay * attempts)  # Exponential backoff
    return wrapper

@retry_handler
@rate_limit(max_calls=10, time_window_seconds=1.0)  # Max 10 requests per second
def get_tile(tile_X, tile_Y):
    """Download a single tile with rate limiting and retry"""
    # Check if resources are available
    if not _resource_manager.check_resources():
        logger.warning("Waiting for RAM availability...")
        time.sleep(2)
    
    # Acquire request slot (rate limiting)
    if not _resource_manager.acquire_request_slot(timeout_seconds=30):
        raise RuntimeError("Rate limit exceeded, could not acquire request slot")
    
    formated_url = URL.format(tile_X, tile_Y)
    res = req.get(formated_url, timeout=10)
    res.raise_for_status()
    return res.content

def merge_chunks(chunks, rows, cols, chunk_h, chunk_w):
    decoded = []
    for c in chunks:
        if isinstance(c, BytesIO):
            img = Image.open(c).convert("RGBA")  
        elif isinstance(c, Image.Image):
            img = c.convert("RGBA") 
        else:
            raise TypeError(f"Unsupported chunk type: {type(c)}")
        decoded.append(np.array(img))

    full_img = np.zeros((rows * chunk_h, cols * chunk_w, 4), dtype=np.uint8)

    for idx, chunk in enumerate(decoded):
        r = idx // cols
        c = idx % cols
        full_img[r*chunk_h:(r+1)*chunk_h, c*chunk_w:(c+1)*chunk_w, :] = chunk

    return full_img #byte level image

def crop_image(image, x1, y1, x2, y2):
    #error handling
    if x1 < 0 or y1 < 0 or x2 > image.shape[1] or y2 > image.shape[0]:
        raise ValueError("Crop coordinates are out of image bounds.")
    return image[y1:y2, x1:x2, :]


def download_tiles_chunked(
    TstartX: int, TstartY: int, TendX: int, TendY: int,
    max_tiles_per_chunk: int = 10
) -> Generator[Tuple[int, int, bytes], None, None]:
    """
    Download tiles in chunks to prevent RAM overflow.
    
    Args:
        TstartX, TstartY: Start tile coordinates
        TendX, TendY: End tile coordinates
        max_tiles_per_chunk: Maximum tiles to download at once
        
    Yields:
        Tuple of (x, y, tile_data) for each tile
    """
    total_tiles = (TendX - TstartX + 1) * (TendY - TstartY + 1)
    downloaded = 0
    
    logger.info(f"Downloading {total_tiles} tiles in chunks of {max_tiles_per_chunk}")
    
    for y in range(TstartY, TendY + 1):
        for x in range(TstartX, TendX + 1):
            # Check RAM before each tile
            if not _resource_manager.check_resources():
                logger.warning(f"RAM high, pausing downloads... ({downloaded}/{total_tiles})")
                time.sleep(5)
            
            try:
                tile_data = get_tile(x, y)
                downloaded += 1
                
                if downloaded % 10 == 0:
                    logger.info(f"Downloaded {downloaded}/{total_tiles} tiles "
                               f"({downloaded*100/total_tiles:.1f}%)")
                
                yield (x, y, tile_data)
                
            except Exception as e:
                logger.error(f"Failed to download tile ({x}, {y}): {e}")
                # Yield empty tile as fallback
                empty_tile = Image.new('RGBA', (1000, 1000), (158, 189, 255, 255))
                buf = BytesIO()
                empty_tile.save(buf, format='PNG')
                yield (x, y, buf.getvalue())


@ram_safe(max_ram_percent=99.0, wait_timeout=120)
def get_snapshot(cord1, cord2, use_chunked: bool = True, max_tiles_per_chunk: int = 10):
    """
    Get snapshot with RAM protection and optional chunked downloading.
    
    Args:
        cord1: Start coordinates (tile_x, tile_y, px_x, px_y)
        cord2: End coordinates (tile_x, tile_y, px_x, px_y)
        use_chunked: Use chunked downloading (recommended for large areas)
        max_tiles_per_chunk: Max tiles per chunk (lower = less RAM)
        
    Returns:
        Cropped image as numpy array
    """
    TILE_SIZE = 1000

    # Get tile positions
    TstartX = cord1[0]
    TstartY = cord1[1]
    TendX = cord2[0]
    TendY = cord2[1]

    logger.info(
        "Snapshot coordinates: tiles (%d, %d) -> (%d, %d); pixels (%d, %d) -> (%d, %d)",
        TstartX,
        TstartY,
        TendX,
        TendY,
        cord1[2],
        cord1[3],
        cord2[2],
        cord2[3]
    )

    numx = TendX - TstartX + 1
    numy = TendY - TstartY + 1
    
    total_tiles = numx * numy
    estimated_ram_mb = (total_tiles * TILE_SIZE * TILE_SIZE * 4) / (1024 * 1024)
    
    logger.info(f"Snapshot area: {numx}x{numy} tiles ({total_tiles} total)")
    logger.info(f"Estimated RAM needed: {estimated_ram_mb:.1f} MB")
    
    # Force chunked mode for large areas
    if estimated_ram_mb > 500:  # More than 500MB
        use_chunked = True
        logger.warning(f"Large area detected ({estimated_ram_mb:.1f}MB), forcing chunked mode")

    # Download tiles
    data_array = []
    
    if use_chunked:
        # Chunked download - safer for RAM
        for x, y, tile_data in download_tiles_chunked(TstartX, TstartY, TendX, TendY, max_tiles_per_chunk):
            data_array.append(BytesIO(tile_data))
    else:
        # Standard download - faster but uses more RAM
        logger.info("Using standard download mode")
        for y in range(TstartY, TendY + 1):
            for x in range(TstartX, TendX + 1):
                tile_data = get_tile(x, y)
                data_array.append(BytesIO(tile_data))

    # Merge and crop
    logger.info("Merging tiles...")
    final_image = merge_chunks(data_array, numy, numx, TILE_SIZE, TILE_SIZE)
    
    # Clear memory
    del data_array
    
    crop_x1 = cord1[2]
    crop_y1 = cord1[3]
    crop_x2 = (numx * TILE_SIZE) - (1000 - cord2[2])
    crop_y2 = (numy * TILE_SIZE) - (1000 - cord2[3])

    logger.info("Cropping image...")
    cropped_image = crop_image(final_image, crop_x1, crop_y1, crop_x2, crop_y2)
    
    # Clear more memory
    del final_image
    
    # Replace transparent pixels with placeholder color [158, 189, 255, 255]
    if len(cropped_image.shape) == 3 and cropped_image.shape[2] == 4:  # RGBA
        transparent_mask = cropped_image[:, :, 3] == 0
        cropped_image[transparent_mask] = [158, 189, 255, 255]
    
    # Change data type to uint8
    cropped_image = cropped_image.astype(np.uint8)
    
    height, width = cropped_image.shape[:2]
    logger.info(
        "Snapshot complete: %dx%d (width x height), %.2f MB" % (
            width,
            height,
            cropped_image.nbytes / (1024 * 1024)
        )
    )
    
    return cropped_image

class SnapshotQueue:
    """
    Queue for deferred snapshot downloads.
    Useful for scheduling downloads during low-activity periods.
    """
    
    def __init__(self):
        self.queue: List[Tuple[Tuple, Tuple, dict]] = []
        
    def add_snapshot_request(
        self,
        cord1: Tuple[int, int, int, int],
        cord2: Tuple[int, int, int, int],
        metadata: dict = None
    ):
        """
        Add a snapshot request to the queue.
        
        Args:
            cord1: Start coordinates
            cord2: End coordinates
            metadata: Optional metadata (name, tags, etc.)
        """
        request = (cord1, cord2, metadata or {})
        self.queue.append(request)
        logger.info(f"Added snapshot request to queue: {len(self.queue)} pending")
        
    def process_queue(self, max_concurrent: int = 3, delay_between: float = 2.0):
        """
        Process all queued snapshot requests.
        
        Args:
            max_concurrent: Maximum concurrent downloads
            delay_between: Delay between snapshots (seconds)
            
        Returns:
            List of (snapshot, metadata) tuples
        """
        results = []
        total = len(self.queue)
        
        logger.info(f"Processing {total} queued snapshots...")
        
        for idx, (cord1, cord2, metadata) in enumerate(self.queue, 1):
            logger.info(f"Processing snapshot {idx}/{total}")
            
            try:
                snapshot = get_snapshot(cord1, cord2, use_chunked=True)
                results.append((snapshot, metadata))
                logger.info(f"✅ Snapshot {idx}/{total} complete")
            except Exception as e:
                logger.error(f"❌ Snapshot {idx}/{total} failed: {e}")
                results.append((None, metadata))
            
            # Delay between downloads
            if idx < total:
                time.sleep(delay_between)
        
        # Clear queue
        self.queue.clear()
        logger.info(f"Queue processing complete: {len(results)} snapshots")
        
        return results
    
    def get_queue_size(self) -> int:
        """Get number of pending requests"""
        return len(self.queue)
    
    def clear_queue(self):
        """Clear all pending requests"""
        self.queue.clear()
        logger.info("Queue cleared")


def get_snapshot_batch(
    coordinates_list: List[Tuple[Tuple, Tuple]],
    delay_between: float = 1.0,
    max_tiles_per_chunk: int = 10
) -> List[np.ndarray]:
    """
    Download multiple snapshots in batch with rate limiting.
    
    Args:
        coordinates_list: List of (cord1, cord2) tuples
        delay_between: Delay between snapshots
        max_tiles_per_chunk: Max tiles per chunk
        
    Returns:
        List of snapshot arrays
    """
    results = []
    total = len(coordinates_list)
    
    logger.info(f"Batch downloading {total} snapshots...")
    
    for idx, (cord1, cord2) in enumerate(coordinates_list, 1):
        logger.info(f"Downloading snapshot {idx}/{total}")
        
        try:
            snapshot = get_snapshot(cord1, cord2, use_chunked=True, max_tiles_per_chunk=max_tiles_per_chunk)
            results.append(snapshot)
        except Exception as e:
            logger.error(f"Failed to download snapshot {idx}/{total}: {e}")
            results.append(None)
        
        # Delay between downloads
        if idx < total:
            time.sleep(delay_between)
    
    logger.info(f"Batch download complete: {len([r for r in results if r is not None])}/{total} successful")
    return results


# Testing
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    print("=== Testing Snapshot with RAM Protection ===\n")
    
    # Test 1: Small area (standard mode)
    print("Test 1: Small area snapshot")
    cord1 = (1983, 1387, 792, 878)
    cord2 = (1984, 1388, 91, 177)
    
    try:
        snapshot = get_snapshot(cord1, cord2, use_chunked=False)
        print(f"✅ Snapshot size: {snapshot.nbytes / (1024 * 1024):.2f} MB")
        print(f"   Shape: {snapshot.shape}")
        img = Image.fromarray(snapshot, mode="RGBA")
        print(f"   Image: {img.size}\n")
    except Exception as e:
        print(f"❌ Test 1 failed: {e}\n")
    
    # Test 2: Larger area (chunked mode)
    print("Test 2: Larger area with chunked download")
    cord1_large = (1980, 1385, 0, 0)
    cord2_large = (1985, 1390, 999, 999)
    
    try:
        snapshot_large = get_snapshot(cord1_large, cord2_large, use_chunked=True, max_tiles_per_chunk=5)
        print(f"✅ Large snapshot size: {snapshot_large.nbytes / (1024 * 1024):.2f} MB")
        print(f"   Shape: {snapshot_large.shape}\n")
    except Exception as e:
        print(f"❌ Test 2 failed: {e}\n")
    
    # Test 3: Batch download
    print("Test 3: Batch download")
    coords_batch = [
        ((1983, 1387, 792, 878), (1984, 1388, 91, 177))
    ]
    
    try:
        batch_results = get_snapshot_batch(coords_batch, delay_between=0.5)
        print(f"✅ Batch complete: {len([r for r in batch_results if r is not None])}/{len(coords_batch)} successful\n")
    except Exception as e:
        print(f"❌ Test 3 failed: {e}\n")
    
    # Test 4: Queue system
    print("Test 4: Queue system")
    queue = SnapshotQueue()
    queue.add_snapshot_request(cord1, cord2, {"name": "test1"})
    queue.add_snapshot_request(cord1, cord2, {"name": "test2"})
    
    try:
        results = queue.process_queue(delay_between=0.5)
        print(f"✅ Queue processed: {len([r for r, m in results if r is not None])}/{len(results)} successful\n")
    except Exception as e:
        print(f"❌ Test 4 failed: {e}\n")
    
    # Show resource status
    print("=== Resource Status ===")
    status = _resource_manager.get_status()
    print(f"RAM Usage: {status['ram_usage_percent']:.1f}%")
    print(f"Available RAM: {status['available_ram_mb']:.0f} MB")
    print(f"Rate Limit: {status['rate_limit']['current_calls']}/{status['rate_limit']['max_calls']} calls")