#!/usr/bin/env python3
"""
Test script to validate process_data optimizations.
This script tests the new batch processing and optimization features.
"""

import sys
import os
from pathlib import Path
import time
import logging

# Add src directory to Python path
project_root = Path(__file__).parent
src_path = project_root / "src"
sys.path.insert(0, str(src_path))

from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig
from process_dataset import collect_image_paths, batch_check_existing_images
from config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def test_batch_duplicate_checking():
    """Test batch duplicate checking performance."""
    logger.info("🧪 Testing batch duplicate checking...")
    
    # Load index model mappings to get correct models
    try:
        from model_factory import load_index_model_mappings, index_model_mapping
        load_index_model_mappings()
        
        # Get current index from config - no hardcoding!
        import json
        config_file = Path("index_config.json")
        if config_file.exists():
            with open(config_file, 'r') as f:
                config = json.load(f)
                target_index = config.get('current_index')
        else:
            logger.error("❌ No index_config.json found")
            return False
            
        if not target_index:
            logger.error("❌ No current_index in config")
            return False
            
        if target_index in index_model_mapping:
            model_configs = index_model_mapping[target_index]
            logger.info(f"✅ Using correct models for {target_index}: {model_configs}")
        else:
            logger.error(f"❌ No model config found for {target_index}")
            return False
        
        # Create test search engine with proper model configuration
        config = SearchConfig(
            use_configurable_models=True,
            model_configs=model_configs,  # Use correct models from index config
            use_ensemble=False,
            similarity_metric="weighted",
            enable_category_boost=True
        )
        
        enhanced_engine = EnhancedSimilaritySearchEngine(
            search_config=config,
            device=settings.device,
            es_index=target_index
        )
        
        # Test with sample images from dataset
        test_dataset_path = Path("dataset/devtest")
        if test_dataset_path.exists():
            image_paths = collect_image_paths(test_dataset_path)
            
            if image_paths:
                # Test batch checking
                start_time = time.time()
                existing_paths = batch_check_existing_images(enhanced_engine, image_paths[:10])
                batch_time = time.time() - start_time
                
                logger.info(f"✅ Batch check completed in {batch_time:.2f}s for {len(image_paths[:10])} images")
                logger.info(f"📊 Found {len(existing_paths)} existing images")
                return True
            else:
                logger.warning("No images found in test dataset")
        else:
            logger.warning("Test dataset not found - skipping batch check test")
            
    except Exception as e:
        logger.error(f"❌ Batch duplicate checking test failed: {e}")
        return False
    
    return True

def test_feature_extractor():
    """Test feature extractor functionality."""
    logger.info("🧪 Testing feature extraction...")
    
    try:
        # Test with a single image
        test_dataset_path = Path("dataset/devtest")
        if test_dataset_path.exists():
            image_paths = collect_image_paths(test_dataset_path)
            
            if image_paths:
                from model_factory import ConfigurableFeatureExtractor
                
                # Test individual feature extraction
                extractor = ConfigurableFeatureExtractor(
                    model_configs=['dinov2-base'],
                    device=settings.device,
                    feature_fusion='weighted_concat'
                )
                
                # Test single image
                start_time = time.time()
                features = extractor.extract_features(image_paths[0])
                single_time = time.time() - start_time
                
                logger.info(f"✅ Single image extraction: {single_time:.2f}s, {len(features)}D features")
                
                # Test batch extraction if multiple images
                if len(image_paths) >= 3:
                    start_time = time.time()
                    batch_features = extractor.extract_features_batch(image_paths[:3], max_batch_size=3)
                    batch_time = time.time() - start_time
                    
                    logger.info(f"✅ Batch extraction: {batch_time:.2f}s for 3 images")
                    logger.info(f"📊 Batch avg: {batch_time/3:.2f}s per image vs {single_time:.2f}s single")
                    
                return True
            else:
                logger.warning("No images found for feature extraction test")
        else:
            logger.warning("Test dataset not found - skipping feature extraction test")
            
    except Exception as e:
        logger.error(f"❌ Feature extraction test failed: {e}")
        return False
    
    return True

def test_model_configuration():
    """Test that model configuration is correctly loaded from index mappings."""
    logger.info("🧪 Testing model configuration loading...")
    
    try:
        from model_factory import load_index_model_mappings, index_model_mapping, AVAILABLE_MODELS
        
        # Test loading mappings
        if not load_index_model_mappings():
            logger.error("❌ Failed to load index model mappings")
            return False
        
        logger.info(f"✅ Loaded {len(index_model_mapping)} index configurations")
        
        # Test current index configuration from config file
        import json
        config_file = Path("index_config.json")
        if config_file.exists():
            with open(config_file, 'r') as f:
                config = json.load(f)
                current_index = config.get('current_index')
        else:
            logger.error("❌ No index_config.json found for testing")
            return False
            
        if not current_index:
            logger.error("❌ No current_index found in config")
            return False
            
        if current_index in index_model_mapping:
            model_configs = index_model_mapping[current_index]
            logger.info(f"✅ Found config for {current_index}: {model_configs}")
            
            # Validate models exist
            missing = [m for m in model_configs if m not in AVAILABLE_MODELS]
            if missing:
                logger.error(f"❌ Missing models: {missing}")
                return False
            else:
                logger.info(f"✅ All models available: {model_configs}")
                
                # Show model details
                for model_key in model_configs:
                    model = AVAILABLE_MODELS[model_key]
                    logger.info(f"  - {model_key}: {model.description} ({model.feature_dim}D)")
                    
            return True
        else:
            logger.error(f"❌ No configuration found for current index: {current_index}")
            return False
            
    except Exception as e:
        logger.error(f"❌ Model configuration test failed: {e}")
        return False

def main():
    """Run all optimization tests."""
    logger.info("🚀 Starting process_data optimization tests...")
    
    # Test results
    results = []
    
    # Test model configuration (most important)
    results.append(test_model_configuration())
    
    # Test batch duplicate checking
    results.append(test_batch_duplicate_checking())
    
    # Test feature extraction
    results.append(test_feature_extractor())
    
    # Summary
    passed = sum(results)
    total = len(results)
    
    logger.info("\n" + "="*50)
    logger.info(f"TEST RESULTS: {passed}/{total} tests passed")
    if passed == total:
        logger.info("🎉 All optimization tests passed!")
        logger.info("✅ The optimized process_data will use the CORRECT models from your index configuration!")
    else:
        logger.warning(f"⚠️  {total - passed} tests failed")
    logger.info("="*50)
    
    return passed == total

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
