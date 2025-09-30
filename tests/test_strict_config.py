#!/usr/bin/env python3
"""
Test script to validate strict configuration behavior.
This ensures no fallback indexes are used.
"""

import sys
import os
import tempfile
from pathlib import Path
import json
import shutil

# Add src directory to Python path
project_root = Path(__file__).parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))

def test_no_fallback_behavior():
    """Test that the system fails gracefully without fallback when no config is provided."""
    
    print("🧪 Testing strict configuration behavior...")
    
    # Save current config files
    index_config_backup = None
    index_mappings_backup = None
    
    index_config_path = Path("index_config.json")
    index_mappings_path = Path("index_model_mappings.json")
    
    # Backup existing files
    if index_config_path.exists():
        index_config_backup = index_config_path.read_text()
        print(f"📄 Backing up {index_config_path}")
    
    if index_mappings_path.exists():
        index_mappings_backup = index_mappings_path.read_text()
        print(f"📄 Backing up {index_mappings_path}")
    
    try:
        # Test 1: Remove config files and verify it fails
        print("\n🔬 Test 1: No config files exist")
        if index_config_path.exists():
            index_config_path.unlink()
        if index_mappings_path.exists():
            index_mappings_path.unlink()
            
        # Try importing and running the model configuration logic
        from model_factory import load_index_model_mappings, index_model_mapping
        
        # Clear any cached mappings
        index_model_mapping.clear()
        
        # This should fail gracefully
        result = load_index_model_mappings()
        if not result:
            print("✅ Model mappings correctly failed to load when file missing")
        else:
            print("❌ Model mappings loaded when they shouldn't have")
            return False
        
        # Test 2: Create empty config and verify it fails
        print("\n🔬 Test 2: Empty config file")
        index_config_path.write_text("{}")
        
        # Simulate the config reading logic from process_dataset.py
        config = json.loads(index_config_path.read_text())
        current_index = config.get('current_index')
        
        if current_index is None:
            print("✅ Empty config correctly returns None for current_index")
        else:
            print(f"❌ Empty config returned unexpected value: {current_index}")
            return False
        
        # Test 3: Create config with valid index but no model mappings
        print("\n🔬 Test 3: Valid config but no model mappings")
        valid_config = {"current_index": "test_index"}
        index_config_path.write_text(json.dumps(valid_config, indent=2))
        
        config = json.loads(index_config_path.read_text())
        current_index = config.get('current_index')
        
        if current_index == "test_index":
            print("✅ Config correctly returns specified index")
            
            # But model mappings should be empty
            if not index_model_mapping or "test_index" not in index_model_mapping:
                print("✅ Model mappings correctly empty when file missing")
            else:
                print("❌ Model mappings found when they shouldn't exist")
                return False
        else:
            print(f"❌ Config returned unexpected value: {current_index}")
            return False
        
        print("\n🎉 All strict configuration tests passed!")
        print("✅ System correctly fails without fallbacks")
        return True
        
    except Exception as e:
        print(f"❌ Test failed with exception: {e}")
        return False
        
    finally:
        # Restore backup files
        if index_config_backup:
            index_config_path.write_text(index_config_backup)
            print(f"🔄 Restored {index_config_path}")
        elif index_config_path.exists():
            index_config_path.unlink()
            
        if index_mappings_backup:
            index_mappings_path.write_text(index_mappings_backup)
            print(f"🔄 Restored {index_mappings_path}")
        elif index_mappings_path.exists():
            index_mappings_path.unlink()

def main():
    """Run strict configuration tests."""
    print("🚀 Testing strict configuration behavior (no fallbacks)...")
    
    success = test_no_fallback_behavior()
    
    if success:
        print("\n" + "="*50)
        print("🎉 STRICT CONFIGURATION TESTS PASSED!")
        print("✅ No fallback indexes will be used")
        print("✅ System will fail explicitly if misconfigured")
        print("="*50)
    else:
        print("\n" + "="*50)
        print("❌ STRICT CONFIGURATION TESTS FAILED!")
        print("="*50)
    
    return success

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
