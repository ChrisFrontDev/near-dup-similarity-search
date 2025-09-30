#!/usr/bin/env python3
"""
Launcher script for the Near-Duplicate Similarity Search application.
This script sets up the Python path and starts the main application.
"""

import sys
import os
from pathlib import Path

# Add project root to Python path so we can import src package
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Change working directory to project root to ensure relative paths work
os.chdir(project_root)

if __name__ == "__main__":
    # Import and run the main application from src package
    from src.main import app
    import uvicorn
    
    print("🚀 Starting Near-Duplicate Similarity Search API...")
    print(f"📁 Project root: {project_root}")
    print(f"📦 Source path: {project_root / 'src'}")
    print("🌐 Server will be available at: http://localhost:8001")
    print("📖 API documentation at: http://localhost:8001/docs")
    print()
    
    # Start the FastAPI server
    uvicorn.run(app, host="0.0.0.0", port=8001)
