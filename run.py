#!/usr/bin/env python3
"""
Launcher script for the Near-Duplicate Similarity Search application.
This script sets up the Python path and starts the main application.
"""

import sys
import os
from pathlib import Path

# Add src directory to Python path
project_root = Path(__file__).parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))

# Change working directory to project root to ensure relative paths work
os.chdir(project_root)

if __name__ == "__main__":
    # Import and run the main application
    from main import app
    import uvicorn
    
    print("🚀 Starting Near-Duplicate Similarity Search API...")
    print(f"📁 Project root: {project_root}")
    print(f"📦 Source path: {src_path}")
    print("🌐 Server will be available at: http://localhost:8001")
    print("📖 API documentation at: http://localhost:8001/docs")
    print()
    
    # Start the FastAPI server
    uvicorn.run(app, host="0.0.0.0", port=8001)
