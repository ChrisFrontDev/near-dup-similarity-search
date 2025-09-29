#!/usr/bin/env python3
"""
Examples of using the Index Manager for easy index switching.
"""

from index_manager import IndexManager
from similarity_search import EnhancedSimilaritySearchEngine, SearchConfig
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def example_basic_usage():
    """Basic example of index management."""
    print("🔧 Basic Index Management Example")
    print("=" * 50)
    
    # Initialize manager
    manager = IndexManager()
    
    # List available indexes
    print("\n📁 Available indexes:")
    indexes = manager.list_available_indexes()
    for idx in indexes:
        current = " [CURRENT]" if idx['is_current'] else ""
        print(f"  {idx['name']}{current} - {idx['document_count']} docs")
    
    # Show current status
    print(f"\n🎯 Current index: {manager.current_index}")
    
    return manager

def example_create_test_indexes():
    """Example of creating multiple test indexes."""
    print("\n🆕 Creating Test Indexes Example")
    print("=" * 50)
    
    manager = IndexManager()
    
    # Create different indexes for testing
    test_indexes = [
        ("test_dinov2_only", 768, "DINOv2 features only"),
        ("test_clip_only", 768, "CLIP features only"),
        ("test_ensemble", 1536, "DINOv2 + CLIP ensemble"),
        ("test_portraits_optimized", 1536, "Optimized for portrait photos")
    ]
    
    for name, dim, desc in test_indexes:
        print(f"\n🔨 Creating {name}...")
        if manager.create_new_index(name, dim, desc):
            print(f"✅ Created: {name}")
        else:
            print(f"❌ Failed to create: {name}")
    
    return manager

def example_switching_workflow():
    """Example workflow for switching between indexes."""
    print("\n🔄 Index Switching Workflow")
    print("=" * 50)
    
    manager = IndexManager()
    
    # Get available indexes
    indexes = manager.list_available_indexes()
    if not indexes:
        print("❌ No indexes available for testing")
        return
    
    # Switch to each index and get search engine
    for idx in indexes[:2]:  # Test first 2 indexes
        print(f"\n🎯 Switching to: {idx['name']}")
        
        if manager.switch_to_index(idx['name']):
            print(f"✅ Successfully switched to {idx['name']}")
            
            # Get search engine for this index
            vector_store = manager.get_current_vector_store()
            if vector_store:
                info = vector_store.get_index_info()
                print(f"   📊 Documents: {info.get('document_count', 0)}")
                print(f"   💾 Size: {info.get('size_in_bytes', 0)} bytes")
            
        else:
            print(f"❌ Failed to switch to {idx['name']}")

def example_search_engine_integration():
    """Example of integrating with search engine."""
    print("\n🔍 Search Engine Integration Example")
    print("=" * 50)
    
    manager = IndexManager()
    
    # Create a test index if none exists
    if not manager.list_available_indexes():
        print("🔨 Creating test index...")
        manager.create_new_index("test_integration", 1536, "Test integration index")
        manager.switch_to_index("test_integration")
    
    # Get search engine for current index
    current_index = manager.current_index
    print(f"🎯 Using index: {current_index}")
    
    if current_index:
        # Create search engine with current index using new model factory
        config = SearchConfig(
            use_configurable_models=True,  # Use new model factory
            use_ensemble=False,  # Disable legacy ensemble
            similarity_metric='weighted'
        )
        
        search_engine = EnhancedSimilaritySearchEngine(
            search_config=config,
            device='cpu',
            es_index=current_index
        )
        
        print("✅ Search engine initialized with current index")
        print(f"   Index: {current_index}")
        print(f"   Models: {config.ensemble_models}")
        print(f"   Metric: {config.similarity_metric}")
        
        # Get stats
        stats = search_engine.get_enhanced_stats()
        print(f"   Documents: {stats.get('document_count', 0)}")

def example_api_usage():
    """Example of API endpoints for index management."""
    print("\n🌐 API Usage Examples")
    print("=" * 50)
    
    print("""
# List all indexes
curl http://localhost:8001/indexes

# Switch to an index
curl -X POST http://localhost:8001/indexes/switch -F "index_name=test_ensemble"

# Create new index
curl -X POST http://localhost:8001/indexes/create \\
    -F "index_name=new_test_index" \\
    -F "feature_dimension=1536" \\
    -F "description=Test index for new features"

# Get index info
curl http://localhost:8001/indexes/info?index_name=test_ensemble

# Delete index (requires confirmation)
curl -X DELETE "http://localhost:8001/indexes/old_index?confirm=true"

# Check health (includes current index)
curl http://localhost:8001/health
""")

def main():
    """Run all examples."""
    print("🚀 Index Manager Examples")
    print("=" * 60)
    
    try:
        # Basic usage
        manager = example_basic_usage()
        
        # Show current status
        print("\n📊 Current Status:")
        manager.print_status()
        
        # Switching workflow
        example_switching_workflow()
        
        # Search engine integration
        example_search_engine_integration()
        
        # API examples
        example_api_usage()
        
        print("\n✅ All examples completed!")
        
    except Exception as e:
        logger.error(f"Error in examples: {e}")
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    main()
