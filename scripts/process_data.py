#!/usr/bin/env python3
"""
Launcher script for the dataset processing utility.
This script sets up the Python path and runs the dataset processor.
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
    # Import and run the dataset processor
    from process_dataset import main
    
    print("📊 Starting Dataset Processing...")
    print(f"📁 Project root: {project_root}")
    print(f"📦 Source path: {src_path}")
    print()
    
    # Run the dataset processor
    main()
