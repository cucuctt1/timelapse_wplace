"""
Build video job - builds complete video from all frames and updates cache.
"""

import logging
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)


class BuildVideoJob:
    """
    Automated job to build complete video from all database frames.
    
    Features:
    - Builds video from all frames in database
    - Compresses video to maintain quality and small size
    - Saves as permanent built video
    - Updates cache video with the built video
    """
    
    def __init__(
        self,
        db_handler,
        video_builder,
        cache_manager,
        built_manager,
        video_name_template: str = "Timelapse {date}",
        video_fps: int = 30,
    video_width: Optional[int] = None,
    video_height: Optional[int] = None,
        video_codec: str = 'mp4v',
        compression_crf: int = 23,  # Constant Rate Factor (lower = better quality)
        auto_cleanup: bool = True,
        cleanup_days: int = 30
    ):
        """
        Initialize build video job.
        
        Args:
            db_handler: DatabaseHandler instance
            video_builder: VideoBuilder instance
            cache_manager: VideoCacheManager instance
            built_manager: BuiltVideoManager instance
            video_name_template: Template for video name (can use {date}, {start}, {end})
            video_fps: Video FPS
            video_width: Video width (None = match source)
            video_height: Video height (None = match source)
            video_codec: Video codec
            compression_crf: CRF value for compression (18-28, lower = better)
            auto_cleanup: Whether to cleanup old images after building
            cleanup_days: Keep images for N days after building
        """
        self.db = db_handler
        self.builder = video_builder
        self.cache_mgr = cache_manager
        self.built_mgr = built_manager
        self.video_name_template = video_name_template
        self.video_fps = video_fps
        self.video_width = self._clean_dimension(video_width)
        self.video_height = self._clean_dimension(video_height)
        self.video_codec = video_codec
        self.compression_crf = compression_crf
        self.auto_cleanup = auto_cleanup
        self.cleanup_days = cleanup_days
        self.builds_count = 0
        self._last_output_resolution: Optional[Tuple[int, int]] = None
        
        resolution_desc = (
            f"{self.video_width}x{self.video_height}"
            if self.video_width and self.video_height
            else "auto (source resolution)"
        )
        logger.info(
            f"BuildVideoJob initialized: fps={video_fps}, "
            f"resolution={resolution_desc}, crf={compression_crf}"
        )

    @staticmethod
    def _clean_dimension(value: Optional[int]) -> Optional[int]:
        return value if isinstance(value, int) and value > 0 else None
    
    def build_complete_video(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        name: Optional[str] = None,
        tags: Optional[List[str]] = None
    ) -> Optional[int]:
        """
        Build complete video from all frames in database.
        
        Args:
            start_time: Optional start time filter
            end_time: Optional end time filter
            name: Optional custom name (overrides template)
            tags: Optional tags for the video
        
        Returns:
            Built video ID if successful, None otherwise
        """
        try:
            # Get all images
            if start_time and end_time:
                images = self.db.get_images_by_time_range(start_time, end_time)
                actual_start = start_time
                actual_end = end_time
            else:
                images = self.db.get_all_images(compressed=True)
                if not images:
                    logger.warning("No images in database")
                    return None
                actual_start = images[0]['timestamp']
                actual_end = images[-1]['timestamp']
            
            if not images:
                logger.warning("No images found for specified time range")
                return None
            
            logger.info(f"Building video from {len(images)} images...")
            logger.info(f"Time range: {actual_start} to {actual_end}")
            
            # Prepare image data
            image_data = []
            for img in images:
                data = img.get('compressed_data') or img.get('data') or img.get('image_data')
                timestamp = img.get('timestamp') or img.get('captured_at')
                if data and timestamp:
                    image_data.append({
                        'data': data,
                        'timestamp': timestamp
                    })
            
            # Validate images
            validation = self.builder.validate_images(image_data)
            logger.info(
                f"Image validation: {validation['valid_images']}/{validation['total_images']} valid"
            )
            
            if validation['valid_images'] == 0:
                logger.error("No valid images to build video")
                return None
            
            # Build video
            logger.info("Building video (this may take a while)...")
            video_bytes, metadata = self.builder.build_from_images(
                images=image_data,
                width=self.video_width,
                height=self.video_height
            )

            output_width = metadata.get('width') or self.video_width
            output_height = metadata.get('height') or self.video_height

            if not output_width or not output_height:
                raise ValueError("Video builder did not return output dimensions")

            self._last_output_resolution = (output_width, output_height)
            
            original_size = len(video_bytes)
            logger.info(f"Video built: {original_size / 1024 / 1024:.2f} MB")
            
            # Compress video
            logger.info("Compressing video...")
            compressed_video = self._compress_video(video_bytes)
            compressed_size = len(compressed_video)
            compression_ratio = original_size / compressed_size if compressed_size > 0 else 1.0
            
            logger.info(
                f"Video compressed: {compressed_size / 1024 / 1024:.2f} MB "
                f"(ratio: {compression_ratio:.2f}x)"
            )
            
            # Generate video name
            if not name:
                name = self._generate_name(actual_start, actual_end)
            
            # Prepare tags
            if not tags:
                tags = self._generate_tags(actual_start, actual_end)
            
            # Save as built video
            video_id = self.built_mgr.save_built_video(
                name=name,
                video_data=compressed_video,
                start_time=actual_start,
                end_time=actual_end,
                duration_seconds=metadata['duration_seconds'],
                width=output_width,
                height=output_height,
                fps=self.video_fps,
                codec=self.video_codec,
                frame_count=metadata['frame_count'],
                image_count=len(images),
                description=f"Timelapse video built from {len(images)} frames",
                metadata={
                    'original_size': original_size,
                    'compressed_size': compressed_size,
                    'compression_ratio': compression_ratio,
                    'crf': self.compression_crf,
                    'source': 'build_job'
                },
                tags=tags
            )
            
            logger.info(f"Built video saved: ID={video_id}, name='{name}'")
            
            # Update cache with built video
            self._update_cache(
                actual_start,
                actual_end,
                compressed_video,
                metadata,
                output_width,
                output_height
            )
            
            # Cleanup old images if enabled
            if self.auto_cleanup:
                self._cleanup_old_images()
            
            self.builds_count += 1
            
            return video_id
            
        except Exception as e:
            logger.error(f"Failed to build complete video: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _compress_video(self, video_bytes: bytes) -> bytes:
        """
        Compress video to reduce size while maintaining quality.
        
        Uses CRF (Constant Rate Factor) for quality-based compression.
        Lower CRF = better quality but larger file.
        
        Args:
            video_bytes: Original video bytes
        
        Returns:
            Compressed video bytes
        """
        # For now, return as-is
        # In production, implement ffmpeg compression:
        # ffmpeg -i input.mp4 -c:v libx264 -crf {crf} -preset medium output.mp4
        
        # TODO: Implement actual compression with ffmpeg
        # Example implementation:
        # import subprocess
        # import tempfile
        # 
        # with tempfile.NamedTemporaryFile(suffix='.mp4', delete=False) as input_file:
        #     input_file.write(video_bytes)
        #     input_path = input_file.name
        # 
        # output_path = input_path.replace('.mp4', '_compressed.mp4')
        # 
        # cmd = [
        #     'ffmpeg', '-i', input_path,
        #     '-c:v', 'libx264',
        #     '-crf', str(self.compression_crf),
        #     '-preset', 'medium',
        #     output_path
        # ]
        # 
        # subprocess.run(cmd, check=True)
        # 
        # with open(output_path, 'rb') as f:
        #     compressed = f.read()
        # 
        # os.remove(input_path)
        # os.remove(output_path)
        # 
        # return compressed
        
        return video_bytes
    
    def _update_cache(
        self,
        start_time: datetime,
        end_time: datetime,
        video_data: bytes,
        metadata: Dict[str, Any],
        output_width: int,
        output_height: int
    ):
        """
        Update cache video with the built video.
        
        Args:
            start_time: Video start time
            end_time: Video end time
            video_data: Video bytes
            metadata: Video metadata
        """
        try:
            # Check if cache exists
            cached = self.cache_mgr.get_cached_video(start_time, end_time)
            
            if cached:
                logger.info("Updating existing cache video with built video")
                # Invalidate old cache
                self.cache_mgr.invalidate_cache(start_time, end_time)
            else:
                logger.info("Creating new cache video from built video")
            
            # Cache the built video
            cache_id = self.cache_mgr.cache_video(
                start_time=start_time,
                end_time=end_time,
                video_data=video_data,
                duration_seconds=metadata['duration_seconds'],
                fps=self.video_fps,
                width=output_width,
                height=output_height,
                codec=self.video_codec,
                frame_count=metadata['frame_count'],
                metadata={
                    'source': 'built_video',
                    'updated_from_build': True
                }
            )
            
            logger.info(f"Cache updated: cache_id={cache_id}")
            
        except Exception as e:
            logger.warning(f"Failed to update cache: {e}")
    
    def _cleanup_old_images(self):
        """Cleanup old images from database."""
        try:
            deleted = self.db.delete_old_images(self.cleanup_days)
            if deleted > 0:
                logger.info(f"Cleaned up {deleted} old images (older than {self.cleanup_days} days)")
        except Exception as e:
            logger.warning(f"Failed to cleanup old images: {e}")
    
    def _generate_name(self, start_time: datetime, end_time: datetime) -> str:
        """Generate video name from template."""
        return self.video_name_template.format(
            date=start_time.strftime("%Y-%m-%d"),
            start=start_time.strftime("%Y-%m-%d %H:%M"),
            end=end_time.strftime("%Y-%m-%d %H:%M")
        )
    
    def _generate_tags(self, start_time: datetime, end_time: datetime) -> List[str]:
        """Generate tags for the video."""
        tags = [
            'timelapse',
            start_time.strftime("%Y"),
            start_time.strftime("%B").lower(),
            start_time.strftime("%Y-%m")
        ]
        
        # Add duration tag
        duration_hours = (end_time - start_time).total_seconds() / 3600
        if duration_hours < 24:
            tags.append('hourly')
        elif duration_hours < 168:  # 1 week
            tags.append('daily')
        elif duration_hours < 720:  # 30 days
            tags.append('weekly')
        else:
            tags.append('monthly')
        
        return tags
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get build job statistics.
        
        Returns:
            Dictionary with stats
        """
        return {
            'builds_count': self.builds_count,
            'video_fps': self.video_fps,
            'video_resolution': self._format_resolution(),
            'configured_resolution': self._format_configured_resolution(),
            'compression_crf': self.compression_crf,
            'auto_cleanup': self.auto_cleanup,
            'cleanup_days': self.cleanup_days
        }

    def _format_configured_resolution(self) -> str:
        if self.video_width and self.video_height:
            return f"{self.video_width}x{self.video_height}"
        return "auto"

    def _format_resolution(self) -> str:
        if self.video_width and self.video_height:
            return f"{self.video_width}x{self.video_height}"
        if self._last_output_resolution:
            width, height = self._last_output_resolution
            return f"{width}x{height} (auto)"
        return "auto"


if __name__ == "__main__":
    # Test build video job
    from app.database import DatabaseHandler
    from app.video import VideoBuilder, VideoCacheManager, BuiltVideoManager
    
    print("="*60)
    print("BUILD VIDEO JOB TEST")
    print("="*60)
    
    try:
        db = DatabaseHandler()
        builder = VideoBuilder(fps=30)
        cache_mgr = VideoCacheManager()
        built_mgr = BuiltVideoManager()
        
        job = BuildVideoJob(
            db_handler=db,
            video_builder=builder,
            cache_manager=cache_mgr,
            built_manager=built_mgr,
            video_fps=30,
            compression_crf=23
        )
        
        print(f"✓ BuildVideoJob created")
        
        # Get stats
        stats = job.get_stats()
        print(f"\nStats:")
        print(f"  Builds: {stats['builds_count']}")
        print(f"  FPS: {stats['video_fps']}")
        print(f"  Resolution: {stats['video_resolution']}")
        print(f"  CRF: {stats['compression_crf']}")
        
        # Check if we have images
        image_count = db.get_image_count()
        print(f"\nImages in database: {image_count}")
        
        if image_count > 0:
            print("\nBuilding video from all frames...")
            video_id = job.build_complete_video(name="Test Build")
            
            if video_id:
                print(f"✓ Video built successfully! ID={video_id}")
            else:
                print("✗ Video build failed")
        else:
            print("⚠ No images to build video from")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
