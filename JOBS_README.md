# Job System Documentation

## Overview

The job system provides automated background tasks for the timelapse application. It handles frame capture, video caching, and complete video building on configurable intervals.

## Architecture

```
app/jobs/
├── __init__.py           # Module exports
├── capture_job.py        # CaptureJob - captures frames at intervals
├── cache_job.py          # CacheVideoJob - builds cache videos every N frames
├── build_job.py          # BuildVideoJob - builds complete videos periodically
└── job_scheduler.py      # JobScheduler - coordinates all jobs
```

## Jobs

### 1. CaptureJob

**Purpose**: Captures frames at regular intervals, compresses them, and saves to database.

**Features**:
- Configurable capture interval
- Image compression with quality control
- Target size compression (optional)
- Multiple format support (JPEG, PNG, WebP)
- Automatic database storage
- Optional protected snapshot capture based on coordinate ranges

**Configuration** (.env):
```properties
CAPTURE_INTERVAL_SECONDS=300    # Capture every 5 minutes
CAPTURE_QUALITY=85              # JPEG quality (0-100)
CAPTURE_TARGET_SIZE_KB=500      # Optional target size in KB
CAPTURE_FORMAT=JPEG             # Image format
CORD_START=1983, 1387, 492, 260 # Tile/pixel start (tile_x, tile_y, px_x, px_y)
CORD_END=1984, 1387, 391, 863   # Tile/pixel end   (tile_x, tile_y, px_x, px_y)
CAPTURE_USE_CHUNKED=true        # Use chunked downloads for safety
CAPTURE_MAX_TILES_PER_CHUNK=10  # Tiles per chunk when chunked
```

**Usage**:
```python
from app.jobs import CaptureJob
from app.database import DatabaseHandler

db = DatabaseHandler()
compressor = ImageCompressor()  # Your compressor instance

job = CaptureJob(
    db_handler=db,
    image_compressor=compressor,
    interval_seconds=300,
    target_quality=85
)

# Run once
job.run_once()

# Run continuously
job.run_continuous(max_captures=100)

# Get stats
stats = job.get_stats()
print(f"Captures: {stats['capture_count']}")
```

---

### 2. CacheVideoJob

**Purpose**: Automatically builds cache videos every N frames for quick preview.

**Features**:
- Monitors frame count
- Builds cache video when threshold reached
- Compresses videos to reduce size
- Updates cache automatically

**Configuration** (.env):
```properties
FRAMES_PER_CACHE_VIDEO=100     # Build cache every 100 frames
CACHE_VIDEO_FPS=30             # Cache video FPS
CACHE_VIDEO_WIDTH=auto         # Use 'auto' to match source width (or set explicit pixels)
CACHE_VIDEO_HEIGHT=auto        # Use 'auto' to match source height (or set explicit pixels)
```

**Usage**:
```python
from app.jobs import CacheVideoJob
from app.database import DatabaseHandler
from app.video import VideoBuilder, VideoCacheManager

db = DatabaseHandler()
builder = VideoBuilder(fps=30)
cache_mgr = VideoCacheManager()

job = CacheVideoJob(
    db_handler=db,
    video_builder=builder,
    cache_manager=cache_mgr,
    frames_per_cache=100
)

# Check if cache should be built
if job.should_build_cache():
    cache_id = job.build_cache_video()
    print(f"Cache built: {cache_id}")

# Or use run_check which does both
success = job.run_check()
```

---

### 3. BuildVideoJob

**Purpose**: Builds complete, compressed videos from all frames in database.

**Features**:
- Builds video from all database frames
- High-quality compression (CRF-based)
- Saves as permanent built video
- Updates cache with built video
- Optional auto-cleanup of old images

**Configuration** (.env):
```properties
BUILD_INTERVAL_HOURS=24         # Build complete video every 24 hours
BUILD_VIDEO_FPS=30              # Final video FPS
BUILD_VIDEO_WIDTH=1920          # Final video width
BUILD_VIDEO_HEIGHT=1080         # Final video height
BUILD_VIDEO_CRF=23              # Compression quality (18-28, lower=better)
BUILD_AUTO_CLEANUP=true         # Auto cleanup old images
BUILD_CLEANUP_DAYS=30           # Keep images for 30 days
```

