#!/usr/bin/env python3
"""
🚀 Near-Duplicate Similarity Search - Main Entry Point

This is the main entry point for the Near-Duplicate Similarity Search application.
Run this script to start the web server and API.

Usage:
    python run.py              # Start the web server
    python run.py --help       # Show available options

Requirements:
    - Elasticsearch running (docker-compose up -d)
    - Python dependencies installed (pip install -r requirements.txt)
    - At least one index configured (use the web interface or API)
"""

import sys
import os
import argparse
from pathlib import Path

# Add project root to Python path so we can import src package
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Change working directory to project root to ensure relative paths work
os.chdir(project_root)


def main():
    """Main entry point with command line argument parsing."""
    parser = argparse.ArgumentParser(
        description="Near-Duplicate Similarity Search - High-performance image similarity search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python run.py                    # Start server on default port 8001
    python run.py --port 8000        # Start server on custom port
    python run.py --host 0.0.0.0     # Allow external connections
    
    # Process a directory of images
    python src/process_dataset.py --dataset-path ./my_images --target-index my_index
    
    # Run tests
    python -m pytest tests/
        """
    )
    
    parser.add_argument('--host', default='0.0.0.0', 
                       help='Host to bind to (default: 0.0.0.0)')
    parser.add_argument('--port', type=int, default=8001,
                       help='Port to bind to (default: 8001)')
    parser.add_argument('--reload', action='store_true',
                       help='Enable auto-reload for development')
    
    args = parser.parse_args()
    
    try:
        # Import and run the main application from src package
        from src.main import app
        import uvicorn
        
        print("🔍 Near-Duplicate Similarity Search")
        print("=" * 50)
        print(f"📁 Project root: {project_root}")
        print(f"📦 Source path: {project_root / 'src'}")
        print(f"🌐 Server: http://{args.host}:{args.port}")
        print(f"📖 API docs: http://{args.host}:{args.port}/docs")
        print(f"⚙️ Config: {project_root / 'config'}")
        print("=" * 50)
        print()
        
        # Start the FastAPI server
        uvicorn.run(
            app, 
            host=args.host, 
            port=args.port,
            reload=args.reload
        )
        
    except KeyboardInterrupt:
        print("\n👋 Server stopped by user")
    except Exception as e:
        print(f"❌ Failed to start server: {e}")
        print("\n💡 Quick troubleshooting:")
        print("   1. Is Elasticsearch running? (docker-compose up -d)")
        print("   2. Are dependencies installed? (pip install -r requirements.txt)")
        print("   3. Is there an index configured? (check config/index_config.json)")
        sys.exit(1)


if __name__ == "__main__":
    main()
