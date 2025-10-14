# Video Module Documentation

## Overview

The video module provides comprehensive functionality for building, caching, and managing timelapse videos. It consists of three main components:

1. **VideoBuilder** - Creates timelapse videos from image sequences
2. **VideoCacheManager** - Manages temporary/cached videos with LRU cleanup
3. **BuiltVideoManager** - Manages permanent/final video storage

## Architecture

```
app/video/
├── __init__.py           # Module exports
├── builder.py            # VideoBuilder class
├── cache_manager.py      # VideoCacheManager class
└── built_manager.py      # BuiltVideoManager class
```

## VideoBuilder

### Purpose
Builds timelapse videos from sequences of images using OpenCV.

### Features
- Multiple codec support (mp4v, h264, xvid)
- Configurable FPS (frames per second)
- Resolution control
- Image validation
- Video size estimation
- Transition effects (planned)

### Usage

```python
from app.video import VideoBuilder

# Create builder
builder = VideoBuilder(fps=30, codec='mp4v')

# Build from image dictionaries
images = [
    {'data': image_bytes_1, 'timestamp': datetime_1},
    {'data': image_bytes_2, 'timestamp': datetime_2},
    # ...
]

video_bytes, metadata = builder.build_from_images(
    images=images,
    width=1920,
    height=1080
)

# Metadata includes:
# - frame_count
# - duration_seconds
# - fps, codec, width, height
# - images_processed, images_successful
# - built_at timestamp
```

### Methods

#### `build_from_images(images, width, height, transition=None, metadata=None)`
Build video from list of image dictionaries.

**Parameters:**
- `images`: List of dicts with 'data' key containing image bytes
- `width`: Output video width (default: 1920)
- `height`: Output video height (default: 1080)
- `transition`: Optional transition effect ('fade', 'slide', None)
- `metadata`: Optional metadata dict

**Returns:** `(video_bytes, metadata_dict)`

#### `build_from_file_paths(file_paths, width, height)`
Build video from list of image file paths.

#### `validate_images(images)`
Validate image sequence before building.

**Returns:** Validation report with:
- `total_images`, `valid_images`, `invalid_images`
- `errors`: List of error messages
- `warnings`: List of warnings (time gaps, etc.)

#### `estimate_video_size(image_count, width, height, duration_seconds=None)`
Estimate final video file size in bytes.

### Example

```python
from app.video import VideoBuilder
from datetime import datetime

# Create test images
images = []
for i in range(100):
    with open(f'frame_{i}.jpg', 'rb') as f:
        images.append({
            'data': f.read(),
            'timestamp': datetime.now()
        })

# Validate first
builder = VideoBuilder(fps=30)
validation = builder.validate_images(images)

if validation['valid_images'] == len(images):
    # Build video
    video_bytes, metadata = builder.build_from_images(
        images=images,
        width=1920,
        height=1080
    )
    
    print(f"Video built: {len(video_bytes)} bytes")
    print(f"Duration: {metadata['duration_seconds']:.2f}s")
    print(f"Frames: {metadata['frame_count']}")
```

---

## VideoCacheManager

### Purpose
Manages cached/temporary videos with automatic LRU cleanup and expiration.

### Features
- Automatic cache key generation
- TTL (time to live) support
- Size-based LRU cleanup
- Expiration handling
- Cache statistics

### Usage

```python
from app.video import VideoCacheManager
from datetime import datetime

# Create manager
manager = VideoCacheManager(
    max_cache_size_gb=10.0,  # Max 10 GB cache
    max_cache_age_days=7     # Keep for 7 days
)

# Build cache key
start = datetime(2024, 1, 1, 12, 0, 0)
end = datetime(2024, 1, 1, 13, 0, 0)
cache_key = manager.build_cache_key(start, end, 1920, 1080, 30)
# Result: "timelapse_20240101_120000_20240101_130000_1920x1080_30fps"

# Cache a video
cache_id = manager.cache_video(
    cache_key=cache_key,
    video_data=video_bytes,
    metadata={'source': 'daily_build'},
    ttl_hours=48  # Cache for 48 hours
)

# Retrieve from cache
cached = manager.get_cached_video(cache_key)
if cached:
    video_data = cached['data']
    print(f"Cache hit! Size: {len(video_data)} bytes")
else:
    print("Cache miss - need to rebuild video")
```

### Methods

#### `cache_video(cache_key, video_data, metadata=None, ttl_hours=None)`
Cache a video with given key.

**Returns:** Cache ID

#### `get_cached_video(cache_key)`
Retrieve cached video by key.

