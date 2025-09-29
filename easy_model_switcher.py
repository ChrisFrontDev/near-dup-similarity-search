#!/usr/bin/env python3
"""
Easy model switcher - Helper script to test different models quickly.
"""

import logging
from pathlib import Path
from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig
from model_factory import list_available_models

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def create_engine_for_index(index_name: str, device: str = 'cpu') -> EnhancedSimilaritySearchEngine:
    """
    Create a search engine that automatically uses the right model for an index.
    """
    config = SearchConfig(
        use_configurable_models=True,  # Enable new model factory
        use_ensemble=False,  # Disable legacy ensemble
        similarity_metric='weighted',
        enable_reranking=True
    )
    
    return EnhancedSimilaritySearchEngine(
        search_config=config,
        device=device,
        es_index=index_name
    )

def create_engine_with_specific_models(model_configs: list, index_name: str, device: str = 'cpu') -> EnhancedSimilaritySearchEngine:
    """
    Create a search engine with specific model configurations.
    
    Args:
        model_configs: List of model keys like ['dinov2-large', 'clip-base']
        index_name: Elasticsearch index name
        device: Device to run on
    """
    config = SearchConfig(
        use_configurable_models=True,
        model_configs=model_configs,
        use_ensemble=False,
        similarity_metric='weighted',
        enable_reranking=True
    )
    
    return EnhancedSimilaritySearchEngine(
        search_config=config,
        device=device,
        es_index=index_name
    )

def test_model_on_index(index_name: str, test_image_path: str = None, device: str = 'cpu'):
    """
    Test a model configuration on a specific index.
    """
    print(f"🧪 Testing model configuration for index: {index_name}")
    
    try:
        # Create engine for this index
        engine = create_engine_for_index(index_name, device)
        
        # Get model info
        model_info = engine.feature_extractor.get_model_info()
        print(f"✅ Loaded models: {model_info}")
        
        # Test feature extraction if test image provided
        if test_image_path and Path(test_image_path).exists():
            print(f"🖼️  Testing feature extraction on: {test_image_path}")
            features = engine.feature_extractor.extract_features(test_image_path)
            print(f"✅ Extracted {len(features)} features")
        
        return engine
        
    except Exception as e:
        print(f"❌ Error testing {index_name}: {e}")
        return None

def show_available_configurations():
    """Show all available model configurations."""
    print("🔧 AVAILABLE MODEL CONFIGURATIONS")
    print("=" * 50)
    
    models = list_available_models()
    for key, config in models.items():
        print(f"  {key:<20} {config.feature_dim:>4}D - {config.description}")
    
    print("\n📋 DYNAMIC INDEX-TO-MODEL MAPPING")
    print("=" * 50)
    
    # Load dynamic mappings from JSON file instead of hardcoded dict
    from model_factory import index_model_mapping
    
    if not index_model_mapping:
        print("  No dynamic mappings currently loaded.")
        print("  Mappings are created automatically when indexes are created or accessed.")
    else:
        for index_name, model_configs in index_model_mapping.items():
            total_dim = sum(models[model].feature_dim for model in model_configs if model in models)
            print(f"  {index_name:<25} → {model_configs} ({total_dim}D)")

def quick_comparison_test():
    """
    Quick comparison test between different model configurations.
    Uses dynamic available model types instead of hardcoded configs.
    """
    print("🚀 QUICK MODEL COMPARISON")
    print("=" * 40)
    
    # Generate test configs dynamically from available models
    from model_factory import AVAILABLE_MODELS
    
    test_configs = []
    model_types = {}
    
    # Group models by type
    for model_key, config in AVAILABLE_MODELS.items():
        model_type = config.model_type
        if model_type not in model_types:
            model_types[model_type] = []
        model_types[model_type].append((model_key, config))
    
    # Create test configs for each model type (pick one representative)
    for model_type, models in model_types.items():
        # Pick the largest variant for testing
        best_model = max(models, key=lambda x: x[1].feature_dim)
        model_key, config = best_model
        
        test_configs.append((
            f"{config.model_type.upper()} ({model_key})",
            [model_key], 
            f"test_{model_type}_{model_key.replace('-', '_')}"
        ))
    
    results = {}
    
    for name, model_configs, index_name in test_configs:
        print(f"\n🧪 Testing {name}...")
        try:
            engine = create_engine_with_specific_models(model_configs, index_name, 'cpu')
            model_info = engine.feature_extractor.get_model_info()
            results[name] = {
                'success': True,
                'total_dimension': model_info['total_dimension'],
                'models': model_info['models']
            }
            print(f"   ✅ {model_info['total_dimension']}D features")
        except Exception as e:
            results[name] = {'success': False, 'error': str(e)}
            print(f"   ❌ Error: {e}")
    
    # Summary
    print(f"\n📊 COMPARISON SUMMARY")
    print("-" * 40)
    for name, result in results.items():
        if result['success']:
            print(f"✅ {name:<15} {result['total_dimension']:>4}D")
        else:
            print(f"❌ {name:<15} Failed")
    
    return results

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Easy model switcher for testing")
    parser.add_argument("command", choices=["show", "test", "compare"], 
                       help="Command to run")
    parser.add_argument("--index", help="Index name to test")
    parser.add_argument("--image", help="Test image path")
    parser.add_argument("--device", default="cpu", help="Device to use")
    
    args = parser.parse_args()
    
    if args.command == "show":
        show_available_configurations()
    
    elif args.command == "test":
        if not args.index:
            print("❌ --index required for test command")
        else:
            test_model_on_index(args.index, args.image, args.device)
    
    elif args.command == "compare":
        quick_comparison_test()

