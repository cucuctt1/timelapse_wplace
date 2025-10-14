# Database Handler Quick Reference

## Initialization

```python
from app.database_handler import DatabaseHandler, get_db

# Method 1: Direct initialization
db = DatabaseHandler()

# Method 2: Get singleton instance (recommended)
db = get_db()
```

## Image Functions

### Add Image
```python
image_id = db.add_image(
    image_data=bytes,           # Required: Raw image bytes
    width=1920,                 # Required: Image width
    height=1080,                # Required: Image height
    timestamp=datetime.now(),   # Optional: Defaults to now
    compressed_data=bytes,      # Optional: Compressed version
    format="JPEG",              # Optional: JPEG, PNG, WebP
    quality=85,                 # Optional: Compression quality
    metadata={"key": "value"}   # Optional: Extra data
)
```

### Get Image by ID
```python
image = db.get_image(
    image_id=123,
    compressed=False  # True to get compressed version
)
# Returns: dict with keys: id, timestamp, data, width, height, format, etc.
```

### Get Images by Time Range
```python
from datetime import datetime, timedelta

start = datetime.now() - timedelta(hours=24)
end = datetime.now()

images = db.get_images_by_time_range(
    start_time=start,
    end_time=end,
    limit=1000,        # Optional: Default 1000
    compressed=False   # Optional: Use compressed data
)
# Returns: List of image dicts
```

### Get Latest Images
```python
latest = db.get_latest_images(
    count=10,         # Number of images
    compressed=False  # Use compressed data
)
# Returns: List of most recent images
```

### Delete Old Images
```python
deleted_count = db.delete_old_images(days=30)
# Deletes images older than 30 days
# Returns: Number of deleted images
```

## Cached Video Functions

### Add Cached Video
```python
video_id = db.add_cached_video(
    video_data=bytes,          # Required: Video bytes
    start_time=datetime,       # Required: Start timestamp
    end_time=datetime,         # Required: End timestamp
    duration_seconds=300.0,    # Required: Video duration
    width=1920,                # Required: Video width
    height=1080,               # Required: Video height
    fps=30,                    # Optional: Frames per second
    codec="h264",              # Optional: Video codec
    frame_count=9000,          # Optional: Total frames
    metadata={}                # Optional: Extra data
)
```

### Get Cached Video
```python
video = db.get_cached_video(video_id=123)
# Also updates last_accessed timestamp
# Returns: dict with video data and metadata
```

### Find Cached Video by Time Range
```python
video = db.find_cached_video(
    start_time=start,
    end_time=end
)
# Returns: Cached video dict or None
# Updates last_accessed if found
```

### Delete Old Cached Videos
```python
deleted_count = db.delete_old_cached_videos(days=7)
# Deletes videos not accessed in 7 days
# Returns: Number of deleted videos
```

## Built Video Functions

### Add Built Video
```python
video_id = db.add_built_video(
    name="My Timelapse",         # Required: Video name
    video_data=bytes,            # Required: Video bytes
    start_time=datetime,         # Required: Start timestamp
    end_time=datetime,           # Required: End timestamp
    duration_seconds=60.0,       # Required: Duration
    width=1920,                  # Required: Width
    height=1080,                 # Required: Height
    fps=30,                      # Optional: FPS
    codec="h264",                # Optional: Codec
    frame_count=1800,            # Optional: Frames
    image_count=720,             # Optional: Images used
    description="Description",   # Optional: Description
    metadata={}                  # Optional: Extra data
)
```

### Get Built Video by ID
```python
video = db.get_built_video(video_id=123)
# Returns: dict with all video data
```

### Get Built Video by Name
```python
video = db.get_built_video_by_name("My Timelapse")
# Returns: Most recent video with that name
```

### List Built Videos
```python
videos = db.list_built_videos(
    limit=50,           # Max number to return
    offset=0,           # Pagination offset
    include_data=False  # Include video_data (large!)
)
# Returns: List of video dicts
```

### Update Built Video Metadata
```python
success = db.update_built_video_metadata(
    video_id=123,
    name="New Name",                  # Optional
    description="New Description",    # Optional
    metadata={"version": "2.0"}       # Optional
)
# Returns: True if updated, False if not found
```

### Delete Built Video
```python
success = db.delete_built_video(video_id=123)
# Returns: True if deleted, False if not found
```

## Statistics & Utility Functions

