"""
Image compression utility to reduce file size while maintaining reasonable quality.
Supports both NumPy arrays and PIL images.
"""

from io import BytesIO
from typing import Union, Tuple, Optional
import numpy as np
from PIL import Image
try:
    import matplotlib.pyplot as plt
    from skimage.metrics import structural_similarity as ssim
    from skimage.metrics import peak_signal_noise_ratio as psnr
    METRICS_AVAILABLE = True
except ImportError:
    METRICS_AVAILABLE = False


def compress_image(
    image: Union[np.ndarray, Image.Image],
    max_size: Optional[Tuple[int, int]] = None,
    quality: int = 85,
    format: str = "JPEG",
    optimize: bool = True
) -> bytes:
    """
    Compress an image to reduce file size while maintaining reasonable quality.
    
    Args:
        image: Input image as NumPy array (H, W, C) or PIL Image
        max_size: Optional maximum dimensions (width, height).
            If provided, image will be downscaled but never upscaled.
            If None, original dimensions are preserved.
        quality: JPEG/WebP quality (1-100). 85 is a good balance. Lower = smaller file.
        format: Output format ('JPEG', 'PNG', 'WebP'). JPEG is smallest for photos.
        optimize: Enable format-specific optimization (slightly slower but smaller).
    
    Returns:
        Compressed image as bytes
    
    Example:
        >>> img_array = np.random.randint(0, 255, (1080, 1920, 3), dtype=np.uint8)
        >>> compressed_bytes = compress_image(img_array, quality=80)
        >>> print(f"Compressed size: {len(compressed_bytes) / 1024:.1f} KB")
    """
    # Convert NumPy array to PIL Image if needed
    if isinstance(image, np.ndarray):
        # Handle different array shapes
        if image.ndim == 2:  # Grayscale
            pil_image = Image.fromarray(image, mode='L')
        elif image.ndim == 3:
            if image.shape[2] == 3:  # RGB
                pil_image = Image.fromarray(image, mode='RGB')
            elif image.shape[2] == 4:  # RGBA
                pil_image = Image.fromarray(image, mode='RGBA')
            else:
                raise ValueError(f"Unsupported number of channels: {image.shape[2]}")
        else:
            raise ValueError(f"Unsupported array shape: {image.shape}")
    else:
        pil_image = image.copy()
    
    # Convert RGBA to RGB if saving as JPEG (JPEG doesn't support transparency)
    if format.upper() == 'JPEG' and pil_image.mode in ('RGBA', 'LA', 'P'):
        # Create white background
        rgb_image = Image.new('RGB', pil_image.size, (255, 255, 255))
        if pil_image.mode == 'P':
            pil_image = pil_image.convert('RGBA')
        rgb_image.paste(pil_image, mask=pil_image.split()[-1] if pil_image.mode in ('RGBA', 'LA') else None)
        pil_image = rgb_image
    
    # Resize if larger than max_size
    if max_size and (pil_image.width > max_size[0] or pil_image.height > max_size[1]):
        pil_image.thumbnail(max_size, Image.Resampling.LANCZOS)
    
    # Compress to bytes
    buffer = BytesIO()
    save_kwargs = {
        'format': format.upper(),
        'optimize': optimize,
    }
    
    # Add quality parameter for formats that support it
    if format.upper() in ('JPEG', 'WEBP'):
        save_kwargs['quality'] = quality
    elif format.upper() == 'PNG':
        # PNG uses compress_level (0-9), not quality
        # Map quality (0-100) to compress_level (9-0) for consistency
        compress_level = max(0, min(9, int((100 - quality) / 11)))
        save_kwargs['compress_level'] = compress_level
    
    pil_image.save(buffer, **save_kwargs)
    return buffer.getvalue()


