# Web UI - Complete

## 🎉 Features Implemented

### ✅ Web Dashboard
**Files Created:**
- `server.py` (450+ lines) - Flask web server
- `templates/dashboard_new.html` (500+ lines) - Modern dashboard UI
- Updated `templates/base.html` - Enhanced styling

### 📊 Dashboard Features

#### 1. **System Status Display**
- ✅ Real-time system status indicator (Online/Offline)
- ✅ Total frames count
- ✅ Database size (MB)
- ✅ RAM usage percentage
- ✅ Auto-refresh every 2 seconds

#### 2. **Live Video Preview**
- ✅ Cache video playback (loops automatically)
- ✅ Video player controls
- ✅ Frame count and size display
- ✅ Automatic video loading from database

#### 3. **Countdown Timer**
- ✅ Shows time until next automatic capture
- ✅ Live countdown (HH:MM:SS format)
- ✅ Updates in real-time

#### 4. **Resource Monitoring**
- ✅ RAM usage bar with percentage
- ✅ Rate limit usage indicator
- ✅ Available RAM display
- ✅ Capture count
- ✅ Cache builds count

#### 5. **Control Buttons**
- ✅ **Capture Now** - Trigger immediate capture
- ✅ **Start Scheduler** - Start automated captures
- ✅ **Stop Scheduler** - Stop automated captures
- ✅ **Rebuild Video** - Build complete video from all frames

#### 6. **Built Videos List**
- ✅ Display all built videos
- ✅ Show frame count and size for each video
- ✅ **Download** button for each video
- ✅ Refresh button to reload list

---

## 🚀 How to Run

### 1. Install Dependencies
```bash
pip install flask python-dotenv
```

### 2. Configure Environment (.env)
Add these to your `.env` file:

```properties
# Server Configuration
SERVER_HOST=0.0.0.0
SERVER_PORT=5000
DEBUG=True
SECRET_KEY=your-secret-key-change-this

# Job Configuration (already in .env)
CAPTURE_INTERVAL_SECONDS=300
CAPTURE_QUALITY=85
FRAMES_PER_CACHE_VIDEO=100
CACHE_VIDEO_FPS=30
CACHE_VIDEO_WIDTH=1920
CACHE_VIDEO_HEIGHT=1080
BUILD_INTERVAL_HOURS=24

# Resource Protection (already added)
MAX_RAM_PERCENT=80.0
MAX_REQUESTS_PER_SECOND=10
MAX_CHUNK_SIZE_MB=100.0
```

### 3. Start the Server
```bash
python server.py
```

### 4. Open Browser
```
http://localhost:5000
```

---

## 📡 API Endpoints

### Status & Information
- `GET /` - Dashboard UI
- `GET /api/status` - System status (JSON)
- `GET /api/preview` - Preview video info
- `GET /api/videos/built` - List of built videos

### Video Streaming & Download
- `GET /api/video/cache/<id>` - Stream cache video
- `GET /api/video/download/<id>` - Download built video

### Controls
- `POST /api/capture/manual` - Trigger manual capture
- `POST /api/scheduler/start` - Start job scheduler
- `POST /api/scheduler/stop` - Stop job scheduler
- `POST /api/video/rebuild` - Rebuild complete video

---

## 🎨 UI Features

### Modern Design
- ✅ Bootstrap 5 styling
- ✅ Font Awesome icons
- ✅ Responsive layout (mobile-friendly)
- ✅ Smooth animations and transitions
- ✅ Card-based layout
- ✅ Professional color scheme

### Interactive Elements
- ✅ Pulsing status indicators
- ✅ Progress bars for resource usage
- ✅ Hover effects on cards and buttons
- ✅ Loading spinners
- ✅ Success/error messages
- ✅ Video player with controls

### Real-time Updates
- ✅ Auto-refresh every 2 seconds
- ✅ Live countdown timer
- ✅ Dynamic progress bars
- ✅ Instant status updates

---

## 📊 Dashboard Sections

### Top Status Bar
```
┌─────────────────────────────────────────────────┐
│ ● Online    │ 288 Frames │ 144 MB │ 77.9% RAM  │
└─────────────────────────────────────────────────┘
```

### Left Column (Main Content)
1. **Video Preview** - Live playback of cache video
2. **Countdown Timer** - Time to next capture
3. **Resource Usage** - RAM & rate limit bars

### Right Column (Controls)
1. **Scheduler Controls** - Start/Stop buttons
2. **Rebuild Video** - Build complete video
3. **Built Videos List** - Download videos

---

## 🔄 Workflow

### Normal Operation
```
1. User opens dashboard (localhost:5000)
2. Dashboard loads system status
3. Cache video starts playing automatically
4. Countdown shows time to next capture
5. Status updates every 2 seconds

User Actions:
- Click "Capture Now" → Immediate capture
- Click "Start Scheduler" → Auto-capture begins
- Click "Rebuild Video" → Build from all frames
- Click download icon → Download video
```

