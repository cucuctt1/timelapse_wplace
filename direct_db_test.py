#!/usr/bin/env python3
"""
Direct database handler test
"""
import asyncio
import sys
import os
sys.path.append(os.path.join(os.path.dirname(__file__), 'app'))

from database_handler import DatabaseHandler

async def test_video_build():
    print("🔧 Direct Database Handler Test")
    print("-" * 40)
    
    try:
        # Create handler
        handler = DatabaseHandler()
        await handler.initialize()
        
        print(f"Database alive: {handler.is_db_alive}")
        print(f"RAM cache length: {len(handler.ram_cache)}")
        print(f"Cached video data: {'Yes' if handler.cached_video_data else 'No'}")
        
        if len(handler.ram_cache) > 0:
            print(f"First cache entry timestamp: {handler.ram_cache[0][0]}")
            print(f"First cache entry data size: {len(handler.ram_cache[0][1])} bytes")
        
        # Test force rebuild
        print("\nTesting force_rebuild_video()...")
        result = await handler.force_rebuild_video()
        print(f"Result: {result}")
        
        if result:
            print("✅ Video rebuild successful!")
            
            # Check if video data is available
            video_data = await handler.get_video_cache()
            if video_data:
                print(f"✅ Video data available: {len(video_data)} bytes")
            else:
                print("❌ No video data after rebuild")
        else:
            print("❌ Video rebuild failed in direct test")
            
        await handler.close()
        
    except Exception as e:
        print(f"❌ Error in direct test: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(test_video_build())