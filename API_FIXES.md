# API Endpoint Fixes - October 2, 2025

## Issues Fixed

### 1. ✅ Missing Dashboard Template
**Problem**: `TemplateNotFound: dashboard.html`  
**Solution**: Renamed `dashboard_new.html` to `dashboard.html`

### 2. ✅ Missing `list_cached_videos` Method
**Problem**: Server called `db_handler.list_cached_videos()` which didn't exist  
**Solution**: 
- Added `list_cached_videos()` method to `app/database/cached_videos.py`
- Added wrapper method in `app/database/handler.py`

### 3. ✅ Wrong Method Calls in API Endpoints
**Problem**: Server was calling methods that don't exist on managers:
- `cache_manager.get_latest_cache()` ❌
- `cache_manager.get_cache_video(id)` ❌
- `built_manager.get_all_videos()` ❌

**Solution**: Changed to use database handler directly:
- `/api/preview` → `db_handler.list_cached_videos(limit=1)`
- `/api/video/cache/<id>` → `db_handler.get_cached_video(id)`
- `/api/videos/built` → `db_handler.list_built_videos(limit=100)`

### 4. ✅ Wrong Method Parameters
**Problem**: `list_built_videos(order_by='created_at')` - method doesn't accept `order_by`  
**Solution**: Changed to `list_built_videos(limit=100, offset=0, include_video_data=False)`

---

## Working API Endpoints

### ✅ GET /
- **Status**: Working
- **Returns**: Dashboard HTML

### ✅ GET /api/status
- **Status**: Working  
- **Returns**: System status, database stats, job stats, resources

### ✅ GET /api/preview
- **Status**: Working
- **Returns**: Latest cache video info for preview
- **Response**:
```json
{
  "id": 4,
  "created_at": "2025-10-02T18:14:19",
  "frame_count": 6,
  "size_mb": 0.03,
  "url": "/api/video/cache/4"
}
```

### ✅ GET /api/video/cache/<id>
- **Status**: Working
- **Returns**: Video stream (MP4)
- **Used by**: Video preview player

### ✅ GET /api/videos/built
- **Status**: Working
- **Returns**: List of all built videos
- **Response**:
```json
{
  "videos": [
    {
      "id": 3,
      "name": "Timelapse 2025-10-02",
      "created_at": "2025-10-02T18:14:18",
      "frame_count": 6,
      "size_mb": 0.03,
      "tags": ["daily", "2025-10"],
      "download_url": "/api/video/download/3"
    }
  ]
}
```

### ✅ POST /api/capture/manual
- **Status**: Working
- **Action**: Triggers manual capture

### ✅ POST /api/scheduler/start
- **Status**: Working
- **Action**: Starts job scheduler

### ✅ POST /api/scheduler/stop
- **Status**: Working
- **Action**: Stops job scheduler

---

## Still Need to Fix

### ⚠️ POST /api/video/rebuild
**Error**: `BuildVideoJob.build_complete_video() got an unexpected keyword argument 'auto_cleanup'`

**Fix Needed**: Check `BuildVideoJob.build_complete_video()` method signature and remove `auto_cleanup` parameter from the call in server.py

---

## Files Modified

1. `server.py` - Fixed API endpoint implementations
2. `app/database/cached_videos.py` - Added `list_cached_videos()` method
3. `app/database/handler.py` - Added `list_cached_videos()` wrapper
4. `templates/dashboard.html` - Renamed from `dashboard_new.html`

---

## Testing Results

✅ Dashboard loads successfully  
✅ Video preview loads and plays  
✅ System status updates every 2 seconds  
✅ Built videos list works (after fix)  
✅ Manual capture works  
✅ Scheduler start/stop works  
⚠️ Video rebuild needs parameter fix  

---

## Next Steps

1. Fix the `auto_cleanup` parameter issue in `/api/video/rebuild`
2. Test video download functionality
3. Verify all error handling works correctly
4. Add loading states for long operations
