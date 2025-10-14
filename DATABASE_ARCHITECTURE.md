# Database Handler Architecture

## System Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                     Your Application                             │
│  (Flask/FastAPI Server, Background Tasks, CLI Tools)            │
└────────────────────┬────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│              app/database_handler.py                             │
│                                                                   │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐ │
│  │  Image Manager  │  │  Video Cache    │  │  Built Videos   │ │
│  │                 │  │  Manager        │  │  Manager        │ │
│  │  • add_image    │  │  • add_cached   │  │  • add_built    │ │
│  │  • get_image    │  │  • get_cached   │  │  • get_built    │ │
│  │  • get_range    │  │  • find_cached  │  │  • list_videos  │ │
│  │  • get_latest   │  │  • delete_old   │  │  • update_meta  │ │
│  │  • delete_old   │  │                 │  │  • delete       │ │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘ │
│                                                                   │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │  Utilities                                                │  │
│  │  • get_database_stats()                                  │  │
│  │  • cleanup_database()                                    │  │
│  │  • get_connection() [context manager]                    │  │
│  └──────────────────────────────────────────────────────────┘  │
└────────────────────┬────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│                    psycopg3 Driver                               │
│              (PostgreSQL Connection)                             │
└────────────────────┬────────────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────────────┐
│                    PostgreSQL Database                           │
│                                                                   │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐          │
│  │   images     │  │ cached_videos│  │built_videos  │          │
│  ├──────────────┤  ├──────────────┤  ├──────────────┤          │
│  │ id           │  │ id           │  │ id           │          │
│  │ timestamp    │  │ start_time   │  │ name         │          │
│  │ image_data   │  │ end_time     │  │ description  │          │
│  │ compressed   │  │ video_data   │  │ video_data   │          │
│  │ width/height │  │ duration     │  │ start_time   │          │
│  │ format       │  │ fps/codec    │  │ end_time     │          │
│  │ metadata     │  │ metadata     │  │ metadata     │          │
│  └──────────────┘  └──────────────┘  └──────────────┘          │
└─────────────────────────────────────────────────────────────────┘
```

## Data Flow Examples

### 1. Storing an Image

```
Camera/Webcam
     │
     ▼
Image Capture (NumPy Array)
     │
     ├─────────────────┐
     ▼                 ▼
Original Format    Compressed
(PIL/Bytes)       (image_compress.py)
     │                 │
     └────────┬────────┘
              ▼
      db.add_image()
              │
              ▼
      INSERT INTO images
              │
              ▼
      PostgreSQL Storage
              │
              ▼
      Returns: image_id
```

### 2. Building a Timelapse Video

```
Request: Build video (start_time, end_time)
                │
                ▼
    Check cache: find_cached_video()
                │
         ┌──────┴──────┐
         │             │
    Cache Hit    Cache Miss
         │             │
         │             ▼
         │    get_images_by_time_range()
         │             │
         │             ▼
         │    SELECT * FROM images
         │       WHERE timestamp
         │       BETWEEN start AND end
         │             │
         │             ▼
         │    Build Video (FFmpeg/OpenCV)
         │             │
         │             ├───────────────────┐
         │             ▼                   ▼
         │      add_cached_video()   add_built_video()
         │             │                   │
         │             ▼                   ▼
         │      INSERT INTO          INSERT INTO
         │      cached_videos        built_videos
         │             │                   │
         └─────────────┴───────────────────┘
                       │
                       ▼
              Return video_data
```

### 3. API Request Flow

```
HTTP Request: GET /api/images/latest?count=10
                │
                ▼
    Flask/FastAPI Handler
                │
                ▼
    db.get_latest_images(count=10, compressed=True)
                │
                ▼
    SELECT * FROM images
    ORDER BY timestamp DESC
    LIMIT 10
                │
                ▼
    PostgreSQL Query
                │
                ▼
    Return: List[Dict]
                │
                ▼
    JSON Response
```

## Function Categories

### Image Operations
```
Input: image_data (bytes), dimensions, metadata
Output: image_id (int)

┌──────────────────────────────────────────────┐
│  add_image()                                 │
│  • Stores original + compressed              │
│  • Records timestamp                         │
│  • Saves metadata                            │
│  Returns: image_id                           │
└──────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────┐
│  get_image(id, compressed=False)             │
│  • Retrieves by ID                           │
│  • Choose original or compressed             │
│  Returns: Dict with image data               │
└──────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────┐
│  get_images_by_time_range(start, end)        │
│  • Query time range                          │
│  • Limit results                             │
│  Returns: List[Dict]                         │
└──────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────┐
│  get_latest_images(count=10)                 │
│  • Get N most recent                         │
│  Returns: List[Dict]                         │
└──────────────────────────────────────────────┘
        │
        ▼
┌──────────────────────────────────────────────┐
│  delete_old_images(days=30)                  │
│  • Cleanup old data                          │
│  Returns: deleted_count                      │
└──────────────────────────────────────────────┘
```

### Video Operations
```
Built Videos (Permanent)           Cached Videos (Temporary)
        │                                  │
        ▼                                  ▼
