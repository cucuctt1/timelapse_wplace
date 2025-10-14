# Resource Protection - Quick Reference

## 🚀 Quick Start

### Install Dependencies
```bash
pip install psutil  # Already in requirements.txt
```

### Basic Usage

```python
from app.snap_shot import get_snapshot

# Automatic protection (recommended)
snapshot = get_snapshot(cord1=(1983, 1387, 792, 878), 
                       cord2=(1984, 1388, 91, 177))
```

That's it! Protection is automatic.

## 📖 Common Use Cases

### 1. Download Single Snapshot (Protected)
```python
from app.snap_shot import get_snapshot

snapshot = get_snapshot(
    cord1=(1983, 1387, 792, 878),
    cord2=(1984, 1388, 91, 177)
)
# Auto-detects RAM needs, uses chunking if needed
```

### 2. Download Large Area (Force Chunking)
```python
snapshot = get_snapshot(
    cord1=(1980, 1385, 0, 0),
    cord2=(1990, 1395, 999, 999),
    use_chunked=True,
    max_tiles_per_chunk=5  # Small chunks = safer
)
```

### 3. Batch Download Multiple Areas
```python
from app.snap_shot import get_snapshot_batch

coords = [
    ((1983, 1387, 792, 878), (1984, 1388, 91, 177)),
    ((1985, 1389, 0, 0), (1986, 1390, 999, 999)),
]

snapshots = get_snapshot_batch(
    coords,
    delay_between=1.0  # 1 second between downloads
)
```

### 4. Queue for Later (Deferred Downloads)
```python
from app.snap_shot import SnapshotQueue

queue = SnapshotQueue()

# Add to queue
queue.add_snapshot_request(cord1, cord2, metadata={"name": "area1"})
queue.add_snapshot_request(cord3, cord4, metadata={"name": "area2"})

# Process during off-peak hours
results = queue.process_queue(delay_between=2.0)
```

### 5. Protect Your Own Function
```python
from app.utils.resource_manager import ram_safe, rate_limit

@ram_safe(max_ram_percent=80.0)
@rate_limit(max_calls=5, time_window_seconds=1.0)
def my_function():
    # Your code here
    # Automatically protected from RAM overflow and spam
    pass
```

### 6. Manual Resource Checking
```python
from app.utils.resource_manager import ResourceManager

manager = ResourceManager(
    max_ram_percent=80.0,
    max_requests_per_second=10
)

# Check before operation
if manager.check_resources():
    # Safe to proceed
    snapshot = get_snapshot(cord1, cord2)

# Get status
status = manager.get_status()
print(f"RAM: {status['ram_usage_percent']:.1f}%")
```

## ⚙️ Configuration Presets

### Low RAM System (< 4GB)
```python
from app.utils.resource_manager import ResourceManager

manager = ResourceManager(
    max_ram_percent=70.0,
    max_requests_per_second=3,
    max_chunk_size_mb=50
)

snapshot = get_snapshot(cord1, cord2, use_chunked=True, max_tiles_per_chunk=3)
```

### Medium RAM System (4-8GB)
```python
manager = ResourceManager(
    max_ram_percent=80.0,
    max_requests_per_second=10,
    max_chunk_size_mb=100
)

snapshot = get_snapshot(cord1, cord2, use_chunked=True, max_tiles_per_chunk=10)
```

### High RAM System (16GB+)
```python
manager = ResourceManager(
    max_ram_percent=85.0,
    max_requests_per_second=20,
    max_chunk_size_mb=200
)

snapshot = get_snapshot(cord1, cord2, use_chunked=False)  # Can load all at once
```

## 🎯 API Cheat Sheet

### ResourceManager
```python
manager = ResourceManager(max_ram_percent, max_requests_per_second, max_chunk_size_mb)
manager.check_resources()                    # Returns bool
manager.acquire_request_slot(timeout)        # Returns bool
manager.get_status()                         # Returns dict
manager.log_status()                         # Logs to console
```

### RAMMonitor
```python
monitor = RAMMonitor(max_ram_percent, warning_percent)
monitor.get_ram_usage()                      # Returns float (%)
monitor.get_available_ram_mb()               # Returns float (MB)
monitor.is_safe_to_proceed()                 # Returns bool
monitor.wait_for_ram_availability(timeout)   # Returns bool
```

### RateLimiter
```python
limiter = RateLimiter(max_calls, time_window_seconds)
limiter.is_allowed()                         # Returns bool
limiter.wait_and_acquire(timeout)            # Returns bool
limiter.get_stats()                          # Returns dict
```

### ChunkManager
```python
manager = ChunkManager(max_chunk_size_mb)
chunks = manager.calculate_chunks(total_items, item_size_bytes)  # Returns list of tuples
```