**Usage**:
```python
from app.jobs import BuildVideoJob
from app.database import DatabaseHandler
from app.video import VideoBuilder, VideoCacheManager, BuiltVideoManager

db = DatabaseHandler()
builder = VideoBuilder(fps=30)
cache_mgr = VideoCacheManager()
built_mgr = BuiltVideoManager()

job = BuildVideoJob(
    db_handler=db,
    video_builder=builder,
    cache_manager=cache_mgr,
    built_manager=built_mgr,
    compression_crf=23
)

# Build complete video
video_id = job.build_complete_video(
    name="My Timelapse",
    tags=['daily', '2024']
)

print(f"Video built: {video_id}")
```

---

### 4. JobScheduler

**Purpose**: Coordinates all jobs and runs them automatically.

**Features**:
- Runs capture job at intervals
- Checks cache job after each capture
- Schedules periodic complete builds
- Thread-safe background execution
- Comprehensive statistics

**Configuration** (.env):
```properties
# Uses all the above settings plus:
# Automatically coordinates capture, cache, and build intervals
```

**Usage**:
```python
from app.jobs import JobScheduler
from app.jobs.job_scheduler import create_scheduler_from_config

# Load config from environment
import os
from dotenv import load_dotenv
load_dotenv()


def parse_dimension(var_name: str) -> int | None:
    value = os.getenv(var_name, '').strip().lower()
    if value in ('', 'auto', 'original', 'source', '0'):
        return None
    return int(value)


def parse_coordinate(var_name: str):
    parts = [p.strip() for p in os.getenv(var_name, '').split(',') if p.strip()]
    if len(parts) != 4:
        return None
    return tuple(int(p) for p in parts)


def parse_bool(var_name: str, default: bool) -> bool:
    raw = os.getenv(var_name)
    if raw is None:
        return default
    return raw.strip().lower() in {'1', 'true', 'yes', 'on'}


cord_start = parse_coordinate('CORD_START')
cord_end = parse_coordinate('CORD_END')

config = {
    'capture_interval': int(os.getenv('CAPTURE_INTERVAL_SECONDS', '300')),
    'target_quality': int(os.getenv('CAPTURE_QUALITY', '85')),
    'frames_per_cache': int(os.getenv('FRAMES_PER_CACHE_VIDEO', '100')),
    'video_fps': int(os.getenv('CACHE_VIDEO_FPS', '30')),
    'video_width': parse_dimension('CACHE_VIDEO_WIDTH'),
    'video_height': parse_dimension('CACHE_VIDEO_HEIGHT'),
    'capture_coordinates': (cord_start, cord_end) if cord_start and cord_end else None,
    'capture_use_chunked': parse_bool('CAPTURE_USE_CHUNKED', True),
    'capture_max_tiles_per_chunk': int(os.getenv('CAPTURE_MAX_TILES_PER_CHUNK', '10') or '10'),
    'build_interval_hours': int(os.getenv('BUILD_INTERVAL_HOURS', '24'))
}

# Create scheduler
scheduler = create_scheduler_from_config(config)

# Run in foreground
scheduler.run_continuous()

# Or run in background
scheduler.start_background()

# Get stats
scheduler.print_stats()

# Stop
scheduler.stop()
```

---

## Complete Workflow

```
1. CAPTURE JOB (every N seconds)
   ├─ Capture frame from source
   ├─ Compress image
   └─ Save to database
        ↓
2. CACHE JOB (every N frames)
   ├─ Get recent N frames from DB
   ├─ Build video from frames
   ├─ Compress video
   └─ Cache for quick access
        ↓
3. BUILD JOB (every N hours)
   ├─ Get ALL frames from DB
   ├─ Build complete video
   ├─ High-quality compression
   ├─ Save as permanent video
   ├─ Update cache with built video
   └─ Cleanup old images (optional)
```

