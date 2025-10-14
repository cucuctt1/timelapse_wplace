# Database Module - Modular Architecture

## 📁 Project Structure

```
timelapse_wplace/
├── app/
│   └── database/              ← NEW: Modular database package
│       ├── __init__.py        ← Package exports
│       ├── connection.py      ← Connection management (DATABASE_URL support)
│       ├── schema.py          ← Database schema definitions
│       ├── images.py          ← Image operations
│       ├── cached_videos.py   ← Cached video operations
│       ├── built_videos.py    ← Built video operations
│       └── handler.py         ← Main handler (combines all operations)
│
├── debug/                     ← All test files here
│   ├── test_database_connection.py  ← Connection & stats tests
│   ├── test_compression.py          ← Compression tests
│   ├── example_db_usage.py          ← Full usage examples
│   └── direct_db_test.py            ← Direct DB tests
│
├── .env.example               ← Configuration template (DATABASE_URL)
└── requirements.txt           ← Dependencies
```

## ✨ What Changed

### 1. **Modular Structure**
Instead of one large file, the database handler is now split into logical modules:

- **`connection.py`** - Connection management and configuration
- **`schema.py`** - Table definitions and initialization
- **`images.py`** - All image-related operations
- **`cached_videos.py`** - Cached video operations
- **`built_videos.py`** - Built video operations
- **`handler.py`** - Main interface combining everything

### 2. **DATABASE_URL Support** (Primary Method)
Now supports PostgreSQL URL format (recommended):

```env
DATABASE_URL=postgresql://user:password@host:port/database
```

**Benefits:**
- Industry standard format
- Works with cloud services (Heroku, Railway, etc.)
- Single configuration variable
- Easier to manage

**Fallback:** Still supports individual `DB_HOST`, `DB_PORT`, etc.

### 3. **Organized Test Files**
All test files moved to `debug/` folder:
- `test_database_connection.py` - Connection tests
- `test_compression.py` - Image compression tests
- `example_db_usage.py` - Full examples
- `direct_db_test.py` - Direct database tests

## 🚀 Quick Start

### 1. Configuration

**Method 1: DATABASE_URL (Recommended)**
```env
# .env file
DATABASE_URL=postgresql://postgres:your_password@localhost:5432/timelapse_db
```

**Method 2: Individual Parameters (Fallback)**
```env
# .env file
DB_HOST=localhost
DB_PORT=5432
DB_NAME=timelapse_db
DB_USER=postgres
DB_PASSWORD=your_password
```

### 2. Usage

```python
from app.database import DatabaseHandler, get_db

# Method 1: Using singleton (recommended)
db = get_db()

# Method 2: Custom URL
db = DatabaseHandler("postgresql://user:pass@host:5432/mydb")

# Method 3: Using environment variables
db = DatabaseHandler()  # Auto-loads from .env

# Use it!
image_id = db.add_image(image_data, width, height)
images = db.get_latest_images(count=10)
stats = db.get_database_stats()
```

## 📖 API Reference

### Main Interface

```python
from app.database import get_db

db = get_db()
```

### Image Operations

```python
# Add image
image_id = db.add_image(
    image_data=bytes,
    width=1920,
    height=1080,
    compressed_data=compressed_bytes,  # Optional
    metadata={'key': 'value'}          # Optional
)

# Get image
image = db.get_image(image_id, compressed=False)

# Get by time range
images = db.get_images_by_time_range(start_time, end_time)

# Get latest
latest = db.get_latest_images(count=10)

# Cleanup
deleted = db.delete_old_images(days=30)
```

### Cached Video Operations

```python
# Add cached video
video_id = db.add_cached_video(
    video_data=bytes,
    start_time=datetime,
    end_time=datetime,
    duration_seconds=300.0,
    width=1920,
    height=1080
)

# Find cached video
cached = db.find_cached_video(start_time, end_time)

# Get cached video
video = db.get_cached_video(video_id)

# Cleanup
deleted = db.delete_old_cached_videos(days=7)
```

### Built Video Operations

```python
# Add built video
video_id = db.add_built_video(
    name="My Timelapse",
    video_data=bytes,
    start_time=datetime,
    end_time=datetime,
    duration_seconds=60.0,
    width=1920,
    height=1080,
    description="24-hour timelapse"
)

# Get by ID
video = db.get_built_video(video_id)

# Get by name
video = db.get_built_video_by_name("My Timelapse")

# List all
videos = db.list_built_videos(limit=50, offset=0)

# Update
db.update_built_video_metadata(video_id, name="New Name")

# Delete
db.delete_built_video(video_id)
```

### Statistics & Utilities

```python
# Get stats
stats = db.get_database_stats()
print(f"Images: {stats['image_count']}")
print(f"Total size: {stats['images_size_mb']:.2f} MB")

# Cleanup
results = db.cleanup_database(image_days=30, cache_days=7)
print(f"Deleted {results['images_deleted']} images")
```

## 🧪 Running Tests

