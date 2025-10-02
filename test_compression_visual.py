"""
Example script demonstrating visual comparison of image compression.
"""

import numpy as np
from PIL import Image
from app.utils.image_compress import (
    compress_image, 
    compress_image_to_target_size,
    compare_compression
)


def test_with_real_image(image_path: str):
    """Test compression with a real image file."""
    print(f"Loading image from: {image_path}")
    img = Image.open(image_path)
    img_array = np.array(img)
    
    print(f"Original image shape: {img_array.shape}")
    
    # Test different quality levels
    for quality in [90, 75, 60]:
        print(f"\n{'='*60}")
        print(f"Testing Quality: {quality}")
        print('='*60)
        
        compressed = compress_image(img_array, quality=quality)
        metrics = compare_compression(
            img_array, 
            compressed, 
            show_plot=True,  # Set to True to see the plot
            save_path=f"comparison_q{quality}.png"
        )
        
        print(f"\nResults:")
        print(f"  Original size: {metrics['original_size_kb']:.1f} KB")
        print(f"  Compressed size: {metrics['compressed_size_kb']:.1f} KB")
        print(f"  Space saved: {metrics['space_saved_percent']:.1f}%")
        print(f"  PSNR: {metrics['psnr']:.2f} dB")
        if metrics['ssim'] is not None:
            print(f"  SSIM: {metrics['ssim']:.4f}")
        print(f"  Mean pixel diff: {metrics['mean_diff']:.2f}")


def test_with_generated_image():
    """Test compression with a generated colorful image."""
    print("Creating a test image with gradients...")
    
    # Create a more realistic test image with gradients and patterns
    height, width = 800, 1200
    test_img = np.zeros((height, width, 3), dtype=np.uint8)
    
    # Create gradient background
    for i in range(height):
        for j in range(width):
            test_img[i, j] = [
                int(255 * i / height),  # Red gradient
                int(255 * j / width),   # Green gradient
                int(128 + 127 * np.sin(i / 50) * np.cos(j / 50))  # Blue pattern
            ]
    
    print(f"Test image shape: {test_img.shape}")
    
    # Compare different compression settings
    test_cases = [
        (90, "High Quality"),
        (75, "Good Quality"),
        (50, "Medium Quality"),
        (30, "Low Quality")
    ]
    
    print("\n" + "="*60)
    print("Comparison of Different Quality Levels")
    print("="*60)
    
    for quality, label in test_cases:
        compressed = compress_image(test_img, quality=quality)
        metrics = compare_compression(test_img, compressed, show_plot=False)
        
        print(f"\n{label} (Q={quality}):")
        print(f"  Size: {metrics['compressed_size_kb']:.1f} KB")
        print(f"  PSNR: {metrics['psnr']:.2f} dB {'✓' if metrics['psnr'] > 30 else '✗'}")
        if metrics['ssim'] is not None:
            print(f"  SSIM: {metrics['ssim']:.4f} {'✓' if metrics['ssim'] > 0.90 else '✗'}")
        print(f"  Space saved: {metrics['space_saved_percent']:.1f}%")
    
    # Show visual comparison for one quality level
    print(f"\n{'='*60}")
    print("Generating visual comparison plot (Quality=75)...")
    print("="*60)
    compressed = compress_image(test_img, quality=75)
    compare_compression(
        test_img, 
        compressed, 
        show_plot=True,  # This will display the plot
        save_path="comparison_test_gradient.png"
    )
    print("\n✓ Comparison plot saved as 'comparison_test_gradient.png'")


def test_target_size_compression():
    """Test compression to a specific target file size."""
    print("\n" + "="*60)
    print("Testing Target Size Compression")
    print("="*60)
    
    # Create test image
    test_img = np.random.randint(100, 200, (600, 800, 3), dtype=np.uint8)
    
    target_sizes = [100, 50, 25]  # Target sizes in KB
    
    for target_kb in target_sizes:
        print(f"\nTarget size: {target_kb} KB")
        compressed = compress_image_to_target_size(test_img, target_kb=target_kb)
        metrics = compare_compression(test_img, compressed, show_plot=False)
        
        print(f"  Achieved size: {metrics['compressed_size_kb']:.1f} KB")
        print(f"  PSNR: {metrics['psnr']:.2f} dB")
        if metrics['ssim'] is not None:
            print(f"  SSIM: {metrics['ssim']:.4f}")


if __name__ == "__main__":
    print("Image Compression Visual Comparison Demo")
    print("="*60)
    
    # Test with generated image (always available)
    test_with_generated_image()
    
    # Test target size compression
    test_target_size_compression()
    
    # Uncomment to test with your own image
    # test_with_real_image("path/to/your/image.jpg")
    
    print("\n" + "="*60)
    print("Demo complete!")
    print("="*60)
    print("\nTo test with your own image:")
    print("  test_with_real_image('path/to/your/image.jpg')")
