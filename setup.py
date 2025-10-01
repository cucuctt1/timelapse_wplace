#!/usr/bin/env python3
"""
Setup script for Timelapse Workplace
"""

import os
import sys
import subprocess
import shutil
from pathlib import Path

def run_command(cmd, check=True):
    """Run a command and return the result"""
    print(f"Running: {cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and result.returncode != 0:
        print(f"Error running command: {cmd}")
        print(f"stdout: {result.stdout}")
        print(f"stderr: {result.stderr}")
        sys.exit(1)
    return result

def check_python_version():
    """Check if Python version is 3.8+"""
    if sys.version_info < (3, 8):
        print("Error: Python 3.8 or higher is required")
        sys.exit(1)
    print(f"✅ Python {sys.version.split()[0]} detected")

def check_git():
    """Check if git is installed"""
    try:
        result = run_command("git --version", check=False)
        if result.returncode == 0:
            print(f"✅ {result.stdout.strip()}")
            return True
    except:
        pass
    print("❌ Git not found. Please install Git first.")
    return False

def install_dependencies():
    """Install Python dependencies"""
    print("\n📦 Installing Python dependencies...")
    
    # Upgrade pip first
    run_command(f"{sys.executable} -m pip install --upgrade pip")
    
    # Install requirements
    if os.path.exists("requirements.txt"):
        run_command(f"{sys.executable} -m pip install -r requirements.txt")
    else:
        print("❌ requirements.txt not found")
        sys.exit(1)
    
    print("✅ Dependencies installed successfully")

def setup_environment():
    """Setup environment file"""
    print("\n⚙️  Setting up environment...")
    
    env_file = ".env"
    env_example = ".env.example"
    
    if os.path.exists(env_file):
        print("✅ .env file already exists")
        return
    
    if os.path.exists(env_example):
        shutil.copy(env_example, env_file)
        print("✅ Created .env from .env.example")
    else:
        # Create basic .env file
        env_content = """# Timelapse Workplace Configuration

# Capture coordinates (format: tile_x,tile_y,crop_x,crop_y)
CORD_START=1983,1387,792,878
CORD_END=1984,1388,91,177

# PostgreSQL Database Configuration
# Replace with your actual database URL
DATABASE_URL=postgresql://username:password@host:port/database_name

# Capture settings
INTERVAL=60

# Server settings
HOST=0.0.0.0
PORT=8000

# Optional: Backup settings
BACKUP_DIR=backups
MAX_CHUNK_SIZE_MB=50
"""
        
        with open(env_file, 'w') as f:
            f.write(env_content)
        print("✅ Created basic .env file")
    
    print("⚠️  Please edit .env file with your actual configuration!")

def create_directories():
    """Create necessary directories"""
    print("\n📁 Creating directories...")
    
    directories = [
        "backups",
        "logs",
        "app/__pycache__"  # This will be created automatically, but good to mention
    ]
    
    for directory in directories:
        if directory.endswith("__pycache__"):
            continue  # Skip pycache
        Path(directory).mkdir(exist_ok=True)
        print(f"✅ Created directory: {directory}")

def run_tests():
    """Run basic tests to verify installation"""
    print("\n🧪 Running basic tests...")
    
    # Test imports
    try:
        import fastapi
        import asyncpg
        import PIL
        import numpy
        print("✅ All required packages imported successfully")
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return False
    
    # Test database handler import
    try:
        sys.path.insert(0, os.getcwd())
        from app.database_handler import DatabaseHandler
        print("✅ Database handler can be imported")
    except ImportError as e:
        print(f"❌ Database handler import error: {e}")
        return False
    
    return True

def show_next_steps():
    """Show next steps to the user"""
    print("\n🎉 Setup completed successfully!")
    print("\n📋 Next steps:")
    print("1. Edit .env file with your PostgreSQL database URL")
    print("2. Update capture coordinates in .env if needed")
    print("3. Start the server with: python server.py")
    print("4. Access the API at: http://localhost:8000")
    print("5. Check API health at: http://localhost:8000/health")
    print("\n📚 Additional commands:")
    print("- Create backup: python -m app.data_crawler --action backup")
    print("- List backups: python -m app.data_crawler --action list")
    print("- Start capture via API: POST http://localhost:8000/capture/start")
    print("\n📖 See README.md for more detailed usage instructions")

def main():
    """Main setup function"""
    print("🚀 Timelapse Workplace Setup")
    print("=" * 40)
    
    # Check requirements
    check_python_version()
    
    # Optional git check
    check_git()
    
    # Setup
    install_dependencies()
    setup_environment()
    create_directories()
    
    # Test installation
    if not run_tests():
        print("❌ Setup completed with errors. Please check the error messages above.")
        sys.exit(1)
    
    # Show next steps
    show_next_steps()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n❌ Setup interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Setup failed with error: {e}")
        sys.exit(1)