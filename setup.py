"""Setup script for Near-Duplicate Similarity Search."""

import os
import subprocess
import sys
import logging
from pathlib import Path

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def check_python_version():
    """Check if Python version is compatible."""
    if sys.version_info < (3, 8):
        logger.error("Python 3.8 or higher is required")
        return False
    logger.info(f"Python version: {sys.version}")
    return True


def check_docker():
    """Check if Docker is available."""
    try:
        subprocess.run(["docker", "--version"], 
                      check=True, capture_output=True)
        logger.info("Docker is available")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        logger.warning("Docker not found - you'll need to set up Elasticsearch manually")
        return False


def install_requirements():
    """Install Python requirements."""
    logger.info("Installing Python requirements...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"], 
                      check=True)
        logger.info("Requirements installed successfully")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to install requirements: {e}")
        return False


def setup_directories():
    """Create necessary directories."""
    directories = ["uploads", "sample_images"]
    for dir_name in directories:
        Path(dir_name).mkdir(exist_ok=True)
        logger.info(f"Created directory: {dir_name}")


def start_elasticsearch():
    """Start Elasticsearch using Docker Compose."""
    if not check_docker():
        return False
    
    logger.info("Starting Elasticsearch with Docker Compose...")
    try:
        subprocess.run(["docker-compose", "up", "-d"], check=True)
        logger.info("Elasticsearch started successfully")
        
        # Wait a moment for Elasticsearch to start
        import time
        logger.info("Waiting for Elasticsearch to be ready...")
        time.sleep(10)
        
        # Check if Elasticsearch is responding
        try:
            import requests
            response = requests.get("http://localhost:9200/_cluster/health", timeout=10)
            if response.status_code == 200:
                logger.info("Elasticsearch is ready!")
                return True
            else:
                logger.warning("Elasticsearch may not be fully ready yet")
                return True
        except Exception:
            logger.warning("Could not verify Elasticsearch status, but container should be starting")
            return True
            
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to start Elasticsearch: {e}")
        return False


def test_installation():
    """Test the installation by importing modules."""
    logger.info("Testing installation...")
    try:
        from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig
        from dinov2_extractor import DINOv2FeatureExtractor
        from elasticsearch_utils import ElasticsearchVectorStore
        logger.info("All modules imported successfully")
        return True
    except ImportError as e:
        logger.error(f"Import error: {e}")
        return False


def main():
    """Main setup function."""
    logger.info("=== Near-Duplicate Similarity Search Setup ===")
    
    # Check prerequisites
    if not check_python_version():
        return False
    
    # Install requirements
    if not install_requirements():
        return False
    
    # Setup directories
    setup_directories()
    
    # Test installation
    if not test_installation():
        return False
    
    # Start Elasticsearch
    docker_available = start_elasticsearch()
    
    logger.info("\n=== Setup Complete ===")
    
    if docker_available:
        logger.info("✅ Python dependencies installed")
        logger.info("✅ Directories created")
        logger.info("✅ Elasticsearch started")
        logger.info("\nNext steps:")
        logger.info("1. Run 'python example_usage.py' to test the system")
        logger.info("2. Run 'python main.py' to start the web API")
        logger.info("3. Visit http://localhost:8000/docs for API documentation")
    else:
        logger.info("✅ Python dependencies installed")
        logger.info("✅ Directories created")
        logger.info("⚠️  Elasticsearch setup skipped (Docker not available)")
        logger.info("\nNext steps:")
        logger.info("1. Set up Elasticsearch manually")
        logger.info("2. Run 'python example_usage.py' to test the system")
        logger.info("3. Run 'python main.py' to start the web API")
    
    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