def compress_image_to_target_size(
    image: Union[np.ndarray, Image.Image],
    target_kb: int = 200,
    max_size: Optional[Tuple[int, int]] = None,
    format: str = "JPEG",
    min_quality: int = 50,
    max_quality: int = 95
) -> bytes:
    """
    Compress an image to approximately a target file size using binary search.
    
    Args:
        image: Input image as NumPy array or PIL Image
        target_kb: Target file size in kilobytes
        max_size: Optional maximum dimensions (width, height).
            If provided, images will be downscaled but never upscaled.
            If None, original dimensions are preserved.
        format: Output format ('JPEG', 'PNG', 'WebP')
        min_quality: Minimum acceptable quality
        max_quality: Starting quality value
    
    Returns:
        Compressed image as bytes, as close to target size as possible
    
    Example:
        >>> img = Image.open("large_photo.jpg")
        >>> compressed = compress_image_to_target_size(img, target_kb=150)
        >>> print(f"Size: {len(compressed) / 1024:.1f} KB")
    """
    target_bytes = target_kb * 1024
    
    # Try max quality first
    compressed = compress_image(image, max_size, max_quality, format)
    if len(compressed) <= target_bytes:
        return compressed
    
    # Binary search for optimal quality
    low, high = min_quality, max_quality
    best_compressed = compressed
    
    while low <= high:
        mid = (low + high) // 2
        compressed = compress_image(image, max_size, mid, format)
        size = len(compressed)
        
        if size <= target_bytes:
            best_compressed = compressed
            low = mid + 1  # Try higher quality
        else:
            high = mid - 1  # Try lower quality
    
    return best_compressed


def get_compression_stats(
    original: Union[np.ndarray, Image.Image],
    compressed_bytes: bytes
) -> dict:
    """
    Get statistics about the compression.
    
    Args:
        original: Original image
        compressed_bytes: Compressed image bytes
    
    Returns:
        Dictionary with compression statistics
    """
    if isinstance(original, np.ndarray):
        original_bytes = original.nbytes
        shape = original.shape
    else:
        # Estimate original size
        original_bytes = original.width * original.height * len(original.getbands())
        shape = (original.height, original.width, len(original.getbands()))
    
    compressed_size = len(compressed_bytes)
    compression_ratio = original_bytes / compressed_size if compressed_size > 0 else 0
    space_saved = ((original_bytes - compressed_size) / original_bytes * 100) if original_bytes > 0 else 0
    
    return {
        'original_size_kb': original_bytes / 1024,
        'compressed_size_kb': compressed_size / 1024,
        'compression_ratio': compression_ratio,
        'space_saved_percent': space_saved,
        'original_shape': shape
    }


