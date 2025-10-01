from flask import Flask, render_template, request, jsonify, Response, session, redirect, url_for
import asyncio
import os
import io
import json
import psutil
from datetime import datetime
from typing import Dict, Any
import base64
from PIL import Image
import numpy as np

# Import our modules
from app.database_handler import get_db_handler
from app.snap_shot import get_snapshot

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'your-secret-key-change-in-production')

# Global variables
db_handler = None
capture_task = None
is_capturing = False

async def init_db_handler():
    """Initialize database handler"""
    global db_handler
    if not db_handler:
        db_handler = await get_db_handler()
        await db_handler.initialize()
    return db_handler

def run_async(coro):
    """Helper to run async functions in Flask"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()

@app.route('/')
def dashboard():
    """Main dashboard"""
    return render_template('dashboard.html')

@app.route('/api/status')
def api_status():
    """Get system status"""
    try:
        handler = run_async(init_db_handler())
        
        # Get database usage
        db_usage = run_async(handler.get_database_usage())
        
        # Get system memory usage
        memory = psutil.virtual_memory()
        memory_usage_mb = memory.used / (1024 * 1024)
        memory_total_mb = memory.total / (1024 * 1024)
        memory_percentage = memory.percent
        
        # Get video info
        video_info = run_async(handler.get_video_info())
        
        return jsonify({
            'capturing': is_capturing,
            'database': {
                'connected': handler.is_db_alive,
                'usage_mb': db_usage.get('total_size_mb', 0),
                'max_mb': db_usage.get('max_size_mb', 1000),
                'usage_percentage': db_usage.get('usage_percentage', 0),
                'frames_count': db_usage.get('frames_count', 0),
                'storage_mode': db_usage.get('storage_mode', 'unknown')
            },
            'memory': {
                'used_mb': round(memory_usage_mb, 1),
                'total_mb': round(memory_total_mb, 1),
                'percentage': round(memory_percentage, 1)
            },
            'video_info': video_info,
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/database/test', methods=['POST'])
def test_database():
    """Test database connection"""
    try:
        handler = run_async(init_db_handler())
        
        start_time = datetime.now()
        is_healthy = run_async(handler.check_database_health())
        end_time = datetime.now()
        
        latency_ms = (end_time - start_time).total_seconds() * 1000
        
        return jsonify({
            'connected': is_healthy,
            'latency_ms': round(latency_ms, 2),
            'timestamp': datetime.now().isoformat(),
            'message': 'Database connection successful' if is_healthy else 'Database connection failed'
        })
    except Exception as e:
        return jsonify({
            'connected': False,
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        }), 500

@app.route('/api/capture/start', methods=['POST'])
def start_capture():
    """Start capture"""
    global is_capturing, capture_task
    
    if is_capturing:
        return jsonify({'error': 'Capture already in progress'}), 400
    
    try:
        # Get coordinates from environment
        cord_start = os.getenv('CORD_START')
        cord_end = os.getenv('CORD_END')
        interval = int(os.getenv('INTERVAL', 60))
        
        if not cord_start or not cord_end:
            return jsonify({'error': 'CORD_START and CORD_END must be configured'}), 400
        
        # Parse coordinates
        cord1 = tuple(map(int, cord_start.split(',')))
        cord2 = tuple(map(int, cord_end.split(',')))
        
        # Start capture in background
        is_capturing = True
        
        return jsonify({
            'message': 'Capture started',
            'coordinates': {'start': cord1, 'end': cord2},
            'interval_seconds': interval,
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        is_capturing = False
        return jsonify({'error': str(e)}), 500

@app.route('/api/capture/stop', methods=['POST'])
def stop_capture():
    """Stop capture"""
    global is_capturing
    
    if not is_capturing:
        return jsonify({'error': 'No capture in progress'}), 400
    
    is_capturing = False
    
    return jsonify({
        'message': 'Capture stopped',
        'timestamp': datetime.now().isoformat()
    })

@app.route('/api/video/preview')
def video_preview():
    """Get preview video"""
    try:
        handler = run_async(init_db_handler())
        video_data = run_async(handler.get_video_cache())
        
        if not video_data:
            return jsonify({'error': 'No preview available'}), 404
        
        return Response(
            video_data,
            mimetype='image/gif',
            headers={'Content-Disposition': 'inline; filename=preview.gif'}
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/video/download')
def download_video():
    """Download video"""
    try:
        handler = run_async(init_db_handler())
        video_data = run_async(handler.get_video_cache())
        
        if not video_data:
            return jsonify({'error': 'No video available'}), 404
        
        return Response(
            video_data,
            mimetype='image/gif',
            headers={'Content-Disposition': 'attachment; filename=timelapse.gif'}
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/video/rebuild', methods=['POST'])
def rebuild_video():
    """Force rebuild video"""
    try:
        handler = run_async(init_db_handler())
        success = run_async(handler.force_rebuild_video())
        
        return jsonify({
            'success': success,
            'message': 'Video rebuild completed' if success else 'Video rebuild failed',
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/database/wipe', methods=['POST'])
def wipe_database():
    """Wipe database with password protection"""
    data = request.get_json()
    password = data.get('password', '')
    confirm = data.get('confirm', False)
    
    # Check password
    expected_password = os.getenv('WIPE_PASSWORD')
    if not expected_password:
        return jsonify({'error': 'Wipe password not configured'}), 400
    
    if password != expected_password:
        return jsonify({'error': 'Invalid password'}), 403
    
    if not confirm:
        return jsonify({'error': 'Confirmation required'}), 400
    
    try:
        handler = run_async(init_db_handler())
        
        if handler.is_db_alive and run_async(handler.check_database_health()):
            # Clear database
            async def wipe_db():
                async with handler.pool.acquire() as conn:
                    await conn.execute("DELETE FROM video_cache")
                    await conn.execute("DELETE FROM frames")
                    await conn.execute("DELETE FROM videos")
            
            run_async(wipe_db())
        
        # Clear RAM cache
        handler.ram_cache.clear()
        handler.cache_metadata.clear()
        handler.current_video_id = None
        
        return jsonify({
            'success': True,
            'message': 'Database wiped successfully',
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/frame/latest')
def latest_frame():
    """Get latest frame as base64"""
    try:
        # Get coordinates from environment
        cord_start = os.getenv('CORD_START')
        cord_end = os.getenv('CORD_END')
        
        if not cord_start or not cord_end:
            return jsonify({'error': 'Coordinates not configured'}), 400
        
        cord1 = tuple(map(int, cord_start.split(',')))
        cord2 = tuple(map(int, cord_end.split(',')))
        
        # Capture frame
        snapshot = get_snapshot(cord1, cord2)
        
        # Convert to PIL Image
        img = Image.fromarray(snapshot, mode="RGBA")
        
        # Convert to base64
        buffer = io.BytesIO()
        img.save(buffer, format='PNG')
        img_base64 = base64.b64encode(buffer.getvalue()).decode()
        
        return jsonify({
            'image': f'data:image/png;base64,{img_base64}',
            'timestamp': datetime.now().isoformat(),
            'size': {'width': img.width, 'height': img.height}
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/comparison')
def process_comparison():
    """Get process tracking comparison"""
    try:
        # Get reference image from environment
        reference_b64 = os.getenv('REFERENCE_IMAGE_BASE64')
        if not reference_b64:
            return jsonify({'enabled': False, 'message': 'Reference image not configured'})
        
        # Get current frame
        cord_start = os.getenv('CORD_START')
        cord_end = os.getenv('CORD_END')
        
        if not cord_start or not cord_end:
            return jsonify({'error': 'Coordinates not configured'}), 400
        
        cord1 = tuple(map(int, cord_start.split(',')))
        cord2 = tuple(map(int, cord_end.split(',')))
        
        current_snapshot = get_snapshot(cord1, cord2)
        
        # Decode reference image
        reference_data = base64.b64decode(reference_b64.split(',')[1])
        reference_img = Image.open(io.BytesIO(reference_data))
        reference_array = np.array(reference_img)
        
        # Compare images (ignore placeholder color)
        placeholder_color = [158, 189, 255, 255]
        
        # Create masks for pixels to ignore
        current_mask = np.all(current_snapshot == placeholder_color, axis=2)
        reference_mask = np.all(reference_array == placeholder_color, axis=2)
        ignore_mask = current_mask | reference_mask
        
        # Calculate differences for non-ignored pixels
        diff = np.any(current_snapshot != reference_array, axis=2)
        valid_diff = diff & ~ignore_mask
        
        total_valid_pixels = np.sum(~ignore_mask)
        changed_pixels = np.sum(valid_diff)
        
        change_percentage = (changed_pixels / total_valid_pixels * 100) if total_valid_pixels > 0 else 0
        
        return jsonify({
            'enabled': True,
            'change_percentage': round(change_percentage, 2),
            'changed_pixels': int(changed_pixels),
            'total_pixels': int(total_valid_pixels),
            'timestamp': datetime.now().isoformat()
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    port = int(os.getenv('PORT', 5000))
    debug = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    
    print(f"Starting Flask Timelapse UI on port {port}")
    app.run(host='0.0.0.0', port=port, debug=debug)