### Decorators
```python
@ram_safe(max_ram_percent, wait_timeout)
def my_func():
    pass

@rate_limit(max_calls, time_window_seconds)
def my_func():
    pass
```

### Snapshot Functions
```python
get_snapshot(cord1, cord2, use_chunked, max_tiles_per_chunk)
get_snapshot_batch(coordinates_list, delay_between, max_tiles_per_chunk)
download_tiles_chunked(TstartX, TstartY, TendX, TendY, max_tiles_per_chunk)
```

### SnapshotQueue
```python
queue = SnapshotQueue()
queue.add_snapshot_request(cord1, cord2, metadata)
results = queue.process_queue(max_concurrent, delay_between)
queue.get_queue_size()
queue.clear_queue()
```

## 🔍 Troubleshooting

### Problem: Out of Memory Error
```python
# Solution: Use smaller chunks
snapshot = get_snapshot(cord1, cord2, use_chunked=True, max_tiles_per_chunk=3)
```

### Problem: Rate Limited / Banned
```python
# Solution: Increase delays
snapshots = get_snapshot_batch(coords, delay_between=2.0)

# Or use queue
queue.process_queue(delay_between=3.0)
```

### Problem: Slow Downloads
```python
# Solution 1: Increase chunk size (if you have RAM)
snapshot = get_snapshot(cord1, cord2, max_tiles_per_chunk=20)

# Solution 2: Use standard mode (small areas only)
snapshot = get_snapshot(cord1, cord2, use_chunked=False)
```

### Problem: Need to Resume Failed Downloads
```python
# Use deferred system
crawler = DataCrawler()
await crawler.crawl_and_backup(defer_large_items=True)

# Later, resume:
await crawler.process_deferred_items("deferred_items_20231002_120000.json")
```

## 📊 Monitoring

### Check Current RAM
```python
from app.utils.resource_manager import RAMMonitor

monitor = RAMMonitor()
print(f"RAM: {monitor.get_ram_usage():.1f}%")
print(f"Available: {monitor.get_available_ram_mb():.0f}MB")
```

### Check Rate Limit Status
```python
from app.utils.resource_manager import RateLimiter

limiter = RateLimiter(max_calls=10, time_window_seconds=1.0)
stats = limiter.get_stats()
print(f"Calls: {stats['current_calls']}/{stats['max_calls']}")
```

### Full Status
```python
manager = ResourceManager()
status = manager.get_status()
print(status)
```

## 🧪 Testing

```bash
# Run protection tests
python debug/test_resource_protection.py

# Expected output: 6/6 tests passing
```

## 💡 Tips

1. **Auto-detection works**: Just call `get_snapshot()` without parameters
2. **Start conservative**: Use smaller chunks, increase as needed
3. **Monitor logs**: Enable logging to see what's happening
4. **Use queue for large batches**: Better than running all at once
5. **Test with your data**: Run tests with your actual coordinates

## 📚 Full Documentation

- **Complete Guide**: `RESOURCE_PROTECTION_README.md`
- **Implementation Details**: `RESOURCE_PROTECTION_COMPLETE.md`
- **Source Code**: `app/utils/resource_manager.py`
- **Tests**: `debug/test_resource_protection.py`

## ⚡ Performance

| Operation | Memory | Speed | Recommendation |
|-----------|--------|-------|----------------|
| Small area (< 10 tiles) | Low | Fast | Standard mode |
| Medium area (10-50 tiles) | Medium | Medium | Chunked (10 per chunk) |
| Large area (50+ tiles) | High | Slower | Chunked (5 per chunk) |
| Batch download | Varies | Slower | Use queue system |

## 🔗 Integration Examples

### With Flask
```python
from flask import Flask
from app.snap_shot import get_snapshot

app = Flask(__name__)

@app.route('/snapshot')
def snapshot():
    snap = get_snapshot(cord1, cord2)
    # Protected automatically
    return {"status": "success"}
```

### With FastAPI
```python
from fastapi import FastAPI
from app.snap_shot import get_snapshot

app = FastAPI()

@app.get("/snapshot")
async def snapshot():
    snap = get_snapshot(cord1, cord2)
    # Protected automatically
    return {"status": "success"}
```

### With Capture Job
```python
from app.jobs.capture_job import CaptureJob
from app.snap_shot import get_snapshot

class MyCapture(CaptureJob):
    def capture_frame(self):
        return get_snapshot(self.cord1, self.cord2)
        # Protected automatically
```

---

**Quick Help**: See `RESOURCE_PROTECTION_README.md` for detailed documentation

**Version**: 1.0.0
**Status**: ✅ Production Ready
