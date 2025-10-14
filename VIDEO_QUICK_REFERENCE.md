# Video Module - Quick Reference

## Import and Initialize

```python
from app.video import VideoBuilder, VideoCacheManager, BuiltVideoManager

# Create instances
builder = VideoBuilder(fps=30, codec='mp4v')
cache_mgr = VideoCacheManager(max_cache_size_gb=10.0, max_cache_age_days=7)
video_mgr = BuiltVideoManager()
```

## VideoBuilder - Quick Reference

### Build Video from Images
```python
# From bytes
video_bytes, metadata = builder.build_from_images(
    images=[{'data': img_bytes, 'timestamp': dt}, ...],
    width=1920,
    height=1080
)

# From file paths
video_bytes, metadata = builder.build_from_file_paths(
    file_paths=['frame1.jpg', 'frame2.jpg', ...],
    width=1920,
    height=1080
)
```

### Validate Images Before Building
```python
validation = builder.validate_images(images)
print(f"Valid: {validation['valid_images']}/{validation['total_images']}")
```

### Estimate Video Size
```python
estimated_bytes = builder.estimate_video_size(
    image_count=100,
    width=1920,
    height=1080
)
```

## VideoCacheManager - Quick Reference

### Cache a Video
```python
cache_id = cache_mgr.cache_video(
    start_time=start_dt,
    end_time=end_dt,
    video_data=video_bytes,
    duration_seconds=60.0,
    fps=30,
    width=1920,
    height=1080
)
```

### Retrieve Cached Video
```python
# Get full video dict
cached = cache_mgr.get_cached_video(start_dt, end_dt)

# Get just the bytes
video_bytes = cache_mgr.get_cached_video_data(start_dt, end_dt)
```

### Build Cache Key
```python
cache_key = cache_mgr.build_cache_key(
    start_time=start_dt,
    end_time=end_dt,
    width=1920,
    height=1080,
    fps=30
)
# Returns: "timelapse_20240101_120000_20240101_130000_1920x1080_30fps"
```

### Cache Management
```python
# Cleanup expired videos
removed = cache_mgr.cleanup_expired()

# Get cache statistics
stats = cache_mgr.get_cache_stats()
print(f"Cache: {stats['cache_size_mb']:.2f} MB ({stats['cache_usage_percent']:.1f}%)")
```

## BuiltVideoManager - Quick Reference

### Save Video
```python
video_id = video_mgr.save_built_video(
    name="My Timelapse",
    video_data=video_bytes,
    start_time=start_dt,
    end_time=end_dt,
    duration_seconds=3600.0,
    width=1920,
    height=1080,
    fps=30,
    tags=['daily', '2024']
)
```

### Retrieve Video
```python
# By ID
video = video_mgr.get_video(video_id)

# By name
video = video_mgr.get_video_by_name("My Timelapse")

# Just the bytes
video_bytes = video_mgr.get_video_data(video_id)
```

### List and Search
```python
# List all videos
videos = video_mgr.list_videos(limit=50, offset=0)

# By time range
videos = video_mgr.list_videos_by_time_range(start_dt, end_dt)

# Search by name/tags
results = video_mgr.search_videos("january")
```

### Manage Metadata and Tags
```python
# Add tags
video_mgr.add_tags(video_id, ['monthly', 'featured'])

# Update metadata
video_mgr.update_metadata(video_id, {'quality': 'high', 'processed': True})
```

### Import/Export
```python
# Export to file
video_mgr.export_video(video_id, 'output.mp4')

# Import from file
video_id = video_mgr.import_video(
    name="Imported Video",
    file_path='input.mp4',
    start_time=start_dt,
    end_time=end_dt,
    duration_seconds=3600.0
)
```

### Statistics
```python
stats = video_mgr.get_storage_stats()
print(f"Videos: {stats['video_count']}")
print(f"Total size: {stats['total_size_gb']:.2f} GB")
print(f"Average: {stats['average_size_mb']:.2f} MB")
```

## Complete Workflow Example

