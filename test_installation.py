#!/usr/bin/env python3
"""
Test script to verify the timelapse workplace installation
"""

import sys
import os
import asyncio
from datetime import datetime

# Add current directory to path
sys.path.insert(0, os.getcwd())

def test_imports():
    """Test all required imports"""
    print("🧪 Testing imports...")
    
    try:
        import fastapi
        print("✅ FastAPI imported successfully")
    except ImportError as e:
        print(f"❌ FastAPI import failed: {e}")
        return False
    
    try:
        import asyncpg
        print("✅ AsyncPG imported successfully")
    except ImportError as e:
        print(f"❌ AsyncPG import failed: {e}")
        return False
    
    try:
        import PIL
        from PIL import Image
        print("✅ Pillow imported successfully")
    except ImportError as e:
        print(f"❌ Pillow import failed: {e}")
        return False
    
    try:
        import numpy as np
        print("✅ NumPy imported successfully")
    except ImportError as e:
        print(f"❌ NumPy import failed: {e}")
        return False
    
    try:
        import requests
        print("✅ Requests imported successfully")
    except ImportError as e:
        print(f"❌ Requests import failed: {e}")
        return False
    
    return True

def test_local_modules():
    """Test local module imports"""
    print("\n🔧 Testing local modules...")
    
    try:
        from app.database_handler import DatabaseHandler, get_db_handler
        print("✅ Database handler imported successfully")
    except ImportError as e:
        print(f"❌ Database handler import failed: {e}")
        return False
    
    try:
        from app.snap_shot import get_snapshot
        print("✅ Snapshot module imported successfully")
    except ImportError as e:
        print(f"❌ Snapshot module import failed: {e}")
        return False
    
    try:
        from app.data_crawler import DataCrawler
        print("✅ Data crawler imported successfully")
    except ImportError as e:
        print(f"❌ Data crawler import failed: {e}")
        return False
    
    return True

def test_environment():
    """Test environment configuration"""
    print("\n⚙️  Testing environment...")
    
    from dotenv import load_dotenv
    load_dotenv()
    
    env_vars = ['CORD_START', 'CORD_END', 'DATABASE_URL', 'INTERVAL']
    
    for var in env_vars:
        value = os.getenv(var)
        if value and value != f"your_{var.lower()}_value":
            print(f"✅ {var} is configured")
        else:
            print(f"⚠️  {var} needs configuration in .env file")
    
    return True

async def test_database_handler():
    """Test database handler functionality"""
    print("\n💾 Testing database handler...")
    
    try:
        from app.database_handler import DatabaseHandler
        
        # Create handler instance
        handler = DatabaseHandler()
        print("✅ Database handler created")
        
        # Test environment loading
        if handler.database_url:
            print("✅ Database URL loaded from environment")
        else:
            print("⚠️  Database URL not configured - will use RAM cache")
        
        # Test image preprocessing
        import numpy as np
        test_image = np.random.randint(0, 255, (100, 100, 4), dtype=np.uint8)
        compressed_data = handler.preprocess_image(test_image)
        
        if compressed_data and len(compressed_data) > 0:
            print(f"✅ Image preprocessing works (compressed to {len(compressed_data)} bytes)")
        else:
            print("❌ Image preprocessing failed")
            return False
        
        await handler.close()
        return True
        
    except Exception as e:
        print(f"❌ Database handler test failed: {e}")
        return False

def test_directories():
    """Test required directories"""
    print("\n📁 Testing directories...")
    
    required_dirs = ['app', 'backups']
    
    for directory in required_dirs:
        if os.path.exists(directory):
            print(f"✅ Directory exists: {directory}")
        else:
            try:
                os.makedirs(directory, exist_ok=True)
                print(f"✅ Created directory: {directory}")
            except Exception as e:
                print(f"❌ Failed to create directory {directory}: {e}")
                return False
    
    return True

def test_files():
    """Test required files"""
    print("\n📄 Testing files...")
    
    required_files = [
        'requirements.txt',
        '.env',
        'server.py',
        'app/database_handler.py',
        'app/snap_shot.py',
        'app/data_crawler.py'
    ]
    
    all_exist = True
    
    for file_path in required_files:
        if os.path.exists(file_path):
            print(f"✅ File exists: {file_path}")
        else:
            print(f"❌ Missing file: {file_path}")
            all_exist = False
    
    return all_exist

async def main():
    """Run all tests"""
    print("🚀 Timelapse Workplace Installation Test")
    print("=" * 50)
    print(f"Test started at: {datetime.now()}")
    print(f"Python version: {sys.version}")
    print(f"Working directory: {os.getcwd()}")
    print()
    
    tests_passed = 0
    total_tests = 6
    
    # Run tests
    if test_files():
        tests_passed += 1
        
    if test_directories():
        tests_passed += 1
        
    if test_imports():
        tests_passed += 1
        
    if test_local_modules():
        tests_passed += 1
        
    if test_environment():
        tests_passed += 1
        
    if await test_database_handler():
        tests_passed += 1
    
    # Results
    print("\n" + "=" * 50)
    print(f"📊 Test Results: {tests_passed}/{total_tests} tests passed")
    
    if tests_passed == total_tests:
        print("🎉 All tests passed! Installation is successful.")
        print("\n📋 Next steps:")
        print("1. Configure your .env file with actual database URL")
        print("2. Update capture coordinates if needed")
        print("3. Start the server: python server.py")
        print("4. Test the API: http://localhost:8000")
        return True
    else:
        print("❌ Some tests failed. Please check the errors above.")
        return False

if __name__ == "__main__":
    try:
        success = asyncio.run(main())
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n❌ Test interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Test failed with error: {e}")
        sys.exit(1)