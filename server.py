import asyncio
import os
import io
from datetime import datetime
from fastapi import FastAPI, HTTPException, BackgroundTasks, status
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from contextlib import asynccontextmanager
from typing import Dict, Any, Optional

from app.database_handler import get_db_handler
from app.snap_shot import get_snapshot
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Global variables
db_handler = None
capture_task = None
is_capturing = False

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    global db_handler
    
    # Startup
    db_handler = await get_db_handler()
    await db_handler.initialize()
    
    yield
    
    # Shutdown
    global capture_task
    if capture_task and not capture_task.done():
        capture_task.cancel()
        try:
            await capture_task
        except asyncio.CancelledError:
            pass
    
    if db_handler:
        await db_handler.close()

# Create FastAPI application
app = FastAPI(
    title="Timelapse Workplace API",
    description="API for capturing and managing timelapse videos",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure this properly for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    """Root endpoint with API information"""
    return {
        "message": "Timelapse Workplace API",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "status": "/status",
            "start_capture": "/capture/start",
            "stop_capture": "/capture/stop",
            "backup": "/backup",
            "video_info": "/video/info",
            "database_usage": "/database/usage",
            "video_preview": "/video/preview",
            "video_download": "/video/download"
        }
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    global db_handler
    
    if not db_handler:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unhealthy", "reason": "Database handler not initialized"}
        )
    
    db_alive = await db_handler.check_database_health()
    
    return {
        "status": "healthy" if db_alive else "degraded",
        "database": "connected" if db_alive else "disconnected (using cache)",
        "timestamp": datetime.now().isoformat(),
        "cache_frames": len(db_handler.ram_cache) if hasattr(db_handler, 'ram_cache') else 0
    }

@app.get("/status")
async def get_status():
    """Get current system status"""
    global db_handler, is_capturing
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    video_info = await db_handler.get_video_info()
    db_alive = await db_handler.check_database_health()
    
    return {
        "capturing": is_capturing,
        "database_connected": db_alive,
        "storage_mode": "database" if db_alive else "cache",
        "video_info": video_info,
        "system_limits": {
            "max_database_size_mb": db_handler.max_db_size_mb,
            "max_cache_frames": db_handler.max_ram_frames,
            "current_cache_frames": len(db_handler.ram_cache)
        }
    }

@app.post("/capture/start")
async def start_capture(background_tasks: BackgroundTasks):
    """Start timelapse capture"""
    global capture_task, is_capturing, db_handler
    
    if is_capturing:
        raise HTTPException(status_code=400, detail="Capture already in progress")
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    # Get coordinates from environment
    cord_start = os.getenv('CORD_START')
    cord_end = os.getenv('CORD_END')
    interval = int(os.getenv('INTERVAL', 60))  # Default 60 seconds
    
    if not cord_start or not cord_end:
        raise HTTPException(
            status_code=400, 
            detail="CORD_START and CORD_END must be set in environment variables"
        )
    
    try:
        # Parse coordinates (expected format: "x,y,crop_x,crop_y")
        cord1 = tuple(map(int, cord_start.split(',')))
        cord2 = tuple(map(int, cord_end.split(',')))
        
        if len(cord1) != 4 or len(cord2) != 4:
            raise ValueError("Invalid coordinate format")
            
    except (ValueError, AttributeError) as e:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid coordinate format. Expected: 'x,y,crop_x,crop_y'. Error: {e}"
        )
    
    # Start capture task
    capture_task = asyncio.create_task(_capture_loop(cord1, cord2, interval))
    is_capturing = True
    
    return {
        "message": "Capture started",
        "coordinates": {"start": cord1, "end": cord2},
        "interval_seconds": interval,
        "timestamp": datetime.now().isoformat()
    }

@app.post("/capture/stop")
async def stop_capture():
    """Stop timelapse capture"""
    global capture_task, is_capturing
    
    if not is_capturing:
        raise HTTPException(status_code=400, detail="No capture in progress")
    
    if capture_task and not capture_task.done():
        capture_task.cancel()
        try:
            await capture_task
        except asyncio.CancelledError:
            pass
    
    is_capturing = False
    
    return {
        "message": "Capture stopped",
        "timestamp": datetime.now().isoformat()
    }

