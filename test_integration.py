#!/usr/bin/env python3
"""Integration test for capture agent."""

import logging
import sys

import httpx
import mss
from mss.tools import to_png

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_screen_capture():
    """Test screen capture functionality."""
    logger.info("Testing screen capture...")
    try:
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            screenshot = sct.grab(monitor)
            png_bytes = to_png(screenshot.rgb, screenshot.size)
        
        logger.info(f"✓ Captured {len(png_bytes):,} bytes")
        return png_bytes
    except Exception as e:
        logger.error(f"✗ Screen capture failed: {e}")
        return None


def test_backend_health():
    """Test backend health endpoint."""
    logger.info("Testing backend health...")
    try:
        with httpx.Client(timeout=3.0) as client:
            response = client.get("http://100.86.214.65:8000/health")
        
        logger.info(f"✓ Backend reachable (status {response.status_code})")
        return True
    except Exception as e:
        logger.error(f"✗ Backend health check failed: {e}")
        return False


def test_full_workflow(png_bytes):
    """Test full capture and POST workflow."""
    logger.info("Testing full workflow...")
    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.post(
                "http://100.86.214.65:8000/ingest",
                files={"file": ("test.png", png_bytes, "image/png")}
            )
        
        if response.status_code == 200:
            logger.info(f"✓ Successfully posted {len(png_bytes):,} bytes")
            logger.info(f"  Response: {response.text[:100]}")
            return True
        else:
            logger.error(f"✗ Backend returned status {response.status_code}")
            logger.error(f"  Response: {response.text[:100]}")
            return False
    except Exception as e:
        logger.error(f"✗ Full workflow failed: {e}")
        return False


def main():
    """Run all integration tests."""
    logger.info("=== Capture Agent Integration Test ===\n")
    
    # Test 1: Screen capture
    png_bytes = test_screen_capture()
    if not png_bytes:
        logger.error("\n✗ Screen capture test failed, aborting")
        return 1
    
    # Test 2: Backend health
    if not test_backend_health():
        logger.error("\n✗ Backend health test failed, aborting")
        return 1
    
    # Test 3: Full workflow
    if not test_full_workflow(png_bytes):
        logger.error("\n✗ Full workflow test failed")
        return 1
    
    logger.info("\n=== All Integration Tests Passed ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
