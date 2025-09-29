#!/usr/bin/env python3
"""
Quick Demo Script - Test Core Functionality

This script demonstrates the testing framework by running a quick test
of core functionality across a few key models.

Perfect for:
- First-time users
- Verifying the system works
- Quick validation before production use
"""

import sys
import time
import subprocess
from pathlib import Path

def print_banner(title: str):
    """Print a nice banner."""
    print(f"\n{'='*60}")
    print(f"🚀 {title}")
    print('='*60)

def print_step(step: str, description: str):
    """Print a step with nice formatting."""
    print(f"\n📋 Step {step}: {description}")
    print('-' * 40)

def main():
    """Run the quick demo."""
    print_banner("Quick Demo - Near-Duplicate Similarity Search Testing")
    
    print("This demo will:")
    print("✅ Test 3 key models (DINOv2 Base, CLIP Base, SigLIP Base)")
    print("✅ Test one ensemble combination (DINOv2 + CLIP)")
    print("✅ Test core functionality (upload, search, duplicates)")
    print("✅ VALIDATE MODEL CONSISTENCY (critical for accuracy)")
    print("✅ Verify feature space compatibility")
    print("✅ Test cross-contamination prevention")
    print("✅ Show performance metrics")
    print("✅ Generate a summary report")
    print(f"\n⏱️  Estimated time: 8-12 minutes")
    print(f"📁 Project: {Path.cwd()}")
    
    # Confirm with user
    try:
        response = input("\n🤔 Proceed with demo? [Y/n]: ").lower()
        if response and response not in ['y', 'yes']:
            print("👋 Demo cancelled by user")
            return
    except (KeyboardInterrupt, EOFError):
        print("\n🤖 Running in non-interactive mode...")
        response = 'y'
    
    print_step("1", "Starting Quick Comprehensive Test")
    
    # Run the quick comprehensive test
    try:
        start_time = time.time()
        
        cmd = [
            sys.executable, 
            "test/run_comprehensive_tests.py", 
            "--quick",
            "--skip-large-models"
        ]
        
        print(f"🚀 Running: {' '.join(cmd)}")
        print("📊 This will test core models and functionality...")
        print("⏳ Please wait while the tests run...\n")
        
        result = subprocess.run(cmd, cwd=Path(__file__).parent.parent)  # Run from project root
        
        duration = time.time() - start_time
        
        print_step("2", "Test Results Summary")
        
        if result.returncode == 0:
            print("🎉 SUCCESS! All core tests passed!")
            print("✅ Your similarity search system is working correctly")
            print(f"⏱️  Total time: {duration:.1f} seconds")
            
            print("\n🎯 What was tested:")
            print("  ✅ DINOv2 Base model (768D)")
            print("  ✅ CLIP Base model (768D)")  
            print("  ✅ SigLIP Base model (768D)")
            print("  ✅ Ensemble: DINOv2 + CLIP")
            print("  ✅ Image upload functionality")
            print("  ✅ Similarity search")
            print("  ✅ Duplicate detection")
            print("  ✅ MODEL CONSISTENCY validation")
            print("  ✅ Feature space compatibility")
            print("  ✅ Cross-contamination prevention")
            print("  ✅ API endpoints")
            
            print("\n🚀 Next Steps:")
            print("  📖 Read TESTING_GUIDE.md for full testing options")
            print("  🔬 Run full test suite: python run_comprehensive_tests.py")
            print("  🌐 Start using the API: python run.py")
            
        else:
            print("❌ FAILED! Some tests did not pass")
            print("🔍 Please check the output above for details")
            print(f"⏱️  Total time: {duration:.1f} seconds")
            
            print("\n🛠️  Troubleshooting:")
            print("  📋 Check prerequisites in TESTING_GUIDE.md")
            print("  🔍 Verify Elasticsearch is running")
            print("  📊 Ensure test data exists in dataset/devtest/")
            print("  💾 Check system resources (RAM, disk space)")
            
        print_step("3", "Demo Complete")
        
        if result.returncode == 0:
            print("🎊 Congratulations! Your similarity search system is ready to use!")
        else:
            print("🔧 Please resolve the issues above and try again")
            
    except KeyboardInterrupt:
        print("\n⚠️  Demo interrupted by user")
    except Exception as e:
        print(f"\n💥 Demo failed with error: {e}")
        print("🔧 Please check your environment and try again")
    
    print(f"\n{'='*60}")
    print("👋 Demo finished!")
    print('='*60)

if __name__ == "__main__":
    main()