```python
from app.video import VideoBuilder, VideoCacheManager, BuiltVideoManager
from app.database import DatabaseHandler
from datetime import datetime, timedelta

# Initialize
db = DatabaseHandler()
builder = VideoBuilder(fps=30)
cache_mgr = VideoCacheManager()
video_mgr = BuiltVideoManager()

# Define time range
start = datetime.now() - timedelta(days=1)
end = datetime.now()

# Step 1: Check cache
cached_video = cache_mgr.get_cached_video_data(start, end)

if cached_video:
    print("✓ Using cached video")
    video_bytes = cached_video
else:
    print("✗ Cache miss - building video...")
    
    # Step 2: Get images from database
    images = db.get_images_by_time_range(start, end)
    
    # Step 3: Validate
    validation = builder.validate_images(images)
    if validation['valid_images'] == 0:
        raise ValueError("No valid images!")
    
    # Step 4: Build video
    video_bytes, metadata = builder.build_from_images(
        images=images,
        width=1920,
        height=1080
    )
    
    # Step 5: Cache it
    cache_mgr.cache_video(
        start_time=start,
        end_time=end,
        video_data=video_bytes,
        duration_seconds=metadata['duration_seconds'],
        fps=30,
        width=1920,
        height=1080
    )

# Step 6: Save permanently
video_id = video_mgr.save_built_video(
    name=f"Daily {start.strftime('%Y-%m-%d')}",
    video_data=video_bytes,
    start_time=start,
    end_time=end,
    duration_seconds=(end - start).total_seconds() / metadata['frame_count'] * metadata['fps'],
    width=1920,
    height=1080,
    fps=30,
    tags=['daily', start.strftime('%Y')]
)

print(f"✓ Video saved (ID: {video_id})")

# Step 7: Export
video_mgr.export_video(video_id, f"timelapse_{start.strftime('%Y%m%d')}.mp4")
print("✓ Video exported!")
```

## Error Handling

```python
try:
    video_bytes, metadata = builder.build_from_images(images, 1920, 1080)
except RuntimeError as e:
    print(f"OpenCV error: {e}")
except ValueError as e:
    print(f"Invalid input: {e}")
except Exception as e:
    print(f"Unexpected error: {e}")
```

## Common Patterns

### Pattern 1: Build and Cache
```python
def build_and_cache(start, end, images):
    builder = VideoBuilder(fps=30)
    cache_mgr = VideoCacheManager()
    
    video_bytes, metadata = builder.build_from_images(images, 1920, 1080)
    
    cache_mgr.cache_video(
        start_time=start,
        end_time=end,
        video_data=video_bytes,
        duration_seconds=metadata['duration_seconds'],
        fps=30,
        width=1920,
        height=1080
    )
    
    return video_bytes, metadata
```

### Pattern 2: Cache-First Retrieval
```python
def get_or_build_video(start, end, images):
    cache_mgr = VideoCacheManager()
    
    # Try cache first
    cached = cache_mgr.get_cached_video_data(start, end)
    if cached:
        return cached
    
    # Build if not cached
    video_bytes, _ = build_and_cache(start, end, images)
    return video_bytes
```

### Pattern 3: Batch Export
```python
def export_all_videos(output_dir):
    video_mgr = BuiltVideoManager()
    videos = video_mgr.list_videos(limit=1000)
    
    for video in videos:
        filename = f"{video['name'].replace(' ', '_')}.mp4"
        filepath = os.path.join(output_dir, filename)
        video_mgr.export_video(video['id'], filepath)
        print(f"Exported: {filename}")
```

## Performance Tips

1. **Use cache aggressively** - Check cache before building
2. **Validate before building** - Saves time on invalid images
3. **Choose appropriate resolution** - Lower = faster
4. **Monitor cache size** - Run cleanup regularly
5. **Use background tasks** - Build videos asynchronously
6. **Batch operations** - Process multiple videos together

## Testing

Run the test suite:
```bash
python debug/test_video_module.py
```

Expected output:
```
✓ PASS: Video Builder
✓ PASS: Cache Manager  
✓ PASS: Built Manager
Total: 3/3 tests passed
🎉 All tests passed!
```

## Troubleshooting

### OpenCV not available
```bash
pip install opencv-python
```

### Video writer failed to open
Try different codec:
```python
builder = VideoBuilder(fps=30, codec='mp4v')  # Most compatible
```

### Cache size limit reached
```python
manager = VideoCacheManager(max_cache_size_gb=20.0)  # Increase limit
manager.cleanup_expired()  # Or cleanup
```

### Out of memory
Use lower resolution or process in smaller batches:
```python
video_bytes, metadata = builder.build_from_images(
    images=images[:100],  # Process 100 at a time
    width=1280,
    height=720  # Lower resolution
)
```

---

For full documentation, see: **VIDEO_MODULE_README.md**