---

## Configuration Examples

### High-Quality Setup (Production)
```properties
# Capture every 5 minutes
CAPTURE_INTERVAL_SECONDS=300
CAPTURE_QUALITY=90
CAPTURE_FORMAT=JPEG

# Cache every 100 frames (8.3 hours)
FRAMES_PER_CACHE_VIDEO=100
CACHE_VIDEO_FPS=30
CACHE_VIDEO_WIDTH=1920
CACHE_VIDEO_HEIGHT=1080

# Build complete video daily
BUILD_INTERVAL_HOURS=24
BUILD_VIDEO_CRF=20  # High quality
BUILD_AUTO_CLEANUP=true
BUILD_CLEANUP_DAYS=30
```

### Fast Capture Setup (Testing)
```properties
# Capture every minute
CAPTURE_INTERVAL_SECONDS=60
CAPTURE_QUALITY=85
CAPTURE_TARGET_SIZE_KB=300  # Limit size

# Cache every 30 frames (30 minutes)
FRAMES_PER_CACHE_VIDEO=30
CACHE_VIDEO_FPS=30

# Build every 6 hours
BUILD_INTERVAL_HOURS=6
BUILD_VIDEO_CRF=23
```

### Low-Resource Setup (Minimal)
```properties
# Capture every 15 minutes
CAPTURE_INTERVAL_SECONDS=900
CAPTURE_QUALITY=75
CAPTURE_TARGET_SIZE_KB=200
CAPTURE_FORMAT=WebP  # Better compression

# Cache every 50 frames
FRAMES_PER_CACHE_VIDEO=50
CACHE_VIDEO_WIDTH=1280
CACHE_VIDEO_HEIGHT=720  # Lower resolution

# Build weekly
BUILD_INTERVAL_HOURS=168
BUILD_VIDEO_CRF=28  # More compression
BUILD_AUTO_CLEANUP=true
BUILD_CLEANUP_DAYS=7  # Keep only 1 week
```

---

## Video Compression

### Quality Settings

The job system uses **CRF (Constant Rate Factor)** for video compression:

- **CRF 18-20**: Near-lossless, very large files
- **CRF 23** (default): High quality, good balance
- **CRF 26-28**: Good quality, smaller files
- **CRF 30+**: Low quality, very small files

### Compression Process

1. **Capture**: Images compressed with JPEG/WebP
2. **Cache Video**: Moderate compression for quick preview
3. **Built Video**: High-quality compression with CRF

Example sizes for 100 frames (1920x1080):
- Uncompressed: ~300 MB
- CRF 20: ~50 MB (6x compression)
- CRF 23: ~35 MB (8.5x compression)
- CRF 28: ~20 MB (15x compression)

---

## Integration with Server

### Flask Integration

```python
from flask import Flask, jsonify
from app.jobs.job_scheduler import create_scheduler_from_config

app = Flask(__name__)

# Create and start scheduler
config = load_config_from_env()
scheduler = create_scheduler_from_config(config)
scheduler.start_background()

@app.route('/jobs/stats')
def job_stats():
    """Get job statistics."""
    return jsonify(scheduler.get_stats())

@app.route('/jobs/capture/now', methods=['POST'])
def capture_now():
    """Trigger immediate capture."""
    success = scheduler.capture_job.run_once()
    return jsonify({'success': success})

@app.route('/jobs/build/now', methods=['POST'])
def build_now():
    """Trigger immediate video build."""
    video_id = scheduler.build_job.build_complete_video()
    return jsonify({'video_id': video_id})

# Cleanup on shutdown
@app.teardown_appcontext
def shutdown_scheduler(error=None):
    scheduler.stop()
```

---

## Testing

Run the test suite:

```bash
python debug/test_jobs.py
```

Expected output:
```
✓ PASS: Config Loading
✓ PASS: Capture Job
✓ PASS: Cache Video Job
✓ PASS: Build Video Job
✓ PASS: Job Scheduler
Total: 5/5 tests passed
🎉 All tests passed!
```

