"""
Resource Manager - Protects against RAM overflow and spam
"""

import psutil
import time
import logging
from typing import Callable, Any, Optional
from functools import wraps
from threading import Lock
from collections import deque
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class RAMMonitor:
    """Monitor and manage RAM usage"""
    
    def __init__(self, max_ram_percent: float = 80.0, warning_percent: float = 70.0):
        """
        Initialize RAM monitor.
        
        Args:
            max_ram_percent: Maximum RAM usage percentage (0-100)
            warning_percent: Warning threshold percentage
        """
        self.max_ram_percent = max_ram_percent
        self.warning_percent = warning_percent
        
    def get_ram_usage(self) -> float:
        """Get current RAM usage percentage"""
        return psutil.virtual_memory().percent
    
    def get_available_ram_mb(self) -> float:
        """Get available RAM in MB"""
        return psutil.virtual_memory().available / (1024 * 1024)
    
    def is_safe_to_proceed(self) -> bool:
        """Check if it's safe to proceed with memory-intensive operation"""
        usage = self.get_ram_usage()
        if usage >= self.max_ram_percent:
            logger.warning(f"RAM usage too high: {usage:.1f}% >= {self.max_ram_percent}%")
            return False
        return True
    
    def check_and_warn(self) -> None:
        """Check RAM and issue warning if needed"""
        usage = self.get_ram_usage()
        if usage >= self.warning_percent:
            logger.warning(f"RAM usage high: {usage:.1f}% (threshold: {self.warning_percent}%)")
    
    def wait_for_ram_availability(self, timeout_seconds: int = 60, check_interval: float = 1.0) -> bool:
        """
        Wait until RAM is available.
        
        Args:
            timeout_seconds: Maximum wait time
            check_interval: Check interval in seconds
            
        Returns:
            True if RAM is available, False if timeout
        """
        start_time = time.time()
        while time.time() - start_time < timeout_seconds:
            if self.is_safe_to_proceed():
                return True
            logger.info(f"Waiting for RAM... Current usage: {self.get_ram_usage():.1f}%")
            time.sleep(check_interval)
        return False


class RateLimiter:
    """Rate limiter to prevent spam"""
    
    def __init__(self, max_calls: int, time_window_seconds: float):
        """
        Initialize rate limiter.
        
        Args:
            max_calls: Maximum number of calls allowed
            time_window_seconds: Time window in seconds
        """
        self.max_calls = max_calls
        self.time_window = time_window_seconds
        self.calls = deque()
        self.lock = Lock()
        
    def is_allowed(self) -> bool:
        """Check if a call is allowed"""
        with self.lock:
            now = time.time()
            
            # Remove old calls outside the time window
            while self.calls and now - self.calls[0] > self.time_window:
                self.calls.popleft()
            
            # Check if we can make another call
            if len(self.calls) < self.max_calls:
                self.calls.append(now)
                return True
            return False
    
    def wait_and_acquire(self, timeout_seconds: int = 60) -> bool:
        """
        Wait until a call slot is available.
        
        Args:
            timeout_seconds: Maximum wait time
            
        Returns:
            True if acquired, False if timeout
        """
        start_time = time.time()
        while time.time() - start_time < timeout_seconds:
            if self.is_allowed():
                return True
            
            # Calculate wait time based on oldest call
            with self.lock:
                if self.calls:
                    oldest_call = self.calls[0]
                    wait_time = self.time_window - (time.time() - oldest_call)
                    if wait_time > 0:
                        time.sleep(min(wait_time, 1.0))
                    else:
                        time.sleep(0.1)
        return False
    
    def get_stats(self) -> dict:
        """Get rate limiter statistics"""
        with self.lock:
            now = time.time()
            # Clean old calls
            while self.calls and now - self.calls[0] > self.time_window:
                self.calls.popleft()
            
            return {
                'current_calls': len(self.calls),
                'max_calls': self.max_calls,
                'time_window_seconds': self.time_window,
                'available_slots': self.max_calls - len(self.calls)
            }


def ram_safe(max_ram_percent: float = 99.0, wait_timeout: int = 60):
    """
    Decorator to protect functions from running when RAM is too high.
    
    Args:
        max_ram_percent: Maximum RAM percentage allowed
        wait_timeout: Timeout for waiting
    """
    def decorator(func: Callable) -> Callable:
        monitor = RAMMonitor(max_ram_percent=max_ram_percent)
        
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            # Check RAM before execution
            if not monitor.is_safe_to_proceed():
                logger.warning(f"RAM too high ({monitor.get_ram_usage():.1f}%), waiting...")
                if not monitor.wait_for_ram_availability(timeout_seconds=wait_timeout):
                    raise MemoryError(f"RAM usage too high after {wait_timeout}s timeout")
            
            # Execute function
            try:
                result = func(*args, **kwargs)
                return result
            finally:
                # Log RAM usage after execution
                monitor.check_and_warn()
        
        return wrapper
    return decorator