@app.post("/backup")
async def create_backup(background_tasks: BackgroundTasks):
    """Create local backup of all frames"""
    global db_handler
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    # Run backup in background
    background_tasks.add_task(_run_backup)
    
    return {
        "message": "Backup started in background",
        "timestamp": datetime.now().isoformat()
    }

@app.get("/video/info")
async def get_video_info():
    """Get current video information"""
    global db_handler
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    info = await db_handler.get_video_info()
    if not info:
        raise HTTPException(status_code=404, detail="No video information available")
    
    return info

@app.get("/database/usage")
async def get_database_usage():
    """Get database usage statistics"""
    global db_handler
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    usage = await db_handler.get_database_usage()
    return usage

@app.get("/video/preview")
async def get_video_preview():
    """Get preview video (cached, no processing delay)"""
    global db_handler
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    video_data = await db_handler.get_video_cache()
    
    if not video_data:
        raise HTTPException(status_code=404, detail="No preview video available")
    
    return StreamingResponse(
        io.BytesIO(video_data),
        media_type="image/gif",
        headers={"Content-Disposition": "inline; filename=preview.gif"}
    )

@app.get("/video/download")
async def download_video():
    """Download complete video (pre-built, instant download)"""
    global db_handler
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    video_data = await db_handler.get_video_cache()
    
    if not video_data:
        raise HTTPException(status_code=404, detail="No video available for download")
    
    return StreamingResponse(
        io.BytesIO(video_data),
        media_type="image/gif",
        headers={"Content-Disposition": "attachment; filename=timelapse.gif"}
    )

@app.post("/video/rebuild")
async def rebuild_video(background_tasks: BackgroundTasks):
    """Force rebuild video cache"""
    global db_handler
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    # Run rebuild in background
    background_tasks.add_task(_rebuild_video_task)
    
    return {
        "message": "Video rebuild started in background",
        "timestamp": datetime.now().isoformat()
    }

@app.delete("/video/reset")
async def reset_video():
    """Reset current video (start fresh)"""
    global db_handler
    
    if not db_handler:
        raise HTTPException(status_code=503, detail="Database handler not available")
    
    # Clear RAM cache
    db_handler.ram_cache.clear()
    db_handler.cache_metadata.clear()
    
    # Reset current video ID to force new video creation
    db_handler.current_video_id = None
    
    return {
        "message": "Video reset completed",
        "timestamp": datetime.now().isoformat()
    }

async def _capture_loop(cord1: tuple, cord2: tuple, interval: int):
    """Background task for continuous frame capture"""
    global db_handler, is_capturing
    
    try:
        while is_capturing:
            try:
                # Capture frame
                snapshot = get_snapshot(cord1, cord2)
                
                # Save to database/cache
                success = await db_handler.save_frame(
                    snapshot,
                    metadata={
                        "coordinates": {"start": cord1, "end": cord2},
                        "capture_time": datetime.now().isoformat(),
                        "original_size_mb": snapshot.nbytes / (1024 * 1024)
                    }
                )
                
                if success:
                    print(f"Frame captured and saved at {datetime.now()}")
                else:
                    print(f"Failed to save frame at {datetime.now()}")
                
            except Exception as e:
                print(f"Error capturing frame: {e}")
            
            # Wait for next capture
            await asyncio.sleep(interval)
            
    except asyncio.CancelledError:
        print("Capture loop cancelled")
        raise
    finally:
        is_capturing = False

async def _run_backup():
    """Background task for creating backup"""
    global db_handler
    
    try:
        backup_files = await db_handler.create_local_backup()
        print(f"Backup completed: {len(backup_files)} files created")
        return backup_files
    except Exception as e:
        print(f"Backup failed: {e}")
        return []

async def _rebuild_video_task():
    """Background task for rebuilding video"""
    global db_handler
    
    try:
        success = await db_handler.force_rebuild_video()
        if success:
            print(f"Video rebuild completed at {datetime.now()}")
        else:
            print(f"Video rebuild failed at {datetime.now()}")
        return success
    except Exception as e:
        print(f"Video rebuild failed: {e}")
        return False

if __name__ == "__main__":
    # Configuration
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))
    
    print(f"Starting Timelapse Workplace Server on {host}:{port}")
    
    uvicorn.run(
        "server:app",
        host=host,
        port=port,
        reload=True,  # Set to False in production
        log_level="info"
    )