# Resource Protection & Chunked Download System

## Overview

This system provides comprehensive protection against RAM overflow and spam attacks with chunked downloading capabilities for memory-efficient operations.

## 🛡️ Protection Features

### 1. RAM Monitoring & Protection
- Real-time RAM usage monitoring
- Automatic operation blocking when RAM is too high
- Configurable thresholds (warning & maximum)
- Wait-for-availability functionality
- Memory-safe decorators

### 2. Rate Limiting & Anti-Spam
- Token bucket algorithm for rate limiting
- Sliding time window
- Configurable call limits per time period
- Automatic request queuing
- Prevents server overload

### 3. Chunked Processing
- Splits large operations into manageable chunks
- Calculates optimal chunk sizes based on available RAM
- Progress tracking per chunk
- Memory cleanup between chunks

### 4. Deferred Downloads
- Queue system for delayed downloads
- Batch processing with rate limiting
- Metadata preservation
- Resume capability

## 📦 Components

### ResourceManager
Main class combining all protection features.

```python
from app.utils.resource_manager import ResourceManager

manager = ResourceManager(
    max_ram_percent=80.0,        # Max RAM usage
    max_requests_per_second=10,  # Rate limit
    max_chunk_size_mb=100.0      # Chunk size
)

# Check resources
if manager.check_resources():
    # Safe to proceed
    pass

# Acquire request slot (rate limiting)
if manager.acquire_request_slot():
    # Make request
    pass

# Get status
status = manager.get_status()
```

### RAMMonitor
Monitors and manages memory usage.

```python
from app.utils.resource_manager import RAMMonitor

monitor = RAMMonitor(max_ram_percent=80.0, warning_percent=70.0)

# Get current usage
usage = monitor.get_ram_usage()  # Returns percentage

# Check if safe
if monitor.is_safe_to_proceed():
    # Proceed with operation
    pass

# Wait for availability
if monitor.wait_for_ram_availability(timeout_seconds=60):
    # RAM is now available
    pass
```

### RateLimiter
Prevents spam and overload.

```python
from app.utils.resource_manager import RateLimiter

# Allow 10 calls per 5 seconds
limiter = RateLimiter(max_calls=10, time_window_seconds=5.0)

# Check if allowed
if limiter.is_allowed():
    # Make call
    pass

# Wait and acquire
if limiter.wait_and_acquire(timeout_seconds=30):
    # Slot acquired
    pass

# Get statistics
stats = limiter.get_stats()
```

### ChunkManager
Calculates optimal chunk sizes.

```python
from app.utils.resource_manager import ChunkManager

manager = ChunkManager(max_chunk_size_mb=100.0)

# Calculate chunks
chunks = manager.calculate_chunks(
    total_items=1000,
    item_size_bytes=1024*1024  # 1MB per item
)

# Returns: [(0, 100), (100, 200), ...]
```

## 🎨 Decorators

### @ram_safe
Protects functions from running when RAM is too high.

```python
from app.utils.resource_manager import ram_safe

@ram_safe(max_ram_percent=80.0, wait_timeout=60)
def memory_intensive_operation():
    # This will only run if RAM < 80%
    # Will wait up to 60s for RAM to become available
    pass
```

### @rate_limit
Limits how often a function can be called.

```python
from app.utils.resource_manager import rate_limit

@rate_limit(max_calls=5, time_window_seconds=10.0)
def download_file():
    # Can only be called 5 times per 10 seconds
    pass
```

## 📸 Enhanced Snapshot Module

### Basic Usage

```python
from app.snap_shot import get_snapshot

# Simple snapshot (auto-detects if chunking needed)
snapshot = get_snapshot(
    cord1=(1983, 1387, 792, 878),
    cord2=(1984, 1388, 91, 177)
)

# Force chunked mode for large areas
snapshot = get_snapshot(
    cord1=(1980, 1385, 0, 0),
    cord2=(1990, 1395, 999, 999),
    use_chunked=True,
    max_tiles_per_chunk=10  # Download 10 tiles at a time
)
```

