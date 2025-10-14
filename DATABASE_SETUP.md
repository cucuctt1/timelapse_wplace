# Database Setup Guide

This guide will help you set up the PostgreSQL database for the timelapse project.

## Prerequisites

- PostgreSQL 12 or higher installed
- Python 3.8 or higher
- Virtual environment activated

## Installation Steps

### 1. Install PostgreSQL (Windows)

Download and install PostgreSQL from: https://www.postgresql.org/download/windows/

During installation:
- Set a password for the `postgres` user (remember this!)
- Default port: 5432
- Make sure to install pgAdmin (optional GUI tool)

### 2. Create Database

Open PowerShell or Command Prompt and run:

```powershell
# Connect to PostgreSQL
psql -U postgres

# In the PostgreSQL prompt, create the database:
CREATE DATABASE timelapse_db;

# Exit
\q
```

Or use pgAdmin GUI:
1. Open pgAdmin
2. Connect to your PostgreSQL server
3. Right-click "Databases" → Create → Database
4. Name it: `timelapse_db`

### 3. Configure Environment Variables

Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set your PostgreSQL password:

```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=timelapse_db
DB_USER=postgres
DB_PASSWORD=your_actual_password_here
```

### 4. Install Python Dependencies

```powershell
# Make sure your virtual environment is activated
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### 5. Test Database Connection

Run the database handler directly to create tables:

```powershell
python -m app.database_handler
```

You should see:
```
Database Handler Demo
============================================================
Database Statistics:
  Images: 0
  Images Size: 0.00 MB
  ...
```

## Database Schema

The database includes the following tables:

### `images`
Stores image snapshots with both original and compressed versions.
- `id`: Primary key
- `timestamp`: When the image was taken
- `image_data`: Original image bytes
- `compressed_data`: Compressed image bytes
- `width`, `height`: Image dimensions
- `format`: Image format (JPEG, PNG, WebP)
- `metadata`: JSON metadata

### `cached_videos`
Temporary video segments for faster playback.
- `id`: Primary key
- `start_time`, `end_time`: Time range covered
- `video_data`: Video bytes
- `duration_seconds`: Video duration
- `width`, `height`, `fps`, `codec`: Video properties
- `last_accessed`: For cache cleanup

### `built_videos`
Final rendered timelapse videos.
- `id`: Primary key
- `name`: Video name
- `description`: Video description
- `video_data`: Video bytes
- `start_time`, `end_time`: Time range
- `duration_seconds`: Video duration
- `image_count`: Number of images used
- `metadata`: JSON metadata

### `video_build_jobs`
Queue for video building tasks.
- `id`: Primary key
- `name`: Job name
- `status`: pending, processing, completed, failed
- `progress`: 0-100
- `built_video_id`: Reference to built video

## Usage Examples

### Add an Image

```python
from app.database_handler import get_db
from PIL import Image
from io import BytesIO

db = get_db()

# Load image
img = Image.open('snapshot.jpg')
img_bytes = BytesIO()
img.save(img_bytes, format='JPEG')

# Add to database
image_id = db.add_image(
    image_data=img_bytes.getvalue(),
    width=img.width,
    height=img.height
)
```

### Get Images by Time Range

```python
from datetime import datetime, timedelta

start_time = datetime.now() - timedelta(hours=24)
end_time = datetime.now()

images = db.get_images_by_time_range(start_time, end_time)
for img in images:
    print(f"Image {img['id']} at {img['timestamp']}")
```

### Add a Cached Video

```python
video_id = db.add_cached_video(
    video_data=video_bytes,
    start_time=start_time,
    end_time=end_time,
    duration_seconds=300.0,
    width=1920,
    height=1080,
    fps=30
)
```

### Add a Built Video

```python
video_id = db.add_built_video(
    name="My Timelapse",
    video_data=video_bytes,
    start_time=start_time,
    end_time=end_time,
    duration_seconds=60.0,
    width=1920,
    height=1080,
    description="24-hour timelapse"
)
```

### Get Database Statistics

```python
stats = db.get_database_stats()
print(f"Images: {stats['image_count']}")
print(f"Total size: {stats['images_size_mb']:.2f} MB")
```

### Cleanup Old Data

```python
# Delete images older than 30 days
# Delete cached videos not accessed in 7 days
results = db.cleanup_database(image_days=30, cache_days=7)
print(f"Deleted {results['images_deleted']} images")
print(f"Deleted {results['cached_videos_deleted']} cached videos")
```

## Running the Demo

To see all features in action:

```powershell
python example_db_usage.py
```

This will:
1. Create sample images
2. Store them in the database
3. Create cached and built videos
4. Query and retrieve data
5. Show statistics

## Troubleshooting

### "psycopg.OperationalError: connection failed"

- Make sure PostgreSQL service is running
- Check your password in `.env`
- Verify the database exists: `psql -U postgres -l`

### "database does not exist"

```sql
psql -U postgres
CREATE DATABASE timelapse_db;
\q
```

### "permission denied"

- Check PostgreSQL user permissions
- Make sure the user has CREATE and SELECT privileges

### Check PostgreSQL Service Status (Windows)

```powershell
# Check if service is running
Get-Service -Name postgresql*

# Start service if stopped
Start-Service postgresql-x64-14  # Adjust version number
```

## Performance Tips

1. **Use compressed images** when possible:
   ```python
   images = db.get_latest_images(count=10, compressed=True)
   ```

2. **Limit query results**:
   ```python
   images = db.get_images_by_time_range(start, end, limit=100)
   ```

3. **Regular cleanup**:
   ```python
   # Schedule this to run daily
   db.cleanup_database(image_days=30, cache_days=7)
   ```

4. **Use indexes** - Already created automatically by schema

## Backup and Restore

### Backup

```powershell
pg_dump -U postgres timelapse_db > backup.sql
```

### Restore

```powershell
psql -U postgres timelapse_db < backup.sql
```

## Support

For issues or questions, check:
- PostgreSQL logs: `C:\Program Files\PostgreSQL\<version>\data\log`
- Application logs: Look for ERROR messages
- Database connection: Test with `psql -U postgres -d timelapse_db`
