#!/usr/bin/env python3
"""
Startup script for Timelapse Workplace
Supports both FastAPI backend and Flask UI
"""

import os
import sys
import argparse
import subprocess
from pathlib import Path

def run_fastapi():
    """Run FastAPI server"""
    print("🚀 Starting FastAPI server...")
    
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", 8000))
    
    cmd = [
        sys.executable, "-m", "uvicorn", 
        "server:app",
        "--host", host,
        "--port", str(port),
        "--reload"
    ]
    
    subprocess.run(cmd)

def run_flask():
    """Run Flask UI"""
    print("🌐 Starting Flask UI...")
    
    # Set Flask environment variables
    os.environ['FLASK_APP'] = 'flask_app.py'
    
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'
    
    cmd = [
        sys.executable, "flask_app.py"
    ]
    
    subprocess.run(cmd)

def run_both():
    """Run both servers (development only)"""
    import threading
    import time
    
    print("🔀 Starting both FastAPI and Flask servers...")
    print("⚠️  This mode is for development only!")
    
    # Start FastAPI in background thread
    fastapi_thread = threading.Thread(target=run_fastapi, daemon=True)
    fastapi_thread.start()
    
    # Wait a bit for FastAPI to start
    time.sleep(3)
    
    # Start Flask in main thread
    run_flask()

def main():
    parser = argparse.ArgumentParser(description="Timelapse Workplace Startup")
    parser.add_argument("--mode", choices=["fastapi", "flask", "both"], 
                       default="flask", help="Server mode to run")
    parser.add_argument("--port", type=int, help="Port to run on")
    
    args = parser.parse_args()
    
    # Override port if specified
    if args.port:
        os.environ['PORT'] = str(args.port)
    
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    print("=" * 50)
    print("🎬 Timelapse Workplace")
    print("=" * 50)
    
    if args.mode == "fastapi":
        print("Mode: FastAPI Backend Server")
        print(f"URL: http://localhost:{os.getenv('PORT', 8000)}")
        run_fastapi()
    elif args.mode == "flask":
        print("Mode: Flask Web UI")
        print(f"URL: http://localhost:{os.getenv('PORT', 5000)}")
        run_flask()
    elif args.mode == "both":
        print("Mode: Both servers (development)")
        print(f"FastAPI: http://localhost:{os.getenv('PORT', 8000)}")
        print(f"Flask UI: http://localhost:5000")
        run_both()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 Shutting down...")
        sys.exit(0)
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)