┌───────────────────┐            ┌───────────────────┐
│ add_built_video() │            │ add_cached_video()│
│ • Name required   │            │ • Time range      │
│ • Permanent       │            │ • Temporary       │
│ • User-facing     │            │ • Auto-cleanup    │
└───────────────────┘            └───────────────────┘
        │                                  │
        ▼                                  ▼
┌───────────────────┐            ┌───────────────────┐
│ get_built_video() │            │ get_cached_video()│
│ • By ID           │            │ • By ID           │
│ • By name         │            │ • Updates access  │
└───────────────────┘            └───────────────────┘
        │                                  │
        ▼                                  ▼
┌───────────────────┐            ┌───────────────────┐
│ list_built_videos │            │find_cached_video()│
│ • Paginated       │            │ • By time range   │
│ • Without data    │            │ • Fast lookup     │
└───────────────────┘            └───────────────────┘
        │                                  │
        ▼                                  ▼
┌───────────────────┐            ┌───────────────────┐
│ update_metadata() │            │delete_old_cached()│
│ • Name/desc       │            │ • LRU cleanup     │
│ • Custom data     │            │ • By access time  │
└───────────────────┘            └───────────────────┘
        │
        ▼
┌───────────────────┐
│ delete_built()    │
│ • Remove video    │
└───────────────────┘
```

## Integration Points

### With Image Compression
```
┌────────────────────────────────┐
│   app/utils/image_compress.py  │
├────────────────────────────────┤
│ compress_image()               │
│ • Quality control              │
│ • Format conversion            │
│ • Size optimization            │
└────────┬───────────────────────┘
         │
         ▼
┌────────────────────────────────┐
│   database_handler.py          │
├────────────────────────────────┤
│ add_image()                    │
│ • Stores both versions         │
│ • Tracks sizes                 │
└────────────────────────────────┘
```

### With Web Server
```
┌────────────────────────────────┐
│   Flask/FastAPI                │
├────────────────────────────────┤
│ @app.route('/images')          │
│ @app.route('/videos')          │
│ @app.route('/stats')           │
└────────┬───────────────────────┘
         │
         ▼
┌────────────────────────────────┐
│   database_handler.py          │
├────────────────────────────────┤
│ get_latest_images()            │
│ list_built_videos()            │
│ get_database_stats()           │
└────────────────────────────────┘
```

### With Background Tasks
```
┌────────────────────────────────┐
│   Scheduled Tasks              │
├────────────────────────────────┤
│ • Image capture (every 1 min)  │
│ • Video build (daily)          │
│ • Cleanup (weekly)             │
└────────┬───────────────────────┘
         │
         ▼
┌────────────────────────────────┐
│   database_handler.py          │
├────────────────────────────────┤
│ add_image()                    │
│ add_built_video()              │
│ cleanup_database()             │
└────────────────────────────────┘
```

## Error Handling Flow

```
Function Call
     │
     ▼
Try Block
     │
     ├─────────────┐
     │             │
 Success       Exception
     │             │
     │             ▼
     │    Rollback Transaction
     │             │
     │             ▼
     │    Log Error
     │             │
     │             ▼
     │    Raise Exception
     │             │
     ▼             ▼
Commit        Error Response
     │
     ▼
Close Connection
```

## Performance Optimization

```
Query Optimization:
┌─────────────────────────────┐
│ Indexes                     │
├─────────────────────────────┤
│ • timestamp (images)        │
│ • created_at (all tables)   │
│ • name (built_videos)       │
│ • (start_time, end_time)    │
└─────────────────────────────┘

Data Retrieval:
┌─────────────────────────────┐
│ Options                     │
├─────────────────────────────┤
│ • compressed vs original    │
│ • include_data=False        │
│ • limit results             │
│ • pagination (offset/limit) │
└─────────────────────────────┘

Caching Strategy:
┌─────────────────────────────┐
│ Layers                      │
├─────────────────────────────┤
│ 1. Check cached_videos      │
│ 2. Build if not cached      │
│ 3. Store for next time      │
│ 4. LRU cleanup              │
└─────────────────────────────┘
```

## Database Size Management

```
Growth Pattern:
Images: ~500 KB/image × 1440/day = ~720 MB/day
Videos: ~10 MB/video × 1/day = ~10 MB/day

Cleanup Strategy:
┌─────────────────────────────────────┐
│ Retention Policies                  │
├─────────────────────────────────────┤
│ • Images: 30 days (default)         │
│ • Cached videos: 7 days (default)   │
│ • Built videos: Keep forever        │
│   (manual deletion)                 │
└─────────────────────────────────────┘

Estimated Storage (30 days):
• Images: ~21 GB
• Cached videos: ~70 MB
• Built videos: ~300 MB (30 videos)
Total: ~22 GB
```
