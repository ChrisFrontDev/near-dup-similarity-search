#!/usr/bin/env python3
"""
Automated Test Runner for Comprehensive End-to-End Testing

This script:
1. Starts the API server in the background
2. Waits for it to become ready
3. Runs comprehensive tests
4. Shuts down the server
5. Reports results

Usage:
    python run_comprehensive_tests.py [--quick] [--skip-large-models] [--api-only]
    python run_comprehensive_tests.py --help
"""

import sys
import os
import time
import signal
import subprocess
import argparse
import requests
import atexit
from pathlib import Path
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class AutomatedTestRunner:
    """Automated test runner that manages API server and runs tests."""
    
    def __init__(self):
        self.api_process = None
        self.project_root = Path(__file__).parent.parent  # Go up one level from /test to project root
        self.api_url = "http://localhost:8001"
        
        # Register cleanup function
        atexit.register(self.cleanup)
    
    def cleanup(self):
        """Cleanup function to ensure API server is stopped."""
        if self.api_process:
            logger.info("🛑 Stopping API server...")
            try:
                self.api_process.terminate()
                self.api_process.wait(timeout=10)
            except (subprocess.TimeoutExpired, ProcessLookupError):
                try:
                    self.api_process.kill()
                    self.api_process.wait(timeout=5)
                except (subprocess.TimeoutExpired, ProcessLookupError):
                    pass
            logger.info("✅ API server stopped")
    
    def check_api_health(self, timeout: int = 5) -> bool:
        """Check if API is healthy and ready."""
        try:
            response = requests.get(f"{self.api_url}/health", timeout=timeout)
            return response.status_code == 200 and response.json().get("status") == "healthy"
        except Exception:
            return False
    
    def start_api_server(self) -> bool:
        """Start the API server in the background."""
        logger.info("🚀 Starting API server...")
        
        # Check if server is already running
        if self.check_api_health():
            logger.info("✅ API server is already running")
            return True
        
        # Start the server
        try:
            # Use the run.py script to start the server
            self.api_process = subprocess.Popen(
                [sys.executable, "run.py"],
                cwd=self.project_root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=os.environ.copy()
            )
            
            # Wait for server to become ready
            logger.info("⏳ Waiting for API server to start...")
            max_wait_time = 120  # 2 minutes
            wait_interval = 2
            waited = 0
            
            while waited < max_wait_time:
                if self.check_api_health():
                    logger.info(f"✅ API server is ready! (took {waited}s)")
                    return True
                
                time.sleep(wait_interval)
                waited += wait_interval
                
                # Check if process is still running
                if self.api_process.poll() is not None:
                    # Process has terminated
                    stdout, stderr = self.api_process.communicate()
                    logger.error("💥 API server process terminated unexpectedly")
                    logger.error(f"STDOUT: {stdout.decode()}")
                    logger.error(f"STDERR: {stderr.decode()}")
                    return False
                
                if waited % 10 == 0:  # Log every 10 seconds
                    logger.info(f"⏳ Still waiting for API server... ({waited}s)")
            
            logger.error(f"❌ API server failed to start within {max_wait_time}s")
            return False
            
        except Exception as e:
            logger.error(f"💥 Failed to start API server: {e}")
            return False
    
    def run_tests(self, quick: bool = False, skip_large_models: bool = False, api_only: bool = False) -> int:
        """Run the comprehensive tests."""
        logger.info("🧪 Running comprehensive tests...")
        
        # Build command
        cmd = [sys.executable, "comprehensive_end_to_end_test.py"]
        if quick:
            cmd.append("--quick")
        if skip_large_models:
            cmd.append("--skip-large-models")
        if api_only:
            cmd.append("--api-only")
        
        try:
            # Run tests (from the test directory)
            result = subprocess.run(
                cmd,
                cwd=Path(__file__).parent,  # Run from test directory
                env=os.environ.copy()
            )
            
            return result.returncode
            
        except Exception as e:
            logger.error(f"💥 Failed to run tests: {e}")
            return 1
    
    def run_automated_tests(self, quick: bool = False, skip_large_models: bool = False, api_only: bool = False) -> int:
        """Run the complete automated test suite."""
        logger.info("🎯 Starting Automated Test Suite")
        logger.info("=" * 60)
        
        # 1. Start API server
        if not self.start_api_server():
            logger.error("❌ Failed to start API server - aborting tests")
            return 1
        
        try:
            # 2. Run tests
            test_result = self.run_tests(quick, skip_large_models, api_only)
            
            # 3. Report final results
            logger.info("=" * 60)
            if test_result == 0:
                logger.info("🎉 ALL TESTS COMPLETED SUCCESSFULLY!")
                logger.info("✅ Your similarity search system is working perfectly across all models!")
            else:
                logger.error("💥 SOME TESTS FAILED!")
                logger.error("❌ Please check the test output above for details")
            
            return test_result
            
        finally:
            # Always cleanup
            self.cleanup()


def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Automated Test Runner for Comprehensive End-to-End Testing",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python run_comprehensive_tests.py                    # Full test suite
  python run_comprehensive_tests.py --quick            # Quick tests only
  python run_comprehensive_tests.py --skip-large-models # Skip large models
  python run_comprehensive_tests.py --api-only         # API endpoints only

This script will:
1. Start the API server automatically
2. Run comprehensive tests across all models
3. Test all functionalities (upload, search, duplicates, etc.)
4. Generate detailed performance reports
5. Clean up automatically
        """
    )
    
    parser.add_argument("--quick", action="store_true", 
                       help="Run quick tests only (fewer models and test cases)")
    parser.add_argument("--skip-large-models", action="store_true",
                       help="Skip large models for faster testing")
    parser.add_argument("--api-only", action="store_true",
                       help="Test API endpoints only (no performance benchmarks)")
    
    args = parser.parse_args()
    
    print("🤖 Automated Test Runner for Near-Duplicate Similarity Search")
    print("=" * 70)
    print(f"📁 Project directory: {Path(__file__).parent}")
    print(f"🌐 API URL: http://localhost:8001")
    print(f"⚙️  Test mode: {'Quick' if args.quick else 'Full'}")
    print(f"⚙️  Skip large models: {args.skip_large_models}")
    print(f"⚙️  API only: {args.api_only}")
    print()
    
    # Verify test script exists
    test_script = Path(__file__).parent / "comprehensive_end_to_end_test.py"
    if not test_script.exists():
        logger.error("❌ Test script not found!")
        logger.error(f"Expected: {test_script}")
        sys.exit(1)
    
    # Run automated tests
    runner = AutomatedTestRunner()
    result = runner.run_automated_tests(
        quick=args.quick,
        skip_large_models=args.skip_large_models,
        api_only=args.api_only
    )
    
    sys.exit(result)


if __name__ == "__main__":
    main()