### Batch Download

```python
from app.snap_shot import get_snapshot_batch

coordinates_list = [
    ((1983, 1387, 792, 878), (1984, 1388, 91, 177)),
    ((1983, 1387, 0, 0), (1983, 1387, 999, 999)),
    # ... more coordinates
]

# Download all with rate limiting
snapshots = get_snapshot_batch(
    coordinates_list,
    delay_between=1.0,  # 1 second between downloads
    max_tiles_per_chunk=10
)
```

### Deferred/Queue Download

```python
from app.snap_shot import SnapshotQueue

# Create queue
queue = SnapshotQueue()

# Add requests
queue.add_snapshot_request(
    cord1=(1983, 1387, 792, 878),
    cord2=(1984, 1388, 91, 177),
    metadata={"name": "area1", "tags": ["test"]}
)

queue.add_snapshot_request(
    cord1=(1985, 1389, 0, 0),
    cord2=(1986, 1390, 999, 999),
    metadata={"name": "area2"}
)

# Process queue later (e.g., during off-peak hours)
results = queue.process_queue(
    max_concurrent=3,
    delay_between=2.0
)

# Results: [(snapshot1, metadata1), (snapshot2, metadata2), ...]
```

### Chunked Tile Download

```python
from app.snap_shot import download_tiles_chunked

# Download tiles one at a time (memory safe)
for x, y, tile_data in download_tiles_chunked(
    TstartX=1983, TstartY=1387,
    TendX=1985, TendY=1389,
    max_tiles_per_chunk=5
):
    # Process tile immediately
    # Memory is freed after each tile
    print(f"Downloaded tile ({x}, {y})")
```

## 📦 Enhanced Data Crawler

### Basic Usage

```python
from app.data_crawler import DataCrawler

crawler = DataCrawler(
    output_dir="backups",
    max_ram_percent=80.0,
    max_chunk_size_mb=100
)

await crawler.initialize()

# Chunked backup (safe for large datasets)
backup_files = await crawler.crawl_and_backup(
    chunk_size_mb=50,
    use_chunked=True,
    defer_large_items=True  # Defer very large items
)

# Process deferred items later
if crawler.deferred_items:
    deferred_file = "backups/deferred_items_20231002_120000.json"
    await crawler.process_deferred_items(deferred_file)
```

## ⚙️ Configuration Examples

### Low RAM System (< 4GB)

```python
manager = ResourceManager(
    max_ram_percent=70.0,        # More conservative
    max_requests_per_second=3,   # Slower rate
    max_chunk_size_mb=50.0       # Smaller chunks
)

snapshot = get_snapshot(
    cord1, cord2,
    use_chunked=True,
    max_tiles_per_chunk=5  # Very small chunks
)
```

### High RAM System (16GB+)

```python
manager = ResourceManager(
    max_ram_percent=85.0,        # Can use more
    max_requests_per_second=20,  # Faster rate
    max_chunk_size_mb=200.0      # Larger chunks
)

snapshot = get_snapshot(
    cord1, cord2,
    use_chunked=False,  # Can load all at once
    max_tiles_per_chunk=50
)
```

### Production Server

```python
manager = ResourceManager(
    max_ram_percent=75.0,        # Leave room for other processes
    max_requests_per_second=10,  # Moderate rate
    max_chunk_size_mb=100.0
)
```

## 🔍 Monitoring

### Check Resources

```python
status = manager.get_status()

print(f"RAM Usage: {status['ram_usage_percent']:.1f}%")
print(f"Available RAM: {status['available_ram_mb']:.0f}MB")
print(f"Rate Limit: {status['rate_limit']['current_calls']}/{status['rate_limit']['max_calls']}")
print(f"Max Chunk Size: {status['max_chunk_size_mb']}MB")
```

### Logging

```python
import logging

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

# All operations now log their status
snapshot = get_snapshot(cord1, cord2)
# Logs: RAM usage, download progress, tile counts, etc.
```

