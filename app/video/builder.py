"""
Video builder for creating timelapse videos from images.
"""

import logging
import io
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from PIL import Image
import numpy as np

try:
    import cv2
    CV2_AVAILABLE = True
except ImportError:
    CV2_AVAILABLE = False

logger = logging.getLogger(__name__)


class VideoBuilder:
    """
    Build timelapse videos from image sequences.
    
    Supports multiple output formats and codecs.
    """
    
    def __init__(self, fps: int = 30, codec: str = 'mp4v'):
        """
        Initialize video builder.
        
        Args:
            fps: Frames per second for output video
            codec: Video codec ('mp4v', 'h264', 'xvid')
        """
        self.fps = fps
        self.codec = codec
        
        if not CV2_AVAILABLE:
            logger.warning("OpenCV not available. Video building will be limited.")
    
    def build_from_images(
        self,
        images: List[Dict[str, Any]],
        width: Optional[int] = None,
        height: Optional[int] = None,
        transition: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Tuple[bytes, Dict[str, Any]]:
        """
        Build video from list of image dictionaries.
        
        Args:
            images: List of image dicts with 'data' key containing image bytes
            width: Output video width (None = use first image width)
            height: Output video height (None = use first image height)
            transition: Optional transition effect ('fade', 'slide', None)
            metadata: Optional metadata for the video
        
        Returns:
            Tuple of (video_bytes, video_metadata)
        
        Example:
            >>> builder = VideoBuilder(fps=30)
            >>> video_bytes, meta = builder.build_from_images(images)
        """
        if not CV2_AVAILABLE:
            raise RuntimeError("OpenCV is required for video building. Install with: pip install opencv-python")
        
        if not images:
            raise ValueError("No images provided")
        
        logger.info(f"Building video from {len(images)} images at {self.fps} FPS")

        target_width = width if isinstance(width, int) and width > 0 else None
        target_height = height if isinstance(height, int) and height > 0 else None

        # Determine fallback resolution from first image when needed
        preload_image: Optional[Image.Image] = None
        if target_width is None or target_height is None:
            first_bytes = images[0].get('data')
            if not first_bytes:
                raise ValueError("First image does not contain data")
            preload_image = Image.open(io.BytesIO(first_bytes)).convert('RGB')
            if target_width is None:
                target_width = preload_image.width
            if target_height is None:
                target_height = preload_image.height

        if target_width is None or target_height is None:
            raise ValueError("Unable to determine output video dimensions")
        
        # Prepare video writer
        fourcc = cv2.VideoWriter_fourcc(*self.codec)
        temp_file = io.BytesIO()
        
        # Create temporary file path for video writer
        import tempfile
        import os
        temp_path = os.path.join(tempfile.gettempdir(), f'temp_video_{datetime.now().timestamp()}.mp4')
        
        try:
            writer = cv2.VideoWriter(temp_path, fourcc, self.fps, (target_width, target_height))
            
            if not writer.isOpened():
                raise RuntimeError(f"Failed to open video writer with codec {self.codec}")
            
            frame_count = 0
            
            # Process each image
            for idx, img_dict in enumerate(images):
                try:
                    # Load image from bytes
                    img_bytes = img_dict.get('data')
                    if not img_bytes:
                        logger.warning(f"Skipping image {idx}: no data")
                        continue
                    
                    # Convert to numpy array
                    if idx == 0 and preload_image is not None:
                        img = preload_image
                    else:
                        img = Image.open(io.BytesIO(img_bytes)).convert('RGB')
                    
                    # Resize if needed
                    if img.size != (target_width, target_height):
                        img = img.resize((target_width, target_height), Image.Resampling.LANCZOS)
                    
                    # Convert PIL to OpenCV format (BGR)
                    frame = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
                    
                    # Apply transition if specified
                    if transition and idx > 0:
                        frame = self._apply_transition(frame, transition)
                    
                    # Write frame
                    writer.write(frame)
                    frame_count += 1
                    
                    if (idx + 1) % 100 == 0:
                        logger.info(f"Processed {idx + 1}/{len(images)} frames")
                
                except Exception as e:
                    logger.error(f"Error processing image {idx}: {e}")
                    continue
            
            writer.release()
            
            # Read video file back into bytes
            with open(temp_path, 'rb') as f:
                video_bytes = f.read()
            
            # Build metadata
            duration_seconds = frame_count / self.fps
            video_metadata = {
                'frame_count': frame_count,
                'duration_seconds': duration_seconds,
                'fps': self.fps,
                'codec': self.codec,
                'width': target_width,
                'height': target_height,
                'images_processed': len(images),
                'images_successful': frame_count,
                'built_at': datetime.now().isoformat()
            }
            
            if metadata:
                video_metadata.update(metadata)
            
            logger.info(f"Video built successfully: {frame_count} frames, {duration_seconds:.2f}s")
            
            return video_bytes, video_metadata
            
        finally:
            # Cleanup temp file
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except Exception as e:
                    logger.warning(f"Failed to remove temp file: {e}")
    
    def build_from_file_paths(
        self,
        file_paths: List[str],
        width: int = 1920,
        height: int = 1080
    ) -> Tuple[bytes, Dict[str, Any]]:
        """
        Build video from list of image file paths.
        
        Args:
            file_paths: List of paths to image files
            width: Output video width
            height: Output video height
        
        Returns:
            Tuple of (video_bytes, video_metadata)
        """
        if not CV2_AVAILABLE:
            raise RuntimeError("OpenCV is required for video building")
        
        images = []
        for path in file_paths:
            try:
                with open(path, 'rb') as f:
                    images.append({'data': f.read()})
            except Exception as e:
                logger.error(f"Failed to read {path}: {e}")
        
        return self.build_from_images(images, width, height)
    
    def _apply_transition(self, frame: np.ndarray, transition_type: str) -> np.ndarray:
        """
        Apply transition effect to frame.
        
        Args:
            frame: Current frame
            transition_type: Type of transition ('fade', 'slide')
        
        Returns:
            Frame with transition applied
        """
        # Placeholder for transition effects
        # In a full implementation, you'd blend with previous frame
        return frame
    
    def estimate_video_size(
        self,
        image_count: int,
        width: int = 1920,
        height: int = 1080,
        duration_seconds: Optional[float] = None
    ) -> int:
        """
        Estimate final video file size.
        
        Args:
            image_count: Number of images
            width: Video width
            height: Video height
            duration_seconds: Optional duration (calculated from fps if not provided)
        
        Returns:
            Estimated size in bytes
        """
        if duration_seconds is None:
            duration_seconds = image_count / self.fps
        
        # Rough estimation: ~5 Mbps for 1080p video
        bitrate = 5_000_000  # bits per second
        
        # Adjust for resolution
        resolution_factor = (width * height) / (1920 * 1080)
        adjusted_bitrate = bitrate * resolution_factor
        
        # Calculate size
        size_bits = adjusted_bitrate * duration_seconds
        size_bytes = int(size_bits / 8)
        
        return size_bytes
    
    def validate_images(self, images: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Validate image sequence before building.
        
        Args:
            images: List of image dictionaries
        
        Returns:
            Validation report dictionary
        """
        report = {
            'total_images': len(images),
            'valid_images': 0,
            'invalid_images': 0,
            'errors': [],
            'warnings': []
        }
        
        if not images:
            report['errors'].append("No images provided")
            return report
        
        for idx, img_dict in enumerate(images):
            try:
                img_bytes = img_dict.get('data')
                if not img_bytes:
                    report['invalid_images'] += 1
                    report['errors'].append(f"Image {idx}: no data")
                    continue
                
                # Try to open image
                img = Image.open(io.BytesIO(img_bytes))
                img.verify()
                report['valid_images'] += 1
                
            except Exception as e:
                report['invalid_images'] += 1
                report['errors'].append(f"Image {idx}: {str(e)}")
        
        # Check for time gaps (if timestamps available)
        if all('timestamp' in img for img in images):
            timestamps = [img['timestamp'] for img in images]
            timestamps.sort()
            
            for i in range(1, len(timestamps)):
                gap = (timestamps[i] - timestamps[i-1]).total_seconds()
                if gap > 300:  # 5 minute gap
                    report['warnings'].append(
                        f"Large time gap detected: {gap/60:.1f} minutes between images {i-1} and {i}"
                    )
        
        return report


if __name__ == "__main__":
    # Test video builder
    print("Video Builder Test")
    print("="*60)
    
    if not CV2_AVAILABLE:
        print("✗ OpenCV not available")
        print("Install with: pip install opencv-python")
        exit(1)
    
    print("✓ OpenCV available")
    
    # Create test images
    print("\nCreating test images...")
    test_images = []
    for i in range(10):
        img = Image.new('RGB', (640, 480), color=(i*25, 100, 200))
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='JPEG')
        test_images.append({'data': img_bytes.getvalue()})
    
    print(f"Created {len(test_images)} test images")
    
    # Build video
    print("\nBuilding video...")
    builder = VideoBuilder(fps=5)
    
    try:
        video_bytes, metadata = builder.build_from_images(test_images, 640, 480)
        print(f"✓ Video built successfully!")
        print(f"  Size: {len(video_bytes) / 1024:.1f} KB")
        print(f"  Duration: {metadata['duration_seconds']:.2f}s")
        print(f"  Frames: {metadata['frame_count']}")
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
