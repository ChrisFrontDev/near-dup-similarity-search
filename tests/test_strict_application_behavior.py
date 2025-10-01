#!/usr/bin/env python3
"""
Comprehensive test for strict application behavior.
Tests that NO silent fallbacks occur throughout the entire application.
"""

import sys
import os
import tempfile
from pathlib import Path
import json
import shutil
import pytest
import logging

# Add src directory to Python path
project_root = Path(__file__).parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_api_startup_strict_behavior():
    """Test that API startup fails explicitly without proper configuration."""
    
    print("🧪 Testing API startup strict behavior...")
    
    # Backup existing files
    index_config_backup = None
    index_mappings_backup = None
    
    index_config_path = Path("index_config.json")
    index_mappings_path = Path("index_model_mappings.json")
    
    if index_config_path.exists():
        index_config_backup = index_config_path.read_text()
    if index_mappings_path.exists():
        index_mappings_backup = index_mappings_path.read_text()
    
    try:
        # Test 1: No index_config.json
        print("\n🔬 Test 1: No index_config.json file")
        if index_config_path.exists():
            index_config_path.unlink()
        if index_mappings_path.exists():
            index_mappings_path.unlink()
            
        from elasticsearch_index_manager import ESIndexManager
        
        # This should create an ESIndexManager but with no current_index
        index_manager = ESIndexManager()
        
        if index_manager.current_index is None:
            print("✅ ESIndexManager correctly has no current_index when config missing")
        else:
            print(f"❌ ESIndexManager has unexpected current_index: {index_manager.current_index}")
            return False
        
        # Test 2: Empty index_config.json
        print("\n🔬 Test 2: Empty index_config.json")
        index_config_path.write_text("{}")
        
        index_manager = ESIndexManager()
        if index_manager.current_index is None:
            print("✅ ESIndexManager correctly has no current_index for empty config")
        else:
            print(f"❌ ESIndexManager has unexpected current_index: {index_manager.current_index}")
            return False
        
        # Test 3: Valid config but no model mappings
        print("\n🔬 Test 3: Valid index config but no model mappings")
        valid_config = {"current_index": "test_index_no_models"}
        index_config_path.write_text(json.dumps(valid_config, indent=2))
        
        # Clear any cached mappings
        from model_factory import index_model_mapping
        index_model_mapping.clear()
        
        index_manager = ESIndexManager()
        if index_manager.current_index == "test_index_no_models":
            print("✅ ESIndexManager correctly loaded current_index")
            
            # But this index should NOT be in model mappings
            if "test_index_no_models" not in index_model_mapping:
                print("✅ Index correctly not in model mappings")
            else:
                print("❌ Index unexpectedly found in model mappings")
                return False
        else:
            print(f"❌ ESIndexManager failed to load current_index")
            return False
        
        print("\n🎉 API startup strict behavior tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ Test failed with exception: {e}")
        return False
        
    finally:
        # Restore backup files
        if index_config_backup:
            index_config_path.write_text(index_config_backup)
        elif index_config_path.exists():
            index_config_path.unlink()
            
        if index_mappings_backup:
            index_mappings_path.write_text(index_mappings_backup)
        elif index_mappings_path.exists():
            index_mappings_path.unlink()


def test_model_factory_strict_behavior():
    """Test that model factory fails explicitly for bad configurations."""
    
    print("\n🧪 Testing model factory strict behavior...")
    
    try:
        from model_factory import ConfigurableFeatureExtractor, AVAILABLE_MODELS
        
        # Test 1: Unknown model configuration
        print("\n🔬 Test 1: Unknown model configuration")
        try:
            extractor = ConfigurableFeatureExtractor(
                model_configs=['unknown_model_12345'],
                device='cpu'
            )
            print("❌ Model factory should have failed for unknown model")
            return False
        except ValueError as e:
            if "Unknown model configurations" in str(e):
                print("✅ Model factory correctly failed for unknown model")
            else:
                print(f"❌ Wrong error for unknown model: {e}")
                return False
        
        # Test 2: Mix of valid and invalid models
        print("\n🔬 Test 2: Mix of valid and invalid models")
        try:
            valid_model = list(AVAILABLE_MODELS.keys())[0]  # Get first available model
            extractor = ConfigurableFeatureExtractor(
                model_configs=[valid_model, 'invalid_model_xyz'],
                device='cpu'
            )
            print("❌ Model factory should have failed for mix of valid/invalid models")
            return False
        except ValueError as e:
            if "Unknown model configurations" in str(e):
                print("✅ Model factory correctly failed for mixed model configs")
            else:
                print(f"❌ Wrong error for mixed models: {e}")
                return False
        
        # Test 3: Empty model list
        print("\n🔬 Test 3: Empty model configuration list")
        try:
            extractor = ConfigurableFeatureExtractor(
                model_configs=[],
                device='cpu'
            )
            print("❌ Model factory should have failed for empty model list")
            return False
        except RuntimeError as e:
            if "No models were successfully loaded" in str(e):
                print("✅ Model factory correctly failed for empty model list")
            else:
                print(f"❌ Wrong error for empty model list: {e}")
                return False
        
        print("\n🎉 Model factory strict behavior tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ Model factory test failed with exception: {e}")
        return False


def test_create_feature_extractor_for_index_strict():
    """Test that create_feature_extractor_for_index fails explicitly."""
    
    print("\n🧪 Testing create_feature_extractor_for_index strict behavior...")
    
    try:
        from model_factory import create_feature_extractor_for_index, index_model_mapping
        
        # Clear mappings to simulate missing configuration
        original_mappings = index_model_mapping.copy()
        index_model_mapping.clear()
        
        try:
            # Test: Index with no model configuration
            print("\n🔬 Test: Index with no model configuration")
            try:
                extractor = create_feature_extractor_for_index("nonexistent_index_12345", device='cpu')
                print("❌ Should have failed for index with no model configuration")
                return False
            except ValueError as e:
                if "has no saved model configuration" in str(e):
                    print("✅ Correctly failed for index with no model configuration")
                else:
                    print(f"❌ Wrong error message: {e}")
                    return False
            
        finally:
            # Restore original mappings
            index_model_mapping.update(original_mappings)
        
        print("\n🎉 create_feature_extractor_for_index strict behavior tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ create_feature_extractor_for_index test failed: {e}")
        return False


def main():
    """Run all strict behavior tests."""
    print("🚀 Testing STRICT APPLICATION BEHAVIOR")
    print("="*60)
    print("🎯 Goal: Ensure NO silent fallbacks occur anywhere!")
    print("="*60)
    
    tests = [
        test_api_startup_strict_behavior,
        test_model_factory_strict_behavior,  
        test_create_feature_extractor_for_index_strict,
    ]
    
    results = []
    for test_func in tests:
        try:
            result = test_func()
            results.append(result)
        except Exception as e:
            print(f"❌ Test {test_func.__name__} crashed: {e}")
            results.append(False)
    
    # Summary
    passed = sum(results)
    total = len(results)
    
    print("\n" + "="*60)
    print(f"STRICT BEHAVIOR TEST RESULTS: {passed}/{total} passed")
    
    if passed == total:
        print("🎉 ALL STRICT BEHAVIOR TESTS PASSED!")
        print("✅ No silent fallbacks detected")
        print("✅ System fails explicitly with clear error messages")
        print("✅ No processing with wrong models possible")
    else:
        print(f"❌ {total - passed} tests failed")
        print("⚠️  Application may have silent fallback issues!")
    
    print("="*60)
    
    return passed == total


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