def compare_compression(
    original: Union[np.ndarray, Image.Image],
    compressed_bytes: bytes,
    show_plot: bool = True,
    save_path: Optional[str] = None
) -> dict:
    """
    Compare original and compressed images with visual and numerical metrics.
    
    Args:
        original: Original image as NumPy array or PIL Image
        compressed_bytes: Compressed image bytes
        show_plot: Whether to display the comparison plot
        save_path: Optional path to save the comparison plot
    
    Returns:
        Dictionary with comparison metrics including PSNR, SSIM, and MSE
    
    Example:
        >>> compressed = compress_image(img_array, quality=80)
        >>> metrics = compare_compression(img_array, compressed)
        >>> print(f"PSNR: {metrics['psnr']:.2f} dB")
    """
    # Convert original to numpy array if needed
    if isinstance(original, Image.Image):
        original_array = np.array(original)
    else:
        original_array = original.copy()
    
    # Decode compressed bytes back to image
    compressed_image = Image.open(BytesIO(compressed_bytes))
    compressed_array = np.array(compressed_image)
    
    # Ensure both arrays have same shape (compressed might be resized or converted)
    if original_array.shape != compressed_array.shape:
        # Resize compressed to match original for comparison
        if compressed_array.shape[:2] != original_array.shape[:2]:
            compressed_image_resized = compressed_image.resize(
                (original_array.shape[1], original_array.shape[0]),
                Image.Resampling.LANCZOS
            )
            compressed_array = np.array(compressed_image_resized)
        
        # Handle channel differences (e.g., RGBA vs RGB)
        if len(original_array.shape) == 3 and len(compressed_array.shape) == 3:
            if original_array.shape[2] != compressed_array.shape[2]:
                if original_array.shape[2] == 4 and compressed_array.shape[2] == 3:
                    # Original has alpha, compressed doesn't
                    original_array = original_array[:, :, :3]
                elif original_array.shape[2] == 3 and compressed_array.shape[2] == 4:
                    # Compressed has alpha, original doesn't
                    compressed_array = compressed_array[:, :, :3]
    
    # Calculate metrics
    metrics = {}
    
    # Mean Squared Error
    mse = np.mean((original_array.astype(float) - compressed_array.astype(float)) ** 2)
    metrics['mse'] = mse
    
    # Peak Signal-to-Noise Ratio (higher is better, >30 dB is good)
    if mse > 0:
        max_pixel = 255.0
        psnr_value = 20 * np.log10(max_pixel / np.sqrt(mse))
        metrics['psnr'] = psnr_value
    else:
        metrics['psnr'] = float('inf')
    
    # Structural Similarity Index (0-1, higher is better, >0.95 is good)
    if METRICS_AVAILABLE:
        try:
            if len(original_array.shape) == 3:
                ssim_value = ssim(original_array, compressed_array, channel_axis=2, data_range=255)
            else:
                ssim_value = ssim(original_array, compressed_array, data_range=255)
            metrics['ssim'] = ssim_value
        except Exception as e:
            metrics['ssim'] = None
            metrics['ssim_error'] = str(e)
    else:
        metrics['ssim'] = None
    
    # Absolute difference
    diff_array = np.abs(original_array.astype(float) - compressed_array.astype(float))
    metrics['max_diff'] = np.max(diff_array)
    metrics['mean_diff'] = np.mean(diff_array)
    
    # File size stats
    stats = get_compression_stats(original, compressed_bytes)
    metrics.update(stats)
    
    # Visualization
    if show_plot or save_path:
        if not METRICS_AVAILABLE:
            print("Warning: matplotlib not available. Install with: pip install matplotlib")
        else:
            fig, axes = plt.subplots(2, 2, figsize=(12, 10))
            
            # Original
            axes[0, 0].imshow(original_array if len(original_array.shape) == 3 else original_array, cmap='gray' if len(original_array.shape) == 2 else None)
            axes[0, 0].set_title(f'Original\n{stats["original_size_kb"]:.1f} KB')
            axes[0, 0].axis('off')
            
            # Compressed
            axes[0, 1].imshow(compressed_array if len(compressed_array.shape) == 3 else compressed_array, cmap='gray' if len(compressed_array.shape) == 2 else None)
            axes[0, 1].set_title(f'Compressed\n{stats["compressed_size_kb"]:.1f} KB ({stats["space_saved_percent"]:.1f}% saved)')
            axes[0, 1].axis('off')
            
            # Difference heatmap
            if len(diff_array.shape) == 3:
                diff_display = np.mean(diff_array, axis=2)
            else:
                diff_display = diff_array
            im = axes[1, 0].imshow(diff_display, cmap='hot', vmin=0, vmax=50)
            axes[1, 0].set_title(f'Difference Heatmap\nMean: {metrics["mean_diff"]:.2f}, Max: {metrics["max_diff"]:.2f}')
            axes[1, 0].axis('off')
            plt.colorbar(im, ax=axes[1, 0])
            
            # Metrics text
            axes[1, 1].axis('off')
            metrics_text = "Quality Metrics:\n\n"
            metrics_text += f"PSNR: {metrics['psnr']:.2f} dB\n"
            metrics_text += f"  (>40 dB: Excellent)\n"
            metrics_text += f"  (30-40 dB: Good)\n"
            metrics_text += f"  (<30 dB: Poor)\n\n"
            
            if metrics['ssim'] is not None:
                metrics_text += f"SSIM: {metrics['ssim']:.4f}\n"
                metrics_text += f"  (>0.95: Excellent)\n"
                metrics_text += f"  (0.90-0.95: Good)\n"
                metrics_text += f"  (<0.90: Poor)\n\n"
            
            metrics_text += f"MSE: {metrics['mse']:.2f}\n\n"
            metrics_text += f"Compression: {metrics['compression_ratio']:.2f}x\n"
            metrics_text += f"Space saved: {metrics['space_saved_percent']:.1f}%"
            
            axes[1, 1].text(0.1, 0.5, metrics_text, fontsize=11, verticalalignment='center',
                          family='monospace', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
            
            plt.tight_layout()
            
            if save_path:
                plt.savefig(save_path, dpi=150, bbox_inches='tight')
                print(f"Comparison plot saved to: {save_path}")
            
            if show_plot:
                plt.show()
            else:
                plt.close()
    
    return metrics


if __name__ == "__main__":
    # Demo usage
    print("Creating test image...")
    test_array = np.random.randint(0, 255, (1080, 1920, 3), dtype=np.uint8)
    
    print("\nTest 1: Standard compression")
    compressed = compress_image(test_array, quality=85)
    stats = get_compression_stats(test_array, compressed)
    print(f"Original: {stats['original_size_kb']:.1f} KB")
    print(f"Compressed: {stats['compressed_size_kb']:.1f} KB")
    print(f"Compression ratio: {stats['compression_ratio']:.2f}x")
    print(f"Space saved: {stats['space_saved_percent']:.1f}%")
    
    print("\nTest 2: Target size compression (200 KB)")
    compressed = compress_image_to_target_size(test_array, target_kb=200)
    stats = get_compression_stats(test_array, compressed)
    print(f"Compressed: {stats['compressed_size_kb']:.1f} KB")
    
    print("\nTest 3: WebP format")
    compressed = compress_image(test_array, quality=85, format='WebP')
    stats = get_compression_stats(test_array, compressed)
    print(f"Compressed (WebP): {stats['compressed_size_kb']:.1f} KB")
    
    print("\nTest 4: PIL Image input")
    pil_img = Image.fromarray(test_array)
    compressed = compress_image(pil_img, quality=80)
    stats = get_compression_stats(pil_img, compressed)
    print(f"Compressed (from PIL): {stats['compressed_size_kb']:.1f} KB")
    
    print("\n" + "="*60)
    print("Test 5: Visual Comparison")
    print("="*60)
    if METRICS_AVAILABLE:
        print("Comparing original vs compressed (quality=70)...")
        compressed_70 = compress_image(test_array, quality=70)
        metrics = compare_compression(test_array, compressed_70, show_plot=False)
        
        print(f"\nQuality Metrics (Quality=70):")
        print(f"  PSNR: {metrics['psnr']:.2f} dB {'✓ Good' if metrics['psnr'] > 30 else '✗ Poor'}")
        if metrics['ssim'] is not None:
            print(f"  SSIM: {metrics['ssim']:.4f} {'✓ Excellent' if metrics['ssim'] > 0.95 else '✓ Good' if metrics['ssim'] > 0.90 else '✗ Poor'}")
        print(f"  Mean pixel difference: {metrics['mean_diff']:.2f}")
        print(f"  Max pixel difference: {metrics['max_diff']:.2f}")
        print(f"  Compression: {metrics['compression_ratio']:.2f}x")
        
        print("\nComparing different quality levels...")
        for quality in [95, 85, 70, 50]:
            compressed_q = compress_image(test_array, quality=quality)
            metrics_q = compare_compression(test_array, compressed_q, show_plot=False)
            print(f"\nQuality {quality}:")
            print(f"  Size: {metrics_q['compressed_size_kb']:.1f} KB")
            print(f"  PSNR: {metrics_q['psnr']:.2f} dB")
            if metrics_q['ssim'] is not None:
                print(f"  SSIM: {metrics_q['ssim']:.4f}")
        
        print("\n💡 Tip: Set show_plot=True to see visual comparison")
        print("   Example: compare_compression(img, compressed_bytes, show_plot=True)")
    else:
        print("⚠️  Install optional dependencies for visual comparison:")
        print("   pip install matplotlib scikit-image")
        print("\nBasic comparison (without visualization):")
        compressed_70 = compress_image(test_array, quality=70)
        metrics = compare_compression(test_array, compressed_70, show_plot=False)
        print(f"  PSNR: {metrics['psnr']:.2f} dB")
        print(f"  Mean pixel difference: {metrics['mean_diff']:.2f}")