---

## Monitoring

### Get Statistics

```python
# Get comprehensive stats
stats = scheduler.get_stats()

print(f"Running: {stats['running']}")
print(f"Cycles: {stats['cycle_count']}")
print(f"Captures: {stats['capture']['capture_count']}")
print(f"Cache builds: {stats['cache']['cache_builds']}")
print(f"Complete builds: {stats['build']['builds_count']}")
```

### Print Formatted Stats

```python
scheduler.print_stats()
```

Output:
```
============================================================
JOB SCHEDULER STATISTICS
============================================================
Status: Running
Cycles completed: 42
Last build: 2024-01-15 14:30:00
Build interval: 24h

CAPTURE JOB:
  Captures: 42
  Last capture: 2024-01-15 15:00:00
  Interval: 300s
  Quality: 85

CACHE JOB:
  Cache builds: 0
  Frames until next: 58
  Frames per cache: 100

BUILD JOB:
  Complete builds: 1
  Resolution: 1920x1080
  FPS: 30
============================================================
```

---

## Troubleshooting

### Issue: Capture job not running

**Check**:
1. Database connection
2. Image compressor initialized
3. Capture interval configuration

**Fix**:
```python
# Test capture once
success = capture_job.run_once()
if not success:
    print("Check logs for errors")
```

### Issue: Cache video not building

**Check**:
1. Frame count threshold
2. Database has enough images

**Fix**:
```python
# Check current frame count
stats = cache_job.get_stats()
print(f"Frames until next: {stats['frames_until_next_cache']}")

# Lower threshold for testing
cache_job.frames_per_cache = 10
```

### Issue: Video build fails

**Check**:
1. Enough images in database (need at least 5)
2. Images are valid
3. OpenCV is installed

**Fix**:
```python
# Validate images first
images = db.get_latest_images(limit=100)
validation = builder.validate_images(images)
print(f"Valid: {validation['valid_images']}/{validation['total_images']}")
```

### Issue: High memory usage

**Solutions**:
1. Reduce video resolution
2. Process fewer frames at once
3. Enable auto-cleanup
4. Lower cache threshold

```properties
# Lower resource usage
CACHE_VIDEO_WIDTH=1280
CACHE_VIDEO_HEIGHT=720
FRAMES_PER_CACHE_VIDEO=50
BUILD_AUTO_CLEANUP=true
BUILD_CLEANUP_DAYS=7
```

---

## Performance Tips

1. **Optimize Capture Interval**: Balance between quality and storage
2. **Use WebP Format**: Better compression than JPEG
3. **Enable Auto-Cleanup**: Prevent database bloat
4. **Lower Cache Threshold**: More frequent small caches vs fewer large ones
5. **Adjust CRF**: Higher CRF = smaller files, faster processing

---

## Advanced Usage

### Custom Capture Source

```python
class MyCaptureJob(CaptureJob):
    def capture_frame(self):
        """Override to implement custom capture."""
        # Example: screen capture
        from PIL import ImageGrab
        screenshot = ImageGrab.grab()
        return np.array(screenshot)
        
        # Example: camera capture
        # import cv2
        # cap = cv2.VideoCapture(0)
        # ret, frame = cap.read()
        # return cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
```

### Custom Video Compression

```python
class MyBuildJob(BuildVideoJob):
    def _compress_video(self, video_bytes):
        """Override for custom compression."""
        # Use ffmpeg for better compression
        import subprocess
        # ... ffmpeg commands ...
        return compressed_bytes
```

---

## Future Enhancements

- [ ] GPU-accelerated video encoding
- [ ] Multiple capture sources
- [ ] Scheduled builds (specific times)
- [ ] Email/webhook notifications
- [ ] Progress callbacks
- [ ] Retry logic for failed jobs
- [ ] Job queue system
- [ ] Distributed processing

---

For more information, see:
- **VIDEO_MODULE_README.md**: Video building documentation
- **DATABASE_MODULE_README.md**: Database operations
- **.env**: Configuration reference
