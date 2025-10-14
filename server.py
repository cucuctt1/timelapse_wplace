"""
Timelapse Workplace - Web Server
Provides web UI for monitoring, controlling, and viewing timelapse captures
"""

from flask import Flask, render_template, jsonify, request, send_file, Response
import os
import sys
import logging
from datetime import datetime, timedelta
from threading import Thread
import time
from pathlib import Path
import io
from typing import Optional, Tuple, cast

# Add app to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.database.handler import DatabaseHandler
from app.jobs.job_scheduler import JobScheduler, create_scheduler_from_config
from app.video.cache_manager import VideoCacheManager
from app.video.built_manager import BuiltVideoManager
from app.utils.resource_manager import ResourceManager
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')

# Global instances
db_handler = None
job_scheduler = None
cache_manager = None
built_manager = None
resource_manager = None


def _parse_video_dimension(var_name: str) -> Optional[int]:
    """Parse optional video dimension from environment variables."""
    raw = os.getenv(var_name)
    if raw is None:
        return None

    value = raw.strip().lower()
    if value in {"", "auto", "original", "source", "none", "0"}:
        return None

    try:
        dimension = int(value)
        return dimension if dimension > 0 else None
    except ValueError:
        logger.warning(
            "Invalid value '%s' for %s; falling back to source resolution",
            raw,
            var_name
        )
        return None


def _parse_coordinate(var_name: str) -> Optional[Tuple[int, int, int, int]]:
    """Parse coordinate tuples from environment variables."""
    raw = os.getenv(var_name)
    if not raw:
        return None

    parts = [p.strip() for p in raw.split(',') if p.strip()]
    if len(parts) != 4:
        logger.warning("Invalid coordinate format for %s; expected four comma-separated integers", var_name)
        return None

    try:
        values = tuple(int(p) for p in parts)
        return cast(Tuple[int, int, int, int], values)
    except ValueError:
        logger.warning("Non-integer coordinate values found in %s; ignoring", var_name)
        return None


