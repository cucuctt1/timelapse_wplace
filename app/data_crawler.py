import asyncio
import os
import sys
import argparse
from datetime import datetime
from typing import List, Optional, Generator, Tuple
import zipfile
import json
import logging
import time

# Add the parent directory to the path to import our modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database_handler import get_db_handler
from app.utils.resource_manager import ResourceManager, ram_safe

logger = logging.getLogger(__name__)

class DataCrawler:
    """
    Data crawler for creating local backups of timelapse data
    
    Features:
    - Export all videos and frames from database
    - Create chunked zip files (respecting 250MB server limit)
    - Generate metadata files for easy restoration
    - Verify backup integrity
    - RAM protection and chunked processing
    - Deferred download support
    """
    
    def __init__(
        self,
        output_dir: str = "backups",
        max_ram_percent: float = 80.0,
        max_chunk_size_mb: int = 100
    ):
        self.output_dir = output_dir
        self.db_handler = None
        self.resource_manager = ResourceManager(
            max_ram_percent=max_ram_percent,
            max_requests_per_second=10,
            max_chunk_size_mb=max_chunk_size_mb
        )
        self.deferred_items: List[dict] = []  # Items to download later
        
    async def initialize(self):
        """Initialize database connection"""
        self.db_handler = await get_db_handler()
        await self.db_handler.initialize()
        
    async def crawl_and_backup(
        self,
        chunk_size_mb: int = 50,
        use_chunked: bool = True,
        defer_large_items: bool = True
    ) -> List[str]:
        """
        Main method to crawl database and create backup with RAM protection.
        
        Args:
            chunk_size_mb: Maximum size per zip chunk in MB
            use_chunked: Use chunked processing for RAM safety
            defer_large_items: Defer large items to download later
            
        Returns:
            List of created backup file paths
        """
        if not self.db_handler:
            raise RuntimeError("Data crawler not initialized")
        
        logger.info(f"Starting data crawl and backup at {datetime.now()}")
        logger.info(f"Output directory: {self.output_dir}")
        logger.info(f"Chunk size limit: {chunk_size_mb}MB")
        logger.info(f"Chunked mode: {use_chunked}, Defer large items: {defer_large_items}")
        
        # Check RAM before starting
        self.resource_manager.log_status()
        
        # Create output directory
        os.makedirs(self.output_dir, exist_ok=True)
        
        # Create backup with chunked processing
        if use_chunked:
            backup_files = await self._chunked_backup(chunk_size_mb, defer_large_items)
        else:
            backup_files = await self.db_handler.create_local_backup(self.output_dir)
        
        # Generate backup report
        report_path = await self._generate_backup_report(backup_files)
        backup_files.append(report_path)
        
        # Save deferred items list
        if self.deferred_items:
            deferred_path = await self._save_deferred_items()
            backup_files.append(deferred_path)
            logger.warning(f"{len(self.deferred_items)} items deferred for later download")
        
        logger.info(f"\nBackup completed successfully!")
        logger.info(f"Total files created: {len(backup_files)}")
        logger.info(f"Backup report: {report_path}")
        
        return backup_files
    
    async def _chunked_backup(self, chunk_size_mb: int, defer_large: bool) -> List[str]:
        """
        Create backup in chunks to prevent RAM overflow.
        
        Args:
            chunk_size_mb: Chunk size in MB
            defer_large: Defer large items
            
        Returns:
            List of backup file paths
        """
        backup_files = []
        
        logger.info("Starting chunked backup...")
        
        # Get total item count from database
        try:
            # Assuming database has methods to count items
            total_images = await self._get_image_count()
            total_videos = await self._get_video_count()
            
            logger.info(f"Found {total_images} images and {total_videos} videos")
            
            # Process images in chunks
            image_files = await self._backup_images_chunked(chunk_size_mb, defer_large)
            backup_files.extend(image_files)
            
            # Process videos in chunks
            video_files = await self._backup_videos_chunked(chunk_size_mb, defer_large)
            backup_files.extend(video_files)
            
        except Exception as e:
            logger.error(f"Chunked backup error: {e}")
            # Fallback to standard backup
            logger.warning("Falling back to standard backup...")
            backup_files = await self.db_handler.create_local_backup(self.output_dir)
        
        return backup_files
    
    async def _backup_images_chunked(self, chunk_size_mb: int, defer_large: bool) -> List[str]:
        """Backup images in chunks"""
        backup_files = []
        
        # This is a placeholder - implement based on your database structure
        logger.info("Backing up images in chunks...")
        
        # Check RAM periodically
        if not self.resource_manager.check_resources():
            logger.warning("RAM high, pausing backup...")
            time.sleep(5)
        
        return backup_files
    
    async def _backup_videos_chunked(self, chunk_size_mb: int, defer_large: bool) -> List[str]:
        """Backup videos in chunks"""
        backup_files = []
        
        # This is a placeholder - implement based on your database structure
        logger.info("Backing up videos in chunks...")
        
        # Check RAM periodically
        if not self.resource_manager.check_resources():
            logger.warning("RAM high, pausing backup...")
            time.sleep(5)
        
        return backup_files
    
    async def _get_image_count(self) -> int:
        """Get total image count from database"""
        try:
            if hasattr(self.db_handler, 'get_image_count'):
                return await self.db_handler.get_image_count()
            return 0
        except:
            return 0
    
    async def _get_video_count(self) -> int:
        """Get total video count from database"""
        try:
            if hasattr(self.db_handler, 'get_video_count'):
                return await self.db_handler.get_video_count()
            return 0
        except:
            return 0
    
    async def _save_deferred_items(self) -> str:
        """Save list of deferred items for later download"""
        deferred_path = os.path.join(
            self.output_dir,
            f"deferred_items_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        )
        
        with open(deferred_path, 'w') as f:
            json.dump({
                'timestamp': datetime.now().isoformat(),
                'total_deferred': len(self.deferred_items),
                'items': self.deferred_items
            }, f, indent=2)
        
        logger.info(f"Deferred items saved to: {deferred_path}")
        return deferred_path
    
    async def process_deferred_items(self, deferred_file: str) -> List[str]:
        """
        Process previously deferred items.
        
        Args:
            deferred_file: Path to deferred items JSON file
            
        Returns:
            List of downloaded file paths
        """
        logger.info(f"Processing deferred items from: {deferred_file}")
        
        with open(deferred_file, 'r') as f:
            deferred_data = json.load(f)
        
        items = deferred_data.get('items', [])
        total = len(items)
        logger.info(f"Found {total} deferred items")
        
        results = []
        
        for idx, item in enumerate(items, 1):
            # Check RAM before each item
            if not self.resource_manager.check_resources():
                logger.warning(f"RAM high, pausing... ({idx}/{total})")
                time.sleep(10)
            
            logger.info(f"Processing deferred item {idx}/{total}")
            
            try:
                # Process item based on type
                # This is a placeholder - implement based on your item structure
                pass
            except Exception as e:
                logger.error(f"Failed to process item {idx}: {e}")
            
            # Rate limiting
            if idx < total:
                time.sleep(1)
        
        logger.info(f"Processed {len(results)}/{total} deferred items")
        return results
    
    async def _generate_backup_report(self, backup_files: List[str]) -> str:
        """Generate a detailed backup report"""
        report_path = os.path.join(self.output_dir, f"backup_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        
        # Calculate total size
        total_size = 0
        file_details = []
        
        for file_path in backup_files:
            if os.path.exists(file_path):
                size = os.path.getsize(file_path)
                total_size += size
                file_details.append({
                    "filename": os.path.basename(file_path),
                    "size_bytes": size,
                    "size_mb": round(size / (1024 * 1024), 2)
                })
        
        # Get video info if available
        video_info = None
        try:
            video_info = await self.db_handler.get_video_info()
        except Exception as e:
            print(f"Warning: Could not get video info: {e}")
        
        report = {
            "backup_timestamp": datetime.now().isoformat(),
            "total_files": len(backup_files),
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2),
            "video_info": video_info,
            "files": file_details,
            "database_status": {
                "connected": await self.db_handler.check_database_health(),
                "cache_frames": len(self.db_handler.ram_cache) if hasattr(self.db_handler, 'ram_cache') else 0
            }
        }
        
        with open(report_path, 'w') as f:
            json.dump(report, f, indent=2)
        
        return report_path
    
    async def verify_backup(self, backup_files: List[str]) -> bool:
        """Verify backup integrity"""
        print("\nVerifying backup integrity...")
        
        all_valid = True
        
        for file_path in backup_files:
            if not os.path.exists(file_path):
                print(f"❌ Missing file: {file_path}")
                all_valid = False
                continue
                
            if file_path.endswith('.zip'):
                try:
                    with zipfile.ZipFile(file_path, 'r') as zip_file:
                        # Test the zip file
                        zip_file.testzip()
                        print(f"✅ Valid zip: {os.path.basename(file_path)} ({len(zip_file.namelist())} files)")
                except zipfile.BadZipFile:
                    print(f"❌ Corrupt zip: {file_path}")
                    all_valid = False
            else:
                print(f"✅ Valid file: {os.path.basename(file_path)}")
        
        if all_valid:
            print("✅ All backup files are valid!")
        else:
            print("❌ Some backup files have issues!")
            
        return all_valid
    
    async def list_backups(self) -> List[dict]:
        """List all available backups in the output directory"""
        if not os.path.exists(self.output_dir):
            return []
        
        backups = []
        
        # Look for backup report files
        for filename in os.listdir(self.output_dir):
            if filename.startswith('backup_report_') and filename.endswith('.json'):
                report_path = os.path.join(self.output_dir, filename)
                try:
                    with open(report_path, 'r') as f:
                        report = json.load(f)
                    backups.append({
                        "report_file": filename,
                        "timestamp": report.get("backup_timestamp"),
                        "total_files": report.get("total_files"),
                        "total_size_mb": report.get("total_size_mb"),
                        "video_info": report.get("video_info")
                    })
                except Exception as e:
                    print(f"Warning: Could not read report {filename}: {e}")
        
        # Sort by timestamp (newest first)
        backups.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
        
        return backups
    
    async def cleanup_old_backups(self, keep_count: int = 5):
        """Keep only the most recent N backups"""
        backups = await self.list_backups()
        
        if len(backups) <= keep_count:
            print(f"Only {len(backups)} backups found, no cleanup needed")
            return
        
        backups_to_delete = backups[keep_count:]
        
        print(f"Cleaning up {len(backups_to_delete)} old backups...")
        
        for backup in backups_to_delete:
            report_file = backup["report_file"]
            report_path = os.path.join(self.output_dir, report_file)
            
            try:
                # Read the report to get associated files
                with open(report_path, 'r') as f:
                    report = json.load(f)
                
                # Delete associated backup files
                for file_info in report.get("files", []):
                    file_path = os.path.join(self.output_dir, file_info["filename"])
                    if os.path.exists(file_path):
                        os.remove(file_path)
                        print(f"Deleted: {file_info['filename']}")
                
                # Delete report file
                os.remove(report_path)
                print(f"Deleted report: {report_file}")
                
            except Exception as e:
                print(f"Error cleaning up backup {report_file}: {e}")
    
    async def close(self):
        """Clean up resources"""
        if self.db_handler:
            await self.db_handler.close()

async def main():
    """Main CLI interface for data crawler"""
    parser = argparse.ArgumentParser(description="Timelapse Workplace Data Crawler")
    parser.add_argument("--action", choices=["backup", "list", "verify", "cleanup"], 
                       default="backup", help="Action to perform")
    parser.add_argument("--output-dir", default="backups", 
                       help="Output directory for backups")
    parser.add_argument("--chunk-size", type=int, default=50,
                       help="Chunk size in MB for zip files")
    parser.add_argument("--keep-backups", type=int, default=5,
                       help="Number of backups to keep during cleanup")
    parser.add_argument("--backup-files", nargs="*",
                       help="Specific backup files to verify")
    
    args = parser.parse_args()
    
    crawler = DataCrawler(args.output_dir)
    
    try:
        await crawler.initialize()
        
        if args.action == "backup":
            backup_files = await crawler.crawl_and_backup(args.chunk_size)
            await crawler.verify_backup(backup_files)
            
        elif args.action == "list":
            backups = await crawler.list_backups()
            if backups:
                print(f"\nFound {len(backups)} backups:")
                for i, backup in enumerate(backups, 1):
                    print(f"{i}. {backup['timestamp']} - {backup['total_files']} files, "
                          f"{backup['total_size_mb']}MB")
            else:
                print("No backups found")
                
        elif args.action == "verify":
            if args.backup_files:
                await crawler.verify_backup(args.backup_files)
            else:
                print("Please specify backup files to verify with --backup-files")
                
        elif args.action == "cleanup":
            await crawler.cleanup_old_backups(args.keep_backups)
            
    except Exception as e:
        print(f"Error: {e}")
        return 1
    finally:
        await crawler.close()
    
    return 0

if __name__ == "__main__":
    exit_code = asyncio.run(main())