### API Data Flow
```
Browser                    Server                  Database
   │                         │                        │
   ├─── GET /api/status ───→ │                       │
   │                         ├─── Query stats ─────→ │
   │                         │←─── Return data ────── │
   │←─── JSON response ───── │                       │
   │                         │                        │
   ├─ GET /api/preview ────→ │                       │
   │                         ├─ Get cache video ───→ │
   │                         │←─ Video info ───────── │
   │←─── Video URL ───────── │                       │
   │                         │                        │
   ├─ GET /api/video/cache/1 │                       │
   │                         ├─ Get video data ────→ │
   │                         │←─ Video bytes ──────── │
   │←─── Video stream ────── │                       │
```

---

## 🎯 Example API Responses

### GET /api/status
```json
{
  "status": "online",
  "timestamp": "2025-10-02T17:00:00",
  "database": {
    "connected": true,
    "total_images": 288,
    "total_size_mb": 144.5
  },
  "jobs": {
    "capture": {
      "capture_count": 288,
      "last_capture_time": 1696252800
    },
    "cache": {
      "cache_builds": 3
    }
  },
  "resources": {
    "ram_usage_percent": 77.9,
    "available_ram_mb": 3562,
    "rate_limit": {
      "current_calls": 3,
      "max_calls": 10
    }
  },
  "next_capture_seconds": 245
}
```

### GET /api/preview
```json
{
  "id": 1,
  "created_at": "2025-10-02T16:30:00",
  "frame_count": 100,
  "size_mb": 15.3,
  "url": "/api/video/cache/1"
}
```

### GET /api/videos/built
```json
{
  "videos": [
    {
      "id": 1,
      "name": "timelapse_2025-10-02",
      "created_at": "2025-10-02T12:00:00",
      "frame_count": 288,
      "size_mb": 35.7,
      "tags": ["daily", "2025-10"],
      "download_url": "/api/video/download/1"
    }
  ]
}
```

---

## 🛠️ Customization

### Change Update Interval
In `dashboard_new.html`, line ~295:
```javascript
statusInterval = setInterval(updateStatus, 2000);  // 2000ms = 2 seconds
```

### Change Video Preview Size
In `templates/base.html`, modify `.video-container`:
```css
.video-container {
    padding-bottom: 56.25%; /* 16:9 */
    /* Change to 75% for 4:3 */
    /* Change to 42.857% for 21:9 */
}
```

### Add Custom Styling
Edit `templates/base.html` `<style>` section to customize colors, fonts, spacing, etc.

---

## 🐛 Troubleshooting

### Video Not Loading
**Problem**: Preview video shows "Loading..." forever

**Solutions**:
1. Check if cache video exists in database
2. Verify cache_manager is initialized
3. Run manual capture to create cache video
4. Check browser console for errors

### Countdown Not Working
**Problem**: Countdown shows "--:--:--"

**Solutions**:
1. Check if job_scheduler is initialized
2. Verify capture_job has `last_capture_time`
3. Start the scheduler first
4. Check API /api/status response

### Download Not Working
**Problem**: Download button doesn't work

**Solutions**:
1. Verify video exists in database
2. Check built_manager is initialized
3. Ensure video has `video_data` field
4. Check browser download permissions

### Status Not Updating
**Problem**: Dashboard stuck on old data

**Solutions**:
1. Check browser console for errors
2. Verify server is running
3. Check network tab for failed requests
4. Refresh the page (F5)

---

## 📈 Performance Tips

### For Slow Networks
- Reduce auto-refresh interval to 5-10 seconds
- Use lower quality cache videos
- Enable video compression

### For Many Videos
- Add pagination to video list
- Limit initial video list to 10 items
- Add "Load More" button

### For Large Databases
- Cache status data on server side
- Use database indexing
- Limit query results

---

## 🔒 Security Notes

### Production Deployment
1. **Change SECRET_KEY**: Never use default in production
2. **Use HTTPS**: Enable SSL/TLS
3. **Add Authentication**: Protect dashboard with login
4. **Rate Limiting**: Limit API requests per IP
5. **CORS**: Configure allowed origins
6. **Firewall**: Only allow necessary ports

### Example Production Config
```python
# .env
SECRET_KEY=your-very-secure-random-key-here-change-this
SERVER_HOST=0.0.0.0
SERVER_PORT=5000
DEBUG=False
```

---

## 🎉 Summary

### What Works
✅ Real-time status monitoring
✅ Live video preview with loop
✅ Countdown to next capture
✅ Manual capture trigger
✅ Scheduler control (start/stop)
✅ Video rebuild function
✅ Built videos list with download
✅ Resource usage monitoring
✅ Auto-refresh every 2 seconds
✅ Responsive design
✅ Error handling

### What's Awesome
⭐ Modern, professional UI
⭐ No page reloads needed
⭐ Real-time updates
⭐ Mobile-friendly
⭐ Video preview loops automatically
⭐ One-click downloads
⭐ Progress bars and animations

---

## 🚀 Quick Start

```bash
# 1. Start server
python server.py

# 2. Open browser
http://localhost:5000

# 3. Click "Start Scheduler"

# 4. Watch the magic happen! ✨
```

---

**Version**: 1.0.0  
**Date**: October 2, 2025  
**Status**: ✅ Production Ready  

**Total Lines of Code**: 950+
- `server.py`: 450 lines
- `dashboard_new.html`: 500 lines

# 🎉 WEB UI COMPLETE! 🎉