def _parse_bool(var_name: str, default: bool) -> bool:
    raw = os.getenv(var_name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def validate_environment():
    """Ensure required environment configuration is present."""
    env_path = Path('.env')
    if not env_path.exists():
        logger.warning(".env file not found in project root – create one or set environment variables explicitly")
    else:
        logger.info(f"Using environment configuration from {env_path.resolve()}")

    if not os.getenv('DATABASE_URL'):
        required = ['DB_HOST', 'DB_PORT', 'DB_NAME', 'DB_USER']
        missing = [key for key in required if not os.getenv(key)]
        if missing:
            raise RuntimeError(
                "Database configuration missing. Set DATABASE_URL or provide "
                "DB_HOST, DB_PORT, DB_NAME, DB_USER variables in your .env file."
            )


def init_database():
    """Initialize database connection"""
    global db_handler
    db_handler = DatabaseHandler()
    if db_handler.test_connection():
        logger.info("✅ Database connected successfully")
    else:
        logger.warning("⚠️ Database connection failed, but continuing...")


def init_managers():
    """Initialize video managers"""
    global cache_manager, built_manager, resource_manager
    
    # Video managers use get_db() internally
    cache_manager = VideoCacheManager()
    built_manager = BuiltVideoManager()
    
    # Resource manager for RAM/rate limiting
    resource_manager = ResourceManager(
        max_ram_percent=float(os.getenv('MAX_RAM_PERCENT', '80.0')),
        max_requests_per_second=int(os.getenv('MAX_REQUESTS_PER_SECOND', '10')),
        max_chunk_size_mb=float(os.getenv('MAX_CHUNK_SIZE_MB', '100.0'))
    )
    
    logger.info("✅ Managers initialized")


def init_scheduler():
    """Initialize job scheduler"""
    global job_scheduler
    
    # Create scheduler from environment config
    cord_start = _parse_coordinate('CORD_START')
    cord_end = _parse_coordinate('CORD_END')
    capture_coordinates = (cord_start, cord_end) if cord_start and cord_end else None

    video_width = _parse_video_dimension('CACHE_VIDEO_WIDTH')
    video_height = _parse_video_dimension('CACHE_VIDEO_HEIGHT')
    capture_use_chunked = _parse_bool('CAPTURE_USE_CHUNKED', True)
    try:
        capture_max_tiles_per_chunk = int(os.getenv('CAPTURE_MAX_TILES_PER_CHUNK', '10'))
        if capture_max_tiles_per_chunk <= 0:
            raise ValueError("must be positive")
    except ValueError:
        logger.warning("Invalid CAPTURE_MAX_TILES_PER_CHUNK; defaulting to 10")
        capture_max_tiles_per_chunk = 10

    config = {
        'capture_interval': int(os.getenv('CAPTURE_INTERVAL_SECONDS', '300')),
        'target_quality': int(os.getenv('CAPTURE_QUALITY', '85')),
        'frames_per_cache': int(os.getenv('FRAMES_PER_CACHE_VIDEO', '100')),
        'video_fps': int(os.getenv('CACHE_VIDEO_FPS', '30')),
        'video_width': video_width,
        'video_height': video_height,
        'capture_coordinates': capture_coordinates,
        'capture_use_chunked': capture_use_chunked,
        'capture_max_tiles_per_chunk': capture_max_tiles_per_chunk,
        'build_interval_hours': int(os.getenv('BUILD_INTERVAL_HOURS', '24'))
    }
    
    job_scheduler = create_scheduler_from_config(config)
    logger.info("Job scheduler created")


# ============================================================================
# Web Routes
# ============================================================================

@app.route('/')
def index():
    """Main dashboard"""
    return render_template('dashboard.html')


@app.route('/api/status')
def api_status():
    """Get system status"""
    try:
        # Get database stats
        db_stats = {
            'connected': db_handler is not None,
            'total_images': 0,
            'total_videos': 0,
            'cache_videos': 0,
            'built_videos': 0,
            'total_size_mb': 0
        }
        
        if db_handler:
            try:
                db_stats['total_images'] = db_handler.get_image_count()
                db_stats['total_size_mb'] = round(db_handler.get_images_total_size() / (1024 * 1024), 2)
            except:
                pass
        
        # Get job scheduler stats
        job_stats = {}
        if job_scheduler:
            job_stats = job_scheduler.get_stats()
        
        # Get resource stats
        resource_stats = {}
        if resource_manager:
            resource_stats = resource_manager.get_status()
        
        # Calculate time to next capture
        next_capture_seconds = None
        if job_scheduler and hasattr(job_scheduler, 'last_capture_time'):
            if job_scheduler.last_capture_time:
                elapsed = time.time() - job_scheduler.last_capture_time
                next_capture_seconds = max(0, job_scheduler.capture_interval - elapsed)
            else:
                next_capture_seconds = 0
        
        return jsonify({
            'status': 'online',
            'timestamp': datetime.now().isoformat(),
            'database': db_stats,
            'jobs': job_stats,
            'resources': resource_stats,
            'next_capture_seconds': next_capture_seconds
        })
        
    except Exception as e:
        logger.error(f"Error getting status: {e}")
        return jsonify({'status': 'error', 'error': str(e)}), 500


@app.route('/api/preview')
def api_preview():
    """Get cache video for preview"""
    try:
        if not db_handler:
            return jsonify({'error': 'Database not initialized'}), 500
        
        # Get latest cache videos (check a few in case of empty payloads)
        cache_videos = db_handler.list_cached_videos(limit=5, order_by='created_at')

        if not cache_videos:
            return jsonify({'error': 'No cache video available'}), 404

        preview_video = None
        preview_size = 0
        for candidate in cache_videos:
            video_bytes = candidate.get('video_data')
            size_bytes = candidate.get('file_size') or (len(video_bytes) if video_bytes else 0)

            if not video_bytes or size_bytes <= 0:
                logger.debug(
                    "Skipping cached video %s due to empty data (size=%s)",
                    candidate.get('id'),
                    size_bytes
                )
                continue

            preview_video = dict(candidate)
            preview_size = size_bytes
            # Remove raw bytes to avoid holding large data and accidental serialization
            preview_video.pop('video_data', None)
            break

        if not preview_video:
            return jsonify({'error': 'No cache video available'}), 404

        return jsonify({
            'id': preview_video['id'],
            'created_at': preview_video['created_at'].isoformat() if preview_video.get('created_at') else None,
            'frame_count': preview_video.get('frame_count', 0) or 0,
            'size_mb': round(preview_size / (1024 * 1024), 2) if preview_size else 0,
            'duration_seconds': preview_video.get('duration_seconds'),
            'width': preview_video.get('width'),
            'height': preview_video.get('height'),
            'start_time': preview_video.get('start_time').isoformat() if preview_video.get('start_time') else None,
            'end_time': preview_video.get('end_time').isoformat() if preview_video.get('end_time') else None,
            'url': f"/api/video/cache/{preview_video['id']}"
        })
        
    except Exception as e:
        logger.error(f"Error getting preview: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/latest-frame')
def api_latest_frame():
    """Get latest captured frame info"""
    try:
        if not db_handler:
            return jsonify({'error': 'Database not initialized'}), 500
        
        # Get latest image from database (use 'count' parameter, not 'limit')
        latest_images = db_handler.get_latest_images(count=1)
        
        if not latest_images or len(latest_images) == 0:
            return jsonify({'error': 'No frames available'}), 404
        
        frame = latest_images[0]
        captured_at = frame.get('timestamp') or frame.get('captured_at')
        
        return jsonify({
            'id': frame['id'],
            'captured_at': captured_at.isoformat() if captured_at else None,
            'width': frame.get('width', 0),
            'height': frame.get('height', 0),
            'size_kb': round(frame.get('file_size', 0) / 1024, 2),
            'url': f"/api/frame/{frame['id']}"
        })
        
    except Exception as e:
        logger.error(f"Error getting latest frame: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/frame/<int:frame_id>')
def api_frame(frame_id):
    """Get frame image"""
    try:
        if not db_handler:
            return "Database not initialized", 500
        
        # Get image from database
        image = db_handler.get_image(frame_id)
        
        if not image:
            return "Frame not found", 404

        image_data = image.get('image_data') or image.get('data') or image.get('compressed_data')
        if isinstance(image_data, memoryview):
            image_data = image_data.tobytes()
        if not image_data:
            return "Frame not found", 404
        
        captured_at = image.get('captured_at') or image.get('timestamp')
        
        # Return image
        return Response(
            io.BytesIO(image_data),
            mimetype='image/jpeg',
            headers={'Content-Disposition': f'inline; filename="frame_{frame_id}.jpg"',
                     'X-Captured-At': captured_at.isoformat() if captured_at else ''}
        )
        
    except Exception as e:
        logger.error(f"Error getting frame: {e}")
        return str(e), 500


@app.route('/api/frame/download/<int:frame_id>')
def api_frame_download(frame_id):
    """Download frame image"""
    try:
        if not db_handler:
            return "Database not initialized", 500
        
        # Get image from database
        image = db_handler.get_image(frame_id)
        
        if not image:
            return "Frame not found", 404

        image_data = image.get('image_data') or image.get('data') or image.get('compressed_data')
        if isinstance(image_data, memoryview):
            image_data = image_data.tobytes()
        if not image_data:
            return "Frame not found", 404
        captured_at = image.get('captured_at') or image.get('timestamp')
        
        # Generate filename with timestamp
        if captured_at:
            filename = f"frame_{captured_at.strftime('%Y%m%d_%H%M%S')}.jpg"
        else:
            filename = f"frame_{frame_id}.jpg"
        
        # Return image as download
        return Response(
            io.BytesIO(image_data),
            mimetype='image/jpeg',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'}
        )
        
    except Exception as e:
        logger.error(f"Error downloading frame: {e}")
        return str(e), 500


@app.route('/api/video/cache/<int:video_id>')
def api_video_cache(video_id):
    """Stream cache video"""
    try:
        if not db_handler:
            return "Database not initialized", 500
        
        # Get video from database
        video = db_handler.get_cached_video(video_id)
        
        if not video or not video.get('video_data'):
            return "Video not found", 404
        
        video_data = video['video_data']
        
        # Return video as streaming response
        return Response(
            io.BytesIO(video_data),
            mimetype='video/mp4',
            headers={'Content-Disposition': f'inline; filename="cache_{video_id}.mp4"'}
        )
        
    except Exception as e:
        logger.error(f"Error streaming cache video: {e}")
        return str(e), 500


@app.route('/api/video/cache/download/<int:video_id>')
def api_video_cache_download(video_id):
    """Download cache video"""
    try:
        if not db_handler:
            return "Database not initialized", 500

        video = db_handler.get_cached_video(video_id)

        if not video:
            return "Video not found", 404

        video_data = video.get('video_data')
        if not video_data:
            return "Video data not available", 404

        start_time = video.get('start_time')
        end_time = video.get('end_time')
        if start_time and end_time:
            filename = f"cache_{start_time.strftime('%Y%m%d_%H%M%S')}_{end_time.strftime('%Y%m%d_%H%M%S')}.mp4"
        else:
            filename = f"cache_{video_id}.mp4"

        return Response(
            io.BytesIO(video_data),
            mimetype='video/mp4',
            headers={
                'Content-Disposition': f'attachment; filename="{filename}"',
                'Content-Length': str(len(video_data))
            }
        )

    except Exception as e:
        logger.error(f"Error downloading cache video: {e}")
        return str(e), 500


@app.route('/api/videos/built')
def api_videos_built():
    """Get list of built videos"""
    try:
        if not db_handler:
            return jsonify({'error': 'Database not initialized'}), 500
        
        # Get all built videos from database (ordered by created_at DESC by default)
        # Use 'include_data' parameter, not 'include_video_data'
        videos = db_handler.list_built_videos(limit=100, offset=0, include_data=False)
        
        video_list = []
        for video in videos:
            video_list.append({
                'id': video['id'],
                'name': video.get('name', f"Video {video['id']}"),
                'created_at': video['created_at'].isoformat() if video.get('created_at') else None,
                'frame_count': video.get('frame_count', 0),
                'size_mb': round(video.get('file_size', 0) / (1024 * 1024), 2),
                'tags': video.get('tags', []),
                'download_url': f"/api/video/download/{video['id']}"
            })
        
        return jsonify({'videos': video_list})
        
    except Exception as e:
        logger.error(f"Error getting built videos: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/video/download/<int:video_id>')
def api_video_download(video_id):
    """Download built video"""
    try:
        if not db_handler:
            return "Database not initialized", 500
        
        # Get video data from database
        video = db_handler.get_built_video(video_id)
        
        if not video:
            return "Video not found", 404
        
        video_data = video.get('video_data')
        if not video_data:
            return "Video data not available", 404
        
        # Create filename
        name = video.get('name', f"video_{video_id}")
        filename = f"{name}.mp4"
        
        # Return video as download
        return Response(
            io.BytesIO(video_data),
            mimetype='video/mp4',
            headers={
                'Content-Disposition': f'attachment; filename="{filename}"',
                'Content-Length': str(len(video_data))
            }
        )
        
    except Exception as e:
        logger.error(f"Error downloading video: {e}")
        return str(e), 500


@app.route('/api/video/rebuild', methods=['POST'])
def api_video_rebuild():
    """Trigger video rebuild"""
    try:
        if not job_scheduler:
            return jsonify({'error': 'Job scheduler not initialized'}), 500
        
        # Get optional parameters
        data = request.get_json() or {}
        name = data.get('name')
        tags = data.get('tags', [])
        
        # Trigger build job
        # This should be async, but for simplicity we'll return immediately
        result = {
            'status': 'queued',
            'message': 'Video rebuild has been queued',
            'timestamp': datetime.now().isoformat()
        }
        
        # In background, trigger the build
        def build_video():
            try:
                if hasattr(job_scheduler, 'build_job'):
                    # Only pass valid parameters
                    job_scheduler.build_job.build_complete_video(
                        name=name,
                        tags=tags
                    )
                    logger.info("Video rebuild completed")
            except Exception as e:
                logger.error(f"Video rebuild failed: {e}")
        
        thread = Thread(target=build_video, daemon=True)
        thread.start()
        
        return jsonify(result)
        
    except Exception as e:
        logger.error(f"Error triggering rebuild: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/capture/manual', methods=['POST'])
def api_capture_manual():
    """Trigger manual capture"""
    try:
        if not job_scheduler:
            return jsonify({'error': 'Job scheduler not initialized'}), 500
        
        # Trigger capture
        def capture():
            try:
                if hasattr(job_scheduler, 'capture_job'):
                    success = job_scheduler.capture_job.run_once()
                    logger.info(f"Manual capture: {'success' if success else 'failed'}")
            except Exception as e:
                logger.error(f"Manual capture failed: {e}")
        
        thread = Thread(target=capture, daemon=True)
        thread.start()
        
        return jsonify({
            'status': 'queued',
            'message': 'Manual capture has been queued'
        })
        
    except Exception as e:
        logger.error(f"Error triggering capture: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/scheduler/start', methods=['POST'])
def api_scheduler_start():
    """Start job scheduler"""
    try:
        if not job_scheduler:
            return jsonify({'error': 'Job scheduler not initialized'}), 500
        
        if job_scheduler.running:
            return jsonify({'message': 'Scheduler already running'})
        
        # Start in background
        job_scheduler.start_background()
        
        return jsonify({
            'status': 'started',
            'message': 'Job scheduler started'
        })
        
    except Exception as e:
        logger.error(f"Error starting scheduler: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/scheduler/stop', methods=['POST'])
def api_scheduler_stop():
    """Stop job scheduler"""
    try:
        if not job_scheduler:
            return jsonify({'error': 'Job scheduler not initialized'}), 500
        
        if not job_scheduler.running:
            return jsonify({'message': 'Scheduler already stopped'})
        
        job_scheduler.stop()
        
        return jsonify({
            'status': 'stopped',
            'message': 'Job scheduler stopped'
        })
        
    except Exception as e:
        logger.error(f"Error stopping scheduler: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# Initialization
# ============================================================================

def init_app():
    """Initialize application"""
    logger.info("🚀 Initializing application...")
    
    try:
        validate_environment()
        init_database()
        init_managers()
        init_scheduler()
        
        logger.info("✅ Application initialized successfully")
        
    except Exception as e:
        logger.error(f"❌ Failed to initialize application: {e}")
        logger.exception(e)
        raise


# ============================================================================
# Main
# ============================================================================

if __name__ == '__main__':
    # Initialize
    init_app()
    
    # Get config
    host = os.getenv('SERVER_HOST', '0.0.0.0')
    port = int(os.getenv('SERVER_PORT', '5000'))
    debug = os.getenv('DEBUG', 'False').lower() == 'true'
    
    logger.info(f"Starting server on {host}:{port}")
    logger.info(f"Debug mode: {debug}")
    
    # Start server
    app.run(host=host, port=port, debug=debug)