## 🚨 Error Handling

### RAM Overflow Protection

```python
@ram_safe(max_ram_percent=80.0, wait_timeout=60)
def process_large_data():
    try:
        # Your code here
        pass
    except MemoryError as e:
        print(f"RAM limit exceeded: {e}")
        # Handle gracefully
```

### Rate Limit Exceeded

```python
@rate_limit(max_calls=10, time_window_seconds=5.0)
def make_request():
    try:
        # Your code here
        pass
    except RuntimeError as e:
        print(f"Rate limit exceeded: {e}")
        # Wait and retry
```

### Download Failures

```python
try:
    snapshot = get_snapshot(cord1, cord2)
except Exception as e:
    print(f"Download failed: {e}")
    # Use deferred download
    queue.add_snapshot_request(cord1, cord2)
```

## 📊 Performance Tips

### For Small Areas (< 10 tiles)
- Use standard mode: `use_chunked=False`
- Faster, less overhead

### For Medium Areas (10-50 tiles)
- Use chunked mode: `use_chunked=True`
- `max_tiles_per_chunk=10`

### For Large Areas (50+ tiles)
- Use chunked mode: `use_chunked=True`
- `max_tiles_per_chunk=5`
- Consider deferred download
- Process during off-peak hours

### For Batch Operations
- Use `get_snapshot_batch()` with delays
- Use queue system for large batches
- Monitor RAM throughout

## 🔧 Environment Configuration

Add to `.env`:

```properties
# RAM Protection
MAX_RAM_PERCENT=80.0
RAM_WARNING_PERCENT=70.0

# Rate Limiting
MAX_REQUESTS_PER_SECOND=10
REQUEST_TIMEOUT_SECONDS=30

# Chunking
MAX_CHUNK_SIZE_MB=100
MAX_TILES_PER_CHUNK=10

# Delays
DOWNLOAD_DELAY_SECONDS=0.5
BATCH_DELAY_SECONDS=1.0
```

## 🧪 Testing

Run the test suite:

```bash
python debug/test_resource_protection.py
```

Tests include:
- RAM monitoring
- Rate limiting
- Decorators
- Chunk calculations
- Resource manager integration
- Real-world scenarios

## 📈 Benefits

1. **Prevents Crashes**: No more out-of-memory errors
2. **Server Protection**: Rate limiting prevents spam
3. **Scalable**: Works on systems with any RAM size
4. **Efficient**: Minimal overhead when resources available
5. **Flexible**: Configurable for different scenarios
6. **Automatic**: Works transparently with decorators
7. **Resumable**: Deferred downloads can be resumed

## 🎯 Use Cases

### Timelapse Capture
- Large area snapshots without RAM overflow
- Rate-limited downloads to avoid server bans
- Chunked processing for 24/7 operation

### Backup Creation
- Process millions of images in chunks
- Defer large videos for off-peak download
- Monitor RAM during entire backup

### Batch Processing
- Process thousands of snapshots safely
- Queue system for scheduled operations
- Progress tracking and recovery

## ⚠️ Important Notes

1. **Auto-Detection**: Large areas automatically use chunked mode
2. **Exponential Backoff**: Failed requests retry with increasing delays
3. **Memory Cleanup**: Chunks are freed immediately after processing
4. **Thread Safety**: All components are thread-safe
5. **Logging**: All operations log progress and issues

## 🔗 Integration with Existing Code

The protection system integrates seamlessly with existing code:

```python
# Before (unsafe)
snapshot = get_snapshot(cord1, cord2)

# After (protected automatically)
snapshot = get_snapshot(cord1, cord2)
# Now includes RAM checking, rate limiting, chunking

# For explicit control
snapshot = get_snapshot(
    cord1, cord2,
    use_chunked=True,  # Force chunking
    max_tiles_per_chunk=5  # Small chunks
)
```

No code changes needed for basic protection - it's automatic!

---

**Status**: ✅ Production Ready

**Last Updated**: October 2, 2025

**Version**: 1.0.0