**Returns:** Video dict or None if not found/expired

#### `get_cached_video_data(cache_key)`
Get just the video bytes.

**Returns:** Video bytes or None

#### `build_cache_key(start_time, end_time, width, height, fps)`
Build standardized cache key from video parameters.

**Returns:** Cache key string

#### `cleanup_expired()`
Remove expired cached videos.

**Returns:** Number of videos removed

#### `cleanup_lru(keep_count=10)`
Keep only the most recently accessed videos.

#### `get_cache_stats()`
Get cache statistics.

**Returns:** Dict with:
- `cached_video_count`
- `cache_size_bytes`, `cache_size_mb`, `cache_size_gb`
- `cache_usage_percent`
- `max_cache_size_gb`, `max_cache_age_days`

### Example Workflow

```python
from app.video import VideoBuilder, VideoCacheManager
from datetime import datetime

builder = VideoBuilder(fps=30)
cache_manager = VideoCacheManager()

# Check cache first
cache_key = cache_manager.build_cache_key(
    start_time, end_time, 1920, 1080, 30
)

video_bytes = cache_manager.get_cached_video_data(cache_key)

if not video_bytes:
    # Cache miss - build video
    print("Building new video...")
    video_bytes, metadata = builder.build_from_images(images, 1920, 1080)
    
    # Cache for later
    cache_manager.cache_video(
        cache_key=cache_key,
        video_data=video_bytes,
        ttl_hours=24
    )
else:
    print("Using cached video!")
```

---

## BuiltVideoManager

### Purpose
Manages permanent/final video storage with metadata, tagging, and search.

### Features
- Permanent video storage
- Metadata management
- Tagging system
- Search by name/tags
- Time range queries
- Import/export functionality

### Usage

```python
from app.video import BuiltVideoManager
from datetime import datetime

# Create manager
manager = BuiltVideoManager()

# Save a built video
video_id = manager.save_built_video(
    name="January 2024 Timelapse",
    video_data=video_bytes,
    start_time=datetime(2024, 1, 1, 0, 0, 0),
    end_time=datetime(2024, 1, 31, 23, 59, 59),
    metadata={
        'fps': 30,
        'resolution': '1920x1080',
        'codec': 'h264'
    },
    tags=['monthly', '2024', 'full-month']
)

print(f"Video saved with ID: {video_id}")
```

### Methods

#### `save_built_video(name, video_data, start_time, end_time, metadata=None, tags=None)`
Save a built video permanently.

**Returns:** Video ID

#### `get_video(video_id)`
Get video by ID.

**Returns:** Video dict or None

#### `get_video_by_name(name)`
Get video by name.

#### `get_video_data(video_id)`
Get just the video bytes.

#### `list_videos(limit=50, offset=0, order_by='created_at')`
List built videos with pagination.

**Parameters:**
- `order_by`: Sort field ('created_at', 'name', 'size_bytes')

#### `list_videos_by_time_range(start_time, end_time)`
List videos covering a specific time range.

#### `search_videos(query)`
Search videos by name or tags.

#### `update_metadata(video_id, metadata)`
Update video metadata.

#### `add_tags(video_id, tags)`
Add tags to a video.

#### `delete_video(video_id)`
Delete a built video.

#### `export_video(video_id, output_path)`
Export video to file.

#### `import_video(name, file_path, start_time, end_time, metadata=None)`
Import video from file.

#### `get_storage_stats()`
Get storage statistics.

**Returns:** Dict with:
- `video_count`
- `total_size_bytes`, `total_size_mb`, `total_size_gb`
- `average_size_mb`

### Example Workflow

```python
from app.video import VideoBuilder, BuiltVideoManager
from datetime import datetime

builder = VideoBuilder(fps=30)
manager = BuiltVideoManager()

# Build video
video_bytes, metadata = builder.build_from_images(images, 1920, 1080)

# Save permanently
video_id = manager.save_built_video(
    name="Daily Timelapse - 2024-01-15",
    video_data=video_bytes,
    start_time=start_time,
    end_time=end_time,
    metadata=metadata,
    tags=['daily', '2024', 'january']
)

# Later: search and retrieve
results = manager.search_videos('january')
for video in results:
    print(f"Found: {video['name']}")
    
# Export to file
manager.export_video(video_id, '/path/to/export.mp4')
```

---

## Complete Example: Full Pipeline