### Test Database Connection
```bash
python debug/test_database_connection.py
```

Output:
```
============================================================
DATABASE CONNECTION TEST
============================================================
✓ Connection successful!
✓ Statistics retrieved successfully!
🎉 All tests passed!
```

### Test Image Compression
```bash
python debug/test_compression.py
```

### Run Full Examples
```bash
python debug/example_db_usage.py
```

## 🔧 Advanced Usage

### Direct Access to Operation Classes

```python
from app.database import ImageOperations, DatabaseConnection

# Create connection
db_conn = DatabaseConnection()

# Use specific operation class
images_ops = ImageOperations(db_conn)
image_id = images_ops.add_image(...)
```

### Custom Connection

```python
from app.database import DatabaseConfig, DatabaseConnection

# Custom config
config = DatabaseConfig()
config.database_url = "postgresql://custom:url@host:5432/db"

# Custom connection
db_conn = DatabaseConnection(config)

# Use with handler
from app.database import DatabaseHandler
db = DatabaseHandler(database_url=config.database_url)
```

### Schema Management

```python
from app.database import initialize_schema, drop_all_tables

# Initialize schema manually
initialize_schema()

# Drop all tables (DANGEROUS!)
drop_all_tables(confirm=True)
```

## 🎯 Benefits of New Structure

### 1. **Modularity**
- Each module has a single responsibility
- Easy to find and modify specific functionality
- Better code organization

### 2. **Maintainability**
- Smaller files are easier to understand
- Changes in one area don't affect others
- Clear separation of concerns

### 3. **Testability**
- Each module can be tested independently
- All tests organized in `debug/` folder
- Easy to add new tests

### 4. **Scalability**
- Easy to add new operations
- Can import only what you need
- Supports future extensions

### 5. **Standard Practices**
- Uses DATABASE_URL (industry standard)
- Compatible with cloud platforms
- Follows Python package conventions

## 📊 Module Breakdown

### `connection.py` (150 lines)
- `DatabaseConfig` - Configuration management
- `DatabaseConnection` - Connection pooling
- DATABASE_URL parsing and support

### `schema.py` (120 lines)
- SQL schema definitions
- `initialize_schema()` - Create tables
- `drop_all_tables()` - Drop tables

### `images.py` (200 lines)
- `ImageOperations` class
- 6 image-related methods
- Query optimization

### `cached_videos.py` (180 lines)
- `CachedVideoOperations` class
- 4 cached video methods
- LRU cache management

### `built_videos.py` (230 lines)
- `BuiltVideoOperations` class
- 6 built video methods
- Video management

### `handler.py` (240 lines)
- `DatabaseHandler` - Main interface
- Combines all operations
- Convenience methods

### `__init__.py` (50 lines)
- Package exports
- Public API definition
- Version management

## 🔄 Migration from Old Structure

**Old way:**
```python
from app.database_handler import DatabaseHandler, get_db
```

**New way:**
```python
from app.database import DatabaseHandler, get_db
```

**Everything else stays the same!** The API is identical.

## 📝 Example: Complete Workflow

```python
from app.database import get_db
from app.utils.image_compress import compress_image
from datetime import datetime, timedelta
import numpy as np

# Initialize
db = get_db()

# 1. Capture and store image
img_array = capture_webcam()  # Your function
compressed = compress_image(img_array, quality=85)

image_id = db.add_image(
    image_data=img_array.tobytes(),
    compressed_data=compressed,
    width=1920,
    height=1080,
    metadata={'source': 'webcam', 'location': 'office'}
)

# 2. Build timelapse from last 24 hours
start = datetime.now() - timedelta(hours=24)
end = datetime.now()

# Check cache first
cached = db.find_cached_video(start, end)
if cached:
    video_data = cached['video_data']
else:
    # Build new video
    images = db.get_images_by_time_range(start, end)
    video_data = build_video(images)  # Your function
    
    # Cache it
    db.add_cached_video(
        video_data=video_data,
        start_time=start,
        end_time=end,
        duration_seconds=60.0,
        width=1920,
        height=1080
    )

# 3. Save as built video
video_id = db.add_built_video(
    name="Daily_Timelapse",
    video_data=video_data,
    start_time=start,
    end_time=end,
    duration_seconds=60.0,
    width=1920,
    height=1080,
    image_count=len(images),
    description="Automated daily timelapse"
)

# 4. Cleanup old data
results = db.cleanup_database(image_days=30, cache_days=7)

# 5. Check stats
stats = db.get_database_stats()
print(f"Total database size: {sum([
    stats['images_size_mb'],
    stats['cached_videos_size_mb'],
    stats['built_videos_size_mb']
]):.2f} MB")
```

## 🎉 Summary

✅ Modular structure (6 focused modules)  
✅ DATABASE_URL support (industry standard)  
✅ All tests in `debug/` folder  
✅ Same API (backward compatible)  
✅ Better organized and maintainable  
✅ Ready for production use  

The database system is now more professional, scalable, and easier to work with! 🚀
