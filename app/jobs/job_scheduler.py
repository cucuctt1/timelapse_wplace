"""
Job scheduler - coordinates all automated jobs.
"""

import logging
import threading
import time
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime

from .capture_job import CaptureJob
from .cache_job import CacheVideoJob
from .build_job import BuildVideoJob

logger = logging.getLogger(__name__)


class JobScheduler:
    """
    Coordinates all automated jobs.
    
    Features:
    - Runs capture job at intervals
    - Checks cache job after each capture
    - Schedules build jobs
    - Thread-safe execution
    """
    
    def __init__(
        self,
        capture_job: CaptureJob,
        cache_job: CacheVideoJob,
        build_job: BuildVideoJob,
        build_interval_hours: int = 24
    ):
        """
        Initialize job scheduler.
        
        Args:
            capture_job: CaptureJob instance
            cache_job: CacheVideoJob instance
            build_job: BuildVideoJob instance
            build_interval_hours: Build complete video every N hours
        """
        self.capture_job = capture_job
        self.cache_job = cache_job
        self.build_job = build_job
        self.build_interval_hours = build_interval_hours
        
        self.running = False
        self.thread = None
        self.last_build_time = None
        self.cycle_count = 0
        
        logger.info(f"JobScheduler initialized: build_interval={build_interval_hours}h")
    
    def should_build_complete_video(self) -> bool:
        """
        Check if we should build a complete video.
        
        Returns:
            True if build is needed
        """
        if self.last_build_time is None:
            return True
        
        elapsed_hours = (datetime.now() - self.last_build_time).total_seconds() / 3600
        return elapsed_hours >= self.build_interval_hours
    
    def run_cycle(self):
        """
        Run one complete job cycle.
        
        Cycle:
        1. Capture frame
        2. Check if cache video should be built
        3. Check if complete video should be built
        """
        try:
            logger.debug(f"Starting job cycle {self.cycle_count + 1}")
            
            # Step 1: Capture frame
            logger.debug("Running capture job...")
            capture_success = self.capture_job.run_once()
            
            if capture_success:
                logger.info("✓ Frame captured")
                
                # Step 2: Check cache video
                logger.debug("Checking cache job...")
                cache_built = self.cache_job.run_check()
                
                if cache_built:
                    logger.info("✓ Cache video built")
                
                # Step 3: Check complete video build
                if self.should_build_complete_video():
                    logger.info("Complete video build triggered...")
                    video_id = self.build_job.build_complete_video()
                    
                    if video_id:
                        logger.info(f"✓ Complete video built: ID={video_id}")
                        self.last_build_time = datetime.now()
                    else:
                        logger.warning("✗ Complete video build failed")
            else:
                logger.warning("✗ Frame capture failed")
            
            self.cycle_count += 1
            
        except Exception as e:
            logger.error(f"Job cycle error: {e}")
            import traceback
            traceback.print_exc()
    
    def run_continuous(self):
        """
        Run continuous job scheduling.
        
        Runs in a loop, using capture interval as the cycle time.
        """
        self.running = True
        interval = self.capture_job.interval_seconds
        
        logger.info(f"Starting continuous job scheduler (interval={interval}s)")
        
        try:
            while self.running:
                start_time = time.time()
                
                # Run job cycle
                self.run_cycle()
                
                # Calculate sleep time
                elapsed = time.time() - start_time
                sleep_time = max(0, interval - elapsed)
                
                # Sleep until next cycle
                if self.running and sleep_time > 0:
                    logger.debug(f"Sleeping for {sleep_time:.1f}s until next cycle")
                    time.sleep(sleep_time)
                    
        except KeyboardInterrupt:
            logger.info("Job scheduler interrupted by user")
        except Exception as e:
            logger.error(f"Job scheduler error: {e}")
        finally:
            self.running = False
            logger.info(f"Job scheduler stopped. Total cycles: {self.cycle_count}")
    
    def start_background(self):
        """
        Start scheduler in background thread.
        """
        if self.running:
            logger.warning("Scheduler already running")
            return
        
        self.thread = threading.Thread(target=self.run_continuous, daemon=True)
        self.thread.start()
        
        logger.info("Job scheduler started in background thread")
    
    def stop(self):
        """
        Stop the scheduler.
        """
        logger.info("Stopping job scheduler...")
        self.running = False
        self.capture_job.stop()
        
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=5)
        
        logger.info("Job scheduler stopped")
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get scheduler statistics.
        
        Returns:
            Dictionary with stats from all jobs
        """
        return {
            'running': self.running,
            'cycle_count': self.cycle_count,
            'last_build_time': self.last_build_time,
            'build_interval_hours': self.build_interval_hours,
            'capture': self.capture_job.get_stats(),
            'cache': self.cache_job.get_stats(),
            'build': self.build_job.get_stats()
        }
    
    def print_stats(self):
        """
        Print formatted statistics.
        """
        stats = self.get_stats()
        
        print("="*60)
        print("JOB SCHEDULER STATISTICS")
        print("="*60)
        print(f"Status: {'Running' if stats['running'] else 'Stopped'}")
        print(f"Cycles completed: {stats['cycle_count']}")
        print(f"Last build: {stats['last_build_time']}")
        print(f"Build interval: {stats['build_interval_hours']}h")
        
        print("\nCAPTURE JOB:")
        cap = stats['capture']
        print(f"  Captures: {cap['capture_count']}")
        print(f"  Last capture: {cap['last_capture_time']}")
        print(f"  Interval: {cap['interval_seconds']}s")
        print(f"  Quality: {cap['target_quality']}")
        if cap.get('snapshot_enabled'):
            coords = cap.get('snapshot_coordinates') or {}
            print(f"  Snapshot: enabled")
            if coords:
                print(f"    Coordinates: {coords.get('cord1')} -> {coords.get('cord2')}")
        else:
            print(f"  Snapshot: disabled (test pattern)")
        
        print("\nCACHE JOB:")
        cache = stats['cache']
        print(f"  Cache builds: {cache['cache_builds']}")
        print(f"  Frames until next: {cache['frames_until_next_cache']}")
        print(f"  Frames per cache: {cache['frames_per_cache']}")
        print(f"  Configured resolution: {cache['configured_resolution']}")
        print(f"  Output resolution: {cache['video_resolution']}")
        
        print("\nBUILD JOB:")
        build = stats['build']
        print(f"  Complete builds: {build['builds_count']}")
        print(f"  Configured resolution: {build['configured_resolution']}")
        print(f"  Output resolution: {build['video_resolution']}")
        print(f"  FPS: {build['video_fps']}")
        print("="*60)


def create_scheduler_from_config(config: Dict[str, Any]) -> JobScheduler:
    """
    Create job scheduler from configuration dict.
    
    Args:
        config: Configuration dictionary
    
    Returns:
        JobScheduler instance
    
    Example config:
        {
            'capture_interval': 300,
            'target_quality': 85,
            'frames_per_cache': 100,
            'video_fps': 30,
            'video_width': None,
            'video_height': None,
            'capture_coordinates': (
                (1983, 1387, 492, 260),
                (1984, 1387, 391, 863)
            ),
            'capture_use_chunked': True,
            'capture_max_tiles_per_chunk': 10,
            'build_interval_hours': 24
        }
    """
    from app.database import DatabaseHandler
    from app.video import VideoBuilder, VideoCacheManager, BuiltVideoManager
    from app.utils.image_compress import compress_image, compress_image_to_target_size
    
    # Create mock compressor for now
    class MockCompressor:
        def compress_image(self, image, quality=85, format='JPEG'):
            import io
            img_bytes = io.BytesIO()
            image.save(img_bytes, format=format, quality=quality)
            compressed = img_bytes.getvalue()
            ratio = 1.0
            return compressed, ratio
        
        def compress_image_to_target_size(self, image, target_size_kb=100, format='JPEG'):
            import io
            img_bytes = io.BytesIO()
            image.save(img_bytes, format=format, quality=85)
            compressed = img_bytes.getvalue()
            return compressed, 85, 1.0
    
    # Initialize components
    db = DatabaseHandler()
    builder = VideoBuilder(fps=config.get('video_fps', 30))
    cache_mgr = VideoCacheManager()
    built_mgr = BuiltVideoManager()
    compressor = MockCompressor()
    
    # Create jobs
    raw_coords = config.get('capture_coordinates')
    snapshot_cord1: Optional[Tuple[int, int, int, int]] = None
    snapshot_cord2: Optional[Tuple[int, int, int, int]] = None

    if (
        isinstance(raw_coords, (list, tuple))
        and len(raw_coords) == 2
        and raw_coords[0] is not None
        and raw_coords[1] is not None
    ):
        try:
            cand1 = tuple(int(v) for v in raw_coords[0])
            cand2 = tuple(int(v) for v in raw_coords[1])
            if len(cand1) == 4 and len(cand2) == 4:
                snapshot_cord1 = cand1  # type: ignore[assignment]
                snapshot_cord2 = cand2  # type: ignore[assignment]
        except (TypeError, ValueError):
            logger.warning("Invalid capture_coordinates provided in config; falling back to test pattern frames")

    capture_job = CaptureJob(
        db_handler=db,
        image_compressor=compressor,
        interval_seconds=config.get('capture_interval', 300),
        target_quality=config.get('target_quality', 85),
        snapshot_cord1=snapshot_cord1,
        snapshot_cord2=snapshot_cord2,
        snapshot_use_chunked=config.get('capture_use_chunked', True),
        snapshot_max_tiles_per_chunk=config.get('capture_max_tiles_per_chunk', 10)
    )
    
    cache_job = CacheVideoJob(
        db_handler=db,
        video_builder=builder,
        cache_manager=cache_mgr,
        frames_per_cache=config.get('frames_per_cache', 100),
        video_fps=config.get('video_fps', 30),
        video_width=config.get('video_width'),
        video_height=config.get('video_height')
    )
    
    build_job = BuildVideoJob(
        db_handler=db,
        video_builder=builder,
        cache_manager=cache_mgr,
        built_manager=built_mgr,
        video_fps=config.get('video_fps', 30),
        video_width=config.get('video_width'),
        video_height=config.get('video_height')
    )
    
    # Create scheduler
    scheduler = JobScheduler(
        capture_job=capture_job,
        cache_job=cache_job,
        build_job=build_job,
        build_interval_hours=config.get('build_interval_hours', 24)
    )
    
    return scheduler


if __name__ == "__main__":
    # Test job scheduler
    print("="*60)
    print("JOB SCHEDULER TEST")
    print("="*60)
    
    try:
        # Create scheduler from config
        config = {
            'capture_interval': 10,  # 10 seconds for testing
            'target_quality': 85,
            'frames_per_cache': 5,  # Low for testing
            'video_fps': 30,
            'video_width': 1920,
            'video_height': 1080,
            'build_interval_hours': 1  # 1 hour for testing
        }
        
        scheduler = create_scheduler_from_config(config)
        
        print("✓ JobScheduler created")
        
        # Print initial stats
        scheduler.print_stats()
        
        # Run one cycle
        print("\nRunning one job cycle...")
        scheduler.run_cycle()
        
        # Print updated stats
        scheduler.print_stats()
        
        print("\n✓ Test completed!")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