def rate_limit(max_calls: int, time_window_seconds: float):
    """
    Decorator to rate limit function calls.
    
    Args:
        max_calls: Maximum calls allowed
        time_window_seconds: Time window in seconds
    """
    def decorator(func: Callable) -> Callable:
        limiter = RateLimiter(max_calls, time_window_seconds)
        
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            if not limiter.wait_and_acquire(timeout_seconds=60):
                raise RuntimeError(f"Rate limit exceeded: {max_calls} calls per {time_window_seconds}s")
            return func(*args, **kwargs)
        
        return wrapper
    return decorator


class ChunkManager:
    """Manages chunked operations for memory efficiency"""
    
    def __init__(self, max_chunk_size_mb: float = 100.0):
        """
        Initialize chunk manager.
        
        Args:
            max_chunk_size_mb: Maximum chunk size in MB
        """
        self.max_chunk_size_mb = max_chunk_size_mb
        self.max_chunk_size_bytes = max_chunk_size_mb * 1024 * 1024
        
    def calculate_chunks(self, total_items: int, item_size_bytes: int) -> list:
        """
        Calculate chunk sizes based on memory constraints.
        
        Args:
            total_items: Total number of items
            item_size_bytes: Size of each item in bytes
            
        Returns:
            List of (start_idx, end_idx) tuples
        """
        items_per_chunk = max(1, int(self.max_chunk_size_bytes / item_size_bytes))
        chunks = []
        
        for start_idx in range(0, total_items, items_per_chunk):
            end_idx = min(start_idx + items_per_chunk, total_items)
            chunks.append((start_idx, end_idx))
        
        logger.info(f"Split {total_items} items into {len(chunks)} chunks "
                   f"({items_per_chunk} items per chunk)")
        return chunks
    
    def calculate_tile_chunks(self, num_tiles: int, tile_size_bytes: int) -> list:
        """
        Calculate chunks for tile downloading.
        
        Args:
            num_tiles: Number of tiles
            tile_size_bytes: Estimated size per tile
            
        Returns:
            List of chunk sizes
        """
        return self.calculate_chunks(num_tiles, tile_size_bytes)


class ResourceManager:
    """Combined resource manager with RAM and rate limiting"""
    
    def __init__(
        self,
        max_ram_percent: float = 80.0,
        max_requests_per_second: int = 10,
        max_chunk_size_mb: float = 100.0
    ):
        """
        Initialize resource manager.
        
        Args:
            max_ram_percent: Maximum RAM usage percentage
            max_requests_per_second: Max requests per second
            max_chunk_size_mb: Max chunk size for operations
        """
        self.ram_monitor = RAMMonitor(max_ram_percent=max_ram_percent)
        self.rate_limiter = RateLimiter(max_calls=max_requests_per_second, time_window_seconds=1.0)
        self.chunk_manager = ChunkManager(max_chunk_size_mb=max_chunk_size_mb)
        
    def check_resources(self) -> bool:
        """Check if resources are available"""
        return self.ram_monitor.is_safe_to_proceed()
    
    def acquire_request_slot(self, timeout_seconds: int = 60) -> bool:
        """Acquire a request slot (rate limiting)"""
        return self.rate_limiter.wait_and_acquire(timeout_seconds=timeout_seconds)
    
    def get_status(self) -> dict:
        """Get resource manager status"""
        return {
            'ram_usage_percent': self.ram_monitor.get_ram_usage(),
            'available_ram_mb': self.ram_monitor.get_available_ram_mb(),
            'rate_limit': self.rate_limiter.get_stats(),
            'max_chunk_size_mb': self.chunk_manager.max_chunk_size_mb
        }
    
    def log_status(self):
        """Log current resource status"""
        status = self.get_status()
        logger.info(f"Resources: RAM={status['ram_usage_percent']:.1f}%, "
                   f"Available={status['available_ram_mb']:.0f}MB, "
                   f"Rate: {status['rate_limit']['current_calls']}/{status['rate_limit']['max_calls']}")


if __name__ == "__main__":
    # Test resource manager
    logging.basicConfig(level=logging.INFO)
    
    manager = ResourceManager(max_ram_percent=80, max_requests_per_second=5)
    manager.log_status()
    
    # Test rate limiting
    print("\nTesting rate limiter...")
    for i in range(10):
        if manager.acquire_request_slot():
            print(f"Request {i+1} allowed")
        else:
            print(f"Request {i+1} blocked")
        time.sleep(0.1)