```python
from app.video import VideoBuilder, VideoCacheManager, BuiltVideoManager
from app.database import DatabaseHandler
from datetime import datetime, timedelta

# Initialize components
db = DatabaseHandler()
builder = VideoBuilder(fps=30, codec='mp4v')
cache = VideoCacheManager(max_cache_size_gb=5.0)
videos = BuiltVideoManager()

# Define time range
start_time = datetime(2024, 1, 1, 0, 0, 0)
end_time = datetime(2024, 1, 1, 23, 59, 59)

# Step 1: Build cache key
cache_key = cache.build_cache_key(start_time, end_time, 1920, 1080, 30)
print(f"Cache key: {cache_key}")

# Step 2: Check cache
video_data = cache.get_cached_video_data(cache_key)

if video_data:
    print("✓ Using cached video")
else:
    print("✗ Cache miss - building video...")
    
    # Step 3: Get images from database
    images = db.get_images_by_time_range(start_time, end_time)
    print(f"Retrieved {len(images)} images")
    
    # Step 4: Validate images
    validation = builder.validate_images(images)
    print(f"Valid images: {validation['valid_images']}/{validation['total_images']}")
    
    if validation['valid_images'] == 0:
        print("✗ No valid images!")
        exit(1)
    
    # Step 5: Build video
    video_data, build_metadata = builder.build_from_images(
        images=images,
        width=1920,
        height=1080
    )
    print(f"✓ Video built: {len(video_data)} bytes")
    print(f"  Duration: {build_metadata['duration_seconds']:.2f}s")
    print(f"  Frames: {build_metadata['frame_count']}")
    
    # Step 6: Cache the video
    cache.cache_video(
        cache_key=cache_key,
        video_data=video_data,
        metadata=build_metadata,
        ttl_hours=24
    )
    print("✓ Video cached")

# Step 7: Save as permanent video
video_id = videos.save_built_video(
    name=f"Daily Timelapse - {start_time.strftime('%Y-%m-%d')}",
    video_data=video_data,
    start_time=start_time,
    end_time=end_time,
    tags=['daily', start_time.strftime('%Y'), start_time.strftime('%B').lower()]
)
print(f"✓ Video saved permanently (ID: {video_id})")

# Step 8: Get storage stats
stats = videos.get_storage_stats()
print(f"\nStorage stats:")
print(f"  Total videos: {stats['video_count']}")
print(f"  Total size: {stats['total_size_gb']:.2f} GB")

# Step 9: Export video
export_path = f"timelapse_{start_time.strftime('%Y%m%d')}.mp4"
videos.export_video(video_id, export_path)
print(f"✓ Video exported to {export_path}")
```

---

## Testing

Run the comprehensive test suite:

```bash
python debug/test_video_module.py
```

This will test:
- Video building with OpenCV
- Image validation
- Cache operations
- Built video management
- Metadata handling
- Search functionality

---

## Requirements

- **OpenCV**: `pip install opencv-python`
- **PIL/Pillow**: For image processing
- **NumPy**: For array operations
- **PostgreSQL**: For database storage

All requirements are in `requirements.txt`:
```bash
pip install -r requirements.txt
```

---

## Performance Notes

### Video Building
- 1080p video at 30 FPS: ~5 Mbps bitrate
- 100 images → ~3.3 second video
- Processing time: ~0.5-1.0 seconds per frame

### Caching
- Default max cache: 10 GB
- Default TTL: 7 days
- Automatic LRU cleanup when space needed
- Cache key format: `timelapse_YYYYMMDD_HHMMSS_YYYYMMDD_HHMMSS_WxH_FPSfps`

### Storage
- Videos stored as BYTEA in PostgreSQL
- Indexed by name, time range, creation date
- Metadata stored as JSONB for flexible queries

---

## Troubleshooting

### "OpenCV not available"
```bash
pip install opencv-python
```

### "Video writer failed to open"
Try different codec:
```python
builder = VideoBuilder(fps=30, codec='mp4v')  # Most compatible
```

### "Cache size limit reached"
Increase limit or cleanup:
```python
manager = VideoCacheManager(max_cache_size_gb=20.0)
manager.cleanup_expired()
```

### Large video files
Use compression or lower resolution:
```python
video_bytes, metadata = builder.build_from_images(
    images=images,
    width=1280,  # Lower resolution
    height=720
)
```

---

## Future Enhancements

- [ ] Transition effects (fade, slide, etc.)
- [ ] Audio track support
- [ ] Multiple codec options (h264, h265, vp9)
- [ ] Thumbnail generation
- [ ] Progress callbacks for long builds
- [ ] Batch video building
- [ ] Video concatenation
- [ ] Watermark support