### Get Database Statistics
```python
stats = db.get_database_stats()
# Returns dict with:
# - image_count
# - images_total_size (bytes)
# - images_size_mb (MB)
# - cached_video_count
# - cached_videos_total_size (bytes)
# - cached_videos_size_mb (MB)
# - built_video_count
# - built_videos_total_size (bytes)
# - built_videos_size_mb (MB)
# - earliest_image (datetime or None)
# - latest_image (datetime or None)
```

### Cleanup Database
```python
results = db.cleanup_database(
    image_days=30,  # Keep images from last 30 days
    cache_days=7    # Keep cached videos from last 7 days
)
# Returns: dict with images_deleted and cached_videos_deleted counts
```

## Connection Management

### Manual Connection
```python
with db.get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT * FROM images LIMIT 5")
        results = cur.fetchall()
# Auto-commits on success, auto-rolls back on error
```

## Common Patterns

### Store Image with Compression
```python
from app.utils.image_compress import compress_image
import numpy as np

# Assume img_array is your numpy array
original_bytes = img_array.tobytes()
compressed_bytes = compress_image(img_array, quality=85)

image_id = db.add_image(
    image_data=original_bytes,
    compressed_data=compressed_bytes,
    width=img_array.shape[1],
    height=img_array.shape[0]
)
```

### Retrieve and Save Image
```python
from PIL import Image
from io import BytesIO

# Get image from database
img_data = db.get_image(image_id, compressed=True)

# Convert to PIL Image
img = Image.open(BytesIO(img_data['data']))

# Save to file
img.save('output.jpg')
```

### Create Time-Based Video
```python
from datetime import datetime, timedelta

# Define time range
start = datetime.now() - timedelta(hours=24)
end = datetime.now()

# Get images
images = db.get_images_by_time_range(start, end, limit=1440)

# Build video (pseudo-code)
video_bytes = build_video_from_images(images)

# Store built video
video_id = db.add_built_video(
    name="24h Timelapse",
    video_data=video_bytes,
    start_time=start,
    end_time=end,
    duration_seconds=60.0,
    width=1920,
    height=1080,
    image_count=len(images)
)
```

### Check Cache Before Building
```python
# Try to get cached version first
cached = db.find_cached_video(start_time, end_time)

if cached:
    print("Using cached video")
    video_data = cached['video_data']
else:
    print("Building new video")
    video_data = build_video(start_time, end_time)
    
    # Cache it for next time
    db.add_cached_video(
        video_data=video_data,
        start_time=start_time,
        end_time=end_time,
        duration_seconds=duration,
        width=1920,
        height=1080
    )
```

### Pagination for Large Result Sets
```python
page_size = 50
page = 0

while True:
    videos = db.list_built_videos(
        limit=page_size,
        offset=page * page_size,
        include_data=False
    )
    
    if not videos:
        break
    
    for video in videos:
        print(f"{video['name']} - {video['created_at']}")
    
    page += 1
```

### Regular Maintenance Task
```python
from datetime import datetime
import schedule

def cleanup_task():
    print(f"{datetime.now()}: Running cleanup...")
    results = db.cleanup_database(image_days=30, cache_days=7)
    print(f"Deleted {results['images_deleted']} images")
    print(f"Deleted {results['cached_videos_deleted']} cached videos")
    
    stats = db.get_database_stats()
    print(f"Database size: {stats['images_size_mb'] + stats['cached_videos_size_mb'] + stats['built_videos_size_mb']:.2f} MB")

# Run daily at 3 AM
schedule.every().day.at("03:00").do(cleanup_task)
```

## Error Handling

```python
try:
    image_id = db.add_image(image_data, width, height)
    print(f"Success: {image_id}")
except Exception as e:
    print(f"Error: {e}")
    # Connection is automatically rolled back
```

## Performance Tips

1. **Use compressed data for listings**:
   ```python
   images = db.get_latest_images(count=100, compressed=True)
   ```

2. **Limit result sets**:
   ```python
   images = db.get_images_by_time_range(start, end, limit=100)
   ```

3. **Don't include video_data when listing**:
   ```python
   videos = db.list_built_videos(include_data=False)
   ```

4. **Use caching effectively**:
   - Check `find_cached_video()` before building
   - Store frequently accessed segments

5. **Regular cleanup**:
   - Run `cleanup_database()` periodically
   - Keep only recent images and videos

## Type Hints

All functions have full type hints. Check with your IDE:
```python
from app.database_handler import DatabaseHandler

# Your IDE will show all parameter types and return types
db.add_image(  # Press Ctrl+Space for autocomplete